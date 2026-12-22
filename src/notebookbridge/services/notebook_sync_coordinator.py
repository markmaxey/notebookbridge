"""NotebookSyncCoordinator: Cross-notebook orchestration, multi-target export, and pruning."""

from __future__ import annotations

import copy
import logging
import os
import threading
import urllib.parse
from collections.abc import Sequence
from dataclasses import dataclass, field, is_dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, cast
from uuid import uuid4

from notebookbridge.domain.exceptions import (
    ConsolidationError,
    MetadataAuditError,
    NotebookCapacityExceededError,
    ValidationError,
)
from notebookbridge.domain.models import (
    ConsolidatedSource,
    ContentHash,
    SourceDocument,
    sanitize_notebook_slug,
)
from notebookbridge.domain.state import normalize_source_id_key
from notebookbridge.extractors.obsidian import ObsidianExporter
from notebookbridge.services.consolidation import ConsolidationService
from notebookbridge.services.metadata_audit import (
    MetadataAuditReport,
    MetadataAuditService,
)
from notebookbridge.services.notebook_compaction import SingleNotebookCompactionEngine
from notebookbridge.services.notebook_consolidation import MultiNotebookConsolidationEngine
from notebookbridge.services.sync_ledger import (
    BundleManifest,
    SyncLedgerEntry,
    SyncLedgerService,
)

if TYPE_CHECKING:
    from collections.abc import Callable
    from typing import Any

    from notebookbridge.domain.target import TargetProvider
    from notebookbridge.services.notebook_compaction import CompactionResult, CompactionTargetMode
    from notebookbridge.services.notebook_consolidation import MultiNotebookConsolidationResult
    from notebookbridge.services.source_library import SourceLibraryService

logger = logging.getLogger(__name__)

NOTEBOOK_MAX_QUOTA = 50
SPLIT_KEY_PARTS_MIN = 3
_MERGE_DOC_KEYS = ("extracted_documents", "documents", "sources", "docs")


def _bundle_key_prefix(target_type: str, notebook_slug: str) -> str:
    """Build URL-encoded bundle key prefix matching SyncLedgerService.make_bundle_key."""
    return (
        f"{urllib.parse.quote(str(target_type), safe='')}::"
        f"{urllib.parse.quote(str(notebook_slug), safe='')}::"
    )


def _extract_merge_candidate_docs(source_notebooks: Sequence[object]) -> list[SourceDocument]:
    """Collect SourceDocument instances across Notebook, dict, or sequence entries."""
    candidate_docs: list[SourceDocument] = []
    for nb in source_notebooks:
        if isinstance(nb, SourceDocument):
            candidate_docs.append(nb)
        elif isinstance(nb, dict):
            for key in _MERGE_DOC_KEYS:
                seq = nb.get(key)
                if isinstance(seq, Sequence) and not isinstance(seq, str | bytes) and seq:
                    candidate_docs.extend(d for d in seq if isinstance(d, SourceDocument))
                    break
        elif isinstance(nb, Sequence) and not isinstance(nb, str | bytes):
            candidate_docs.extend(d for d in nb if isinstance(d, SourceDocument))
        else:
            for attr in _MERGE_DOC_KEYS:
                seq = getattr(nb, attr, None)
                if isinstance(seq, Sequence) and not isinstance(seq, str | bytes) and seq:
                    candidate_docs.extend(d for d in seq if isinstance(d, SourceDocument))
                    break
    return candidate_docs


def _replace_source_docs_in_sequence(
    seq: Sequence[object],
    next_repaired: Callable[[SourceDocument], SourceDocument],
) -> list[object] | tuple[object, ...]:
    """Replace SourceDocument elements within a list or tuple while preserving container type."""
    replaced = [next_repaired(d) if isinstance(d, SourceDocument) else d for d in seq]
    return tuple(replaced) if isinstance(seq, tuple) else replaced


def _propagate_single_notebook_entry(
    nb: object,
    next_repaired: Callable[[SourceDocument], SourceDocument],
) -> object:
    """Propagate repaired SourceDocuments back into a single notebook entry."""
    result: object = nb
    if isinstance(nb, SourceDocument):
        result = next_repaired(nb)
    elif isinstance(nb, dict):
        for key in _MERGE_DOC_KEYS:
            seq = nb.get(key)
            if isinstance(seq, Sequence) and not isinstance(seq, str | bytes) and seq:
                result = {**nb, key: _replace_source_docs_in_sequence(seq, next_repaired)}
                break
    elif isinstance(nb, Sequence) and not isinstance(nb, str | bytes):
        result = _replace_source_docs_in_sequence(nb, next_repaired)
    else:
        for attr in _MERGE_DOC_KEYS:
            seq = getattr(nb, attr, None)
            if isinstance(seq, Sequence) and not isinstance(seq, str | bytes) and seq:
                updated_seq = _replace_source_docs_in_sequence(seq, next_repaired)
                if is_dataclass(nb) and not isinstance(nb, type):
                    result = replace(cast("Any", nb), **{attr: updated_seq})
                else:
                    copied = copy.copy(nb)
                    setattr(copied, attr, updated_seq)
                    result = copied
                break
    return result


def _propagate_repaired_merge_docs(
    source_notebooks: Sequence[object],
    repaired_docs: Sequence[SourceDocument],
) -> list[object]:
    """Propagate repaired SourceDocuments back into source_notebooks by index/id."""
    repaired_by_id = {d.id: d for d in repaired_docs if d.id}
    idx = 0

    def _next_repaired(orig: SourceDocument) -> SourceDocument:
        nonlocal idx
        if idx < len(repaired_docs):
            candidate = repaired_docs[idx]
            idx += 1
            if not orig.id or candidate.id == orig.id:
                return candidate
        return repaired_by_id.get(orig.id, orig)

    return [_propagate_single_notebook_entry(nb, _next_repaired) for nb in source_notebooks]


__all__ = [
    "ExportBatchResult",
    "ExportTargetRequest",
    "LocalDeletionPlan",
    "LocalDeletionResult",
    "NotebookSyncCoordinator",
    "SelectiveRemovalPreview",
    "SelectiveRemovalResult",
]


@dataclass(frozen=True)
class ExportTargetRequest:
    """Request DTO specifying a destination export target."""

    target_type: str
    notebook_slug: str
    notebook_name: str
    provider: TargetProvider | None = None
    destination_dir: Path | None = None


@dataclass(frozen=True)
class ExportBatchResult:
    """Batch export execution result isolating target outcomes and library persistence."""

    succeeded_targets: list[str] = field(default_factory=list)
    failed_targets: dict[str, str] = field(default_factory=dict)
    library_paths: list[Path] = field(default_factory=list)


@dataclass(frozen=True)
class SelectiveRemovalPreview:
    """Preview DTO summarizing affected bundles and sibling resolution status."""

    notebook_slug: str
    standalone_remote_ids: list[str] = field(default_factory=list)
    affected_bundles: list[BundleManifest] = field(default_factory=list)
    missing_siblings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SelectiveRemovalResult:
    """Result of selective remote source removal and bundle re-packing."""

    deleted_remote_ids: list[str] = field(default_factory=list)
    uploaded_bundle_ids: list[str] = field(default_factory=list)
    skipped_missing_siblings: list[str] = field(default_factory=list)
    pending_deletes_remaining: int = 0


@dataclass(frozen=True)
class LocalDeletionPlan:
    """Preflight plan detailing local files to delete and all linked remote notebooks."""

    deleted_candidates: list[Path] = field(default_factory=list)
    linked_notebooks: dict[str, list[str]] = field(default_factory=dict)


@dataclass(frozen=True)
class LocalDeletionResult:
    """Result of local source deletion with permission error capture and remote pruning."""

    deleted_paths: list[Path] = field(default_factory=list)
    failed_paths: dict[Path, str] = field(default_factory=dict)
    tombstoned_blobs: list[str] = field(default_factory=list)
    remote_result: SelectiveRemovalResult | None = None


class NotebookSyncCoordinator:
    """Coordinator orchestrating multi-target exports and safe local deletion."""

    def __init__(  # noqa: PLR0913
        self,
        library_service: SourceLibraryService,
        ledger_service: SyncLedgerService,
        compaction_engine: SingleNotebookCompactionEngine | None = None,
        consolidation_engine: ConsolidationService | None = None,
        multi_consolidation_engine: MultiNotebookConsolidationEngine | None = None,
        metadata_audit_service: MetadataAuditService | None = None,
    ) -> None:
        self.library_service = library_service
        self.ledger_service = ledger_service
        self.compaction_engine = compaction_engine or SingleNotebookCompactionEngine()
        self.consolidation_engine = consolidation_engine or ConsolidationService()
        self.multi_consolidation_engine = (
            multi_consolidation_engine
            or MultiNotebookConsolidationEngine(
                consolidation_service=self.consolidation_engine,
            )
        )
        self.audit_service = metadata_audit_service or MetadataAuditService()
        self._ledger_lock = threading.RLock()

    def reconcile_pending_deletes(
        self,
        workspace_dir: Path | str,
        target_provider: TargetProvider | None = None,
    ) -> int:
        """Finish deleting interrupted Phase-2 pending_delete bundles and run CAS vacuum."""
        ledger = self.ledger_service.load_ledger()
        pending_bundles = [(bk, b) for bk, b in ledger.bundles.items() if b.pending_delete]

        for bk, bundle in pending_bundles:
            parts = bk.split("::")
            if len(parts) >= SPLIT_KEY_PARTS_MIN:
                target_type = urllib.parse.unquote(parts[0])
                notebook_slug = urllib.parse.unquote(parts[1])
            else:
                target_type = "notebooklm"
                notebook_slug = "default"

            if target_provider is not None and bundle.remote_source_id:
                try:
                    remote_nb_id = target_provider.ensure_notebook_exists(notebook_slug)
                    target_provider.delete_source(remote_nb_id, bundle.remote_source_id)
                except (OSError, ConnectionError, RuntimeError, ValidationError):
                    logger.debug(
                        "Pending delete cleanup for %s treated as idempotent",
                        bundle.remote_source_id,
                    )

            try:
                self.ledger_service.clear_pending_delete(
                    target_type,
                    notebook_slug,
                    bundle.bundle_id,
                )
            except (PermissionError, OSError) as exc:
                logger.warning(
                    "Failed to clear pending_delete for '%s': %s",
                    bk,
                    exc,
                )

        active_ledger = self.ledger_service.load_ledger()
        try:
            self.library_service.tombstone_and_vacuum(
                source_ids=[],
                active_ledger=active_ledger,
                workspace_dir=workspace_dir,
            )
        except (PermissionError, OSError) as exc:
            logger.warning(
                "Failed to vacuum tombstoned blobs in '%s': %s",
                workspace_dir,
                exc,
            )
        return sum(1 for b in active_ledger.bundles.values() if b.pending_delete)

    def _run_audit_gate(  # noqa: PLR0913
        self,
        docs: Sequence[SourceDocument],
        target_type: str,
        destination_id: str,
        *,
        auto_fix_metadata: bool,
        sync_anyway: bool,
        audit_consent_cb: Callable[[MetadataAuditReport], bool] | None,
    ) -> Sequence[SourceDocument]:
        """Execute pre-update metadata audit gate, repairing issues or enforcing EC-36-04."""
        active_ledger = self.ledger_service.load_ledger()
        report = self.audit_service.audit(
            docs=docs,
            ledger=active_ledger,
            target_type=target_type,
            target_destination_id=destination_id,
        )
        if report.passed:
            return docs

        working_docs = docs
        if auto_fix_metadata:
            working_docs = self.audit_service.apply_audit_fixes(
                docs=docs,
                report=report,
                ledger_service=self.ledger_service,
                fix_approved=True,
            )
            active_ledger = self.ledger_service.load_ledger()
            report = self.audit_service.audit(
                docs=working_docs,
                ledger=active_ledger,
                target_type=target_type,
                target_destination_id=destination_id,
            )

        if report.blocking_count > 0:
            msg = (
                f"Pre-update metadata audit failed for destination '{destination_id}' with "
                f"{report.blocking_count} blocking error(s). 'Sync Anyway' is disallowed."
            )
            raise MetadataAuditError(msg)

        if (
            not report.passed
            and not sync_anyway
            and audit_consent_cb is not None
            and not audit_consent_cb(report)
        ):
            msg = f"Audit warning review rejected for destination '{destination_id}'."
            raise MetadataAuditError(msg)

        return working_docs

    def execute_export(  # noqa: PLR0913
        self,
        sources: Sequence[SourceDocument],
        targets: Sequence[ExportTargetRequest],
        workspace_dir: Path | str,
        max_words: int | None = None,
        lossless: bool = True,  # noqa: FBT001, FBT002
        *,
        auto_fix_metadata: bool = False,
        sync_anyway: bool = False,
        audit_consent_cb: Callable[[MetadataAuditReport], bool] | None = None,
        relative_subdir: str = "",
    ) -> ExportBatchResult:
        """Persist uncompacted sources into library and export packed bundles across targets."""
        self.reconcile_pending_deletes(workspace_dir)

        working_sources = list(sources)
        for target in targets:
            dest_id = target.notebook_slug or target.notebook_name
            working_sources = list(
                self._run_audit_gate(
                    docs=working_sources,
                    target_type=target.target_type,
                    destination_id=dest_id,
                    auto_fix_metadata=auto_fix_metadata,
                    sync_anyway=sync_anyway,
                    audit_consent_cb=audit_consent_cb,
                )
            )

        library_paths: list[Path] = []
        for doc in working_sources:
            path = self.library_service.write_source(
                doc,
                workspace_dir,
                relative_subdir=relative_subdir,
            )
            library_paths.append(path)

        succeeded_targets: list[str] = []
        failed_targets: dict[str, str] = {}

        total_words = sum(len(d.content.split()) for d in working_sources)

        for target in targets:
            try:
                self._export_to_target(
                    target=target,
                    sources=working_sources,
                    total_words=total_words,
                    max_words=max_words,
                    lossless=lossless,
                )
                succeeded_targets.append(target.notebook_slug)
            except (
                OSError,
                ConnectionError,
                RuntimeError,
                ValidationError,
                ConsolidationError,
            ) as exc:
                logger.warning("Export failed for target '%s': %s", target.notebook_slug, exc)
                failed_targets[target.notebook_slug] = str(exc)

        return ExportBatchResult(
            succeeded_targets=succeeded_targets,
            failed_targets=failed_targets,
            library_paths=library_paths,
        )

    def _prepare_export_docs(
        self,
        sources: Sequence[SourceDocument],
        *,
        lossless: bool,
    ) -> tuple[list[SourceDocument], dict[str, tuple[str, int]]]:
        """Prepare documents for bundling, preserving text verbatim when lossless=True."""
        if lossless:
            return list(sources), {}
        split_docs: list[SourceDocument] = []
        doc_part_map: dict[str, tuple[str, int]] = {}
        for doc in sources:
            parts = self.compaction_engine.split_oversized_document(doc, max_words=450_000)
            split_docs.extend(parts)
            orig_id = doc.id or doc.source_id
            for part in parts:
                doc_part_map[part.id] = (orig_id, getattr(part, "part_index", 0))
        return split_docs, doc_part_map

    def _export_to_target(
        self,
        target: ExportTargetRequest,
        sources: Sequence[SourceDocument],
        total_words: int,
        max_words: int | None,
        lossless: bool = True,  # noqa: FBT001, FBT002
    ) -> None:
        """Execute single target export and commit ledger entries per target."""
        ledger = self.ledger_service.load_ledger()
        bundle_prefix = _bundle_key_prefix(target.target_type, target.notebook_slug)
        existing_bundles = [b for bk, b in ledger.bundles.items() if bk.startswith(bundle_prefix)]

        effective_max = self.compaction_engine.compute_slot_aware_max_words(
            existing_bundle_count=len(existing_bundles),
            total_words=total_words,
            configured_max_words=max_words or 450_000,
        )

        split_docs, doc_part_map = self._prepare_export_docs(sources, lossless=lossless)

        bundles = self.consolidation_engine.consolidate(
            split_docs,
            notebook_name=target.notebook_name,
            max_words=effective_max,
            lossless=lossless,
        )

        remote_nb_id = ""
        if target.provider is not None:
            if lossless:
                self.compaction_engine.verify_lossless_roundtrip(
                    split_docs, bundles, raise_on_error=True
                )
            remote_nb_id = target.provider.ensure_notebook_exists(target.notebook_name)

        entries_to_commit: list[SyncLedgerEntry] = []
        bundles_to_commit: list[BundleManifest] = []
        now = datetime.now(UTC).isoformat()
        doc_by_id = {d.id: d for d in split_docs}
        seen_lossless_parts: dict[str, int] = {}

        for bundle in bundles:
            remote_source_id: str | None = None
            if target.provider is not None:
                bundle_doc = SourceDocument(
                    id=bundle.id,
                    title=bundle.title,
                    content=bundle.content,
                )
                remote_source_id = target.provider.upload_document(remote_nb_id, bundle_doc)

            member_hashes: dict[str, str] = {}
            member_ids = (
                list(bundle.source_ids) if bundle.source_ids else [d.id for d in split_docs]
            )

            for mid in member_ids:
                if lossless:
                    orig_id = mid
                    part_idx = seen_lossless_parts.get(mid, 0)
                    seen_lossless_parts[mid] = part_idx + 1
                else:
                    orig_id, part_idx = doc_part_map.get(mid, (mid, 0))
                m_doc = doc_by_id.get(mid)
                content_h = m_doc.content_hash.hash_value if m_doc and m_doc.content_hash else ""
                if not content_h and m_doc:
                    content_h = ContentHash.from_payload(m_doc.content).hash_value
                member_hashes[orig_id] = content_h

                logical_h = (
                    ContentHash.from_logical_payload(m_doc.content).hash_value
                    if m_doc
                    else content_h
                )
                title = m_doc.title if m_doc else orig_id

                entries_to_commit.append(
                    SyncLedgerEntry(
                        source_id=orig_id,
                        part_index=part_idx,
                        title=title,
                        content_hash=content_h,
                        logical_hash=logical_h,
                        target_type=target.target_type,
                        notebook_slug=target.notebook_slug,
                        bundle_id=bundle.id,
                        remote_source_id=remote_source_id,
                        last_synced_at=now,
                        locally_deleted=False,
                    )
                )

            manifest = BundleManifest(
                bundle_id=bundle.id,
                generation=1,
                remote_source_id=remote_source_id,
                member_source_ids=list(member_hashes.keys()),
                member_content_hashes=member_hashes,
                word_count=bundle.word_count,
                pending_delete=False,
            )
            bundles_to_commit.append(manifest)

        self.ledger_service.commit_export_mapping(
            notebook_slug=target.notebook_slug,
            target_type=target.target_type,
            entries=entries_to_commit,
            bundles=bundles_to_commit,
        )

    def preview_selective_removal(
        self,
        notebook_slug: str,
        source_ids: Sequence[str],
        workspace_dir: Path | str,
        target_type: str = "notebooklm",
    ) -> SelectiveRemovalPreview:
        """Preview affected bundles and check sibling resolution before remote mutations."""
        ledger = self.ledger_service.load_ledger()
        norm_source_set = {normalize_source_id_key(sid) for sid in source_ids} | set(source_ids)

        standalone_remote_ids: list[str] = []
        affected_bundles: list[BundleManifest] = []
        missing_siblings: list[str] = []
        ws_path = Path(workspace_dir).resolve()

        bundle_prefix = _bundle_key_prefix(target_type, notebook_slug)
        for bk, bundle in ledger.bundles.items():
            if not bk.startswith(bundle_prefix):
                continue

            matching_members = [
                m
                for m in bundle.member_source_ids
                if m in norm_source_set or normalize_source_id_key(m) in norm_source_set
            ]
            surviving_members = [m for m in bundle.member_source_ids if m not in matching_members]

            if not matching_members:
                continue

            if not surviving_members:
                if bundle.remote_source_id:
                    standalone_remote_ids.append(bundle.remote_source_id)
            else:
                affected_bundles.append(bundle)
                for sib in surviving_members:
                    sha = bundle.member_content_hashes.get(sib, "")
                    resolved = self._can_resolve_sibling(sib, sha, ws_path)
                    if not resolved and sib not in missing_siblings:
                        missing_siblings.append(sib)

        return SelectiveRemovalPreview(
            notebook_slug=notebook_slug,
            standalone_remote_ids=standalone_remote_ids,
            affected_bundles=affected_bundles,
            missing_siblings=missing_siblings,
        )

    def _can_resolve_sibling(self, source_id: str, sha256: str, workspace_dir: Path) -> bool:
        """Check if surviving sibling can be resolved from local disk or CAS blob sidecar."""
        ws_resolved = workspace_dir.resolve()
        norm_id = normalize_source_id_key(source_id)
        for ext in ("", ".md"):
            for name in (source_id, norm_id):
                try:
                    candidate = (ws_resolved / f"{name}{ext}").resolve()
                    if candidate.is_relative_to(ws_resolved) and candidate.is_file():
                        return True
                except (OSError, ValueError):
                    continue

        if sha256:
            doc = self.library_service.resolve_blob_document(sha256, workspace_dir)
            if doc is not None:
                return True
        return False

    def _resolve_sibling_doc(
        self, source_id: str, sha256: str, workspace_dir: Path
    ) -> SourceDocument | None:
        """Resolve a surviving sibling SourceDocument from disk or CAS blob."""
        ws_resolved = workspace_dir.resolve()
        norm_id = normalize_source_id_key(source_id)
        for ext in ("", ".md"):
            for name in (source_id, norm_id):
                try:
                    candidate = (ws_resolved / f"{name}{ext}").resolve()
                    if not candidate.is_relative_to(ws_resolved) or not candidate.is_file():
                        continue
                    content = candidate.read_text(encoding="utf-8")
                    return SourceDocument(
                        id=source_id,
                        title=candidate.stem,
                        content=content,
                    )
                except (OSError, UnicodeDecodeError, ValueError):
                    continue

        if sha256:
            return self.library_service.resolve_blob_document(sha256, workspace_dir)
        return None

    def _execute_standalone_deletions(
        self,
        remote_nb_id: str,
        standalone_remote_ids: Sequence[str],
        notebook_slug: str,
        target_type: str,
        target_provider: TargetProvider,
    ) -> list[str]:
        """Delete standalone bundles remotely and remove from ledger."""
        deleted: list[str] = []
        for r_id in standalone_remote_ids:
            target_provider.delete_source(remote_nb_id, r_id)
            deleted.append(r_id)

        ledger = self.ledger_service.load_ledger()
        bundle_prefix = _bundle_key_prefix(target_type, notebook_slug)
        for bk, bundle in list(ledger.bundles.items()):
            if bk.startswith(bundle_prefix) and bundle.remote_source_id in standalone_remote_ids:
                self.ledger_service.clear_pending_delete(
                    target_type, notebook_slug, bundle.bundle_id
                )
        return deleted

    def _repack_single_bundle(  # noqa: PLR0913
        self,
        bundle: BundleManifest,
        surviving_ids: list[str],
        notebook_slug: str,
        remote_nb_id: str,
        target_type: str,
        target_provider: TargetProvider,
        ws_path: Path,
        allow_quota_swap: bool,  # noqa: FBT001
    ) -> tuple[str | None, str | None, list[str]]:
        """Re-pack a single affected composite bundle with quota and phase handling."""
        surviving_docs: list[SourceDocument] = []
        skipped_missing: list[str] = []
        for sid in surviving_ids:
            sha = bundle.member_content_hashes.get(sid, "")
            s_doc = self._resolve_sibling_doc(sid, sha, ws_path)
            if s_doc is not None:
                surviving_docs.append(s_doc)
            else:
                skipped_missing.append(sid)

        if not surviving_docs:
            return None, None, skipped_missing

        repacked = self.consolidation_engine.consolidate(
            surviving_docs,
            notebook_name=notebook_slug,
        )
        primary_repack = (
            repacked[0]
            if repacked
            else ConsolidatedSource(
                id=f"repack_{uuid4().hex[:8]}", title="Repacked Bundle", content=""
            )
        )

        replacement_doc = SourceDocument(
            id=primary_repack.id,
            title=primary_repack.title,
            content=primary_repack.content,
        )

        existing_sources = target_provider.list_sources(remote_nb_id)
        if len(existing_sources) >= NOTEBOOK_MAX_QUOTA:
            if not allow_quota_swap:
                msg = (
                    f"Notebook '{notebook_slug}' has reached 50-source quota ceiling. "
                    "allow_quota_swap required to replace bundles."
                )
                raise NotebookCapacityExceededError(msg)
            # Quota swap: delete old first, then upload replacement
            if bundle.remote_source_id:
                self.ledger_service.mark_pending_delete(
                    target_type, notebook_slug, bundle.bundle_id
                )
                target_provider.delete_source(remote_nb_id, bundle.remote_source_id)
            uploaded_id = target_provider.upload_document(remote_nb_id, replacement_doc)
            self.ledger_service.clear_pending_delete(target_type, notebook_slug, bundle.bundle_id)
        else:
            # Phase 1: Upload replacement B'
            uploaded_id = target_provider.upload_document(remote_nb_id, replacement_doc)
            self.ledger_service.mark_pending_delete(target_type, notebook_slug, bundle.bundle_id)
            # Phase 2: Delete obsolete bundle B
            if bundle.remote_source_id:
                target_provider.delete_source(remote_nb_id, bundle.remote_source_id)
            self.ledger_service.clear_pending_delete(target_type, notebook_slug, bundle.bundle_id)

        new_manifest = BundleManifest(
            bundle_id=primary_repack.id,
            generation=bundle.generation + 1,
            remote_source_id=uploaded_id,
            member_source_ids=surviving_ids,
            member_content_hashes={
                s: bundle.member_content_hashes.get(s, "") for s in surviving_ids
            },
            word_count=primary_repack.word_count,
            pending_delete=False,
        )
        now = datetime.now(UTC).isoformat()
        new_entries = [
            SyncLedgerEntry(
                source_id=d.id,
                part_index=0,
                title=d.title,
                content_hash=bundle.member_content_hashes.get(d.id, ""),
                logical_hash=bundle.member_content_hashes.get(d.id, ""),
                target_type=target_type,
                notebook_slug=notebook_slug,
                bundle_id=primary_repack.id,
                remote_source_id=uploaded_id,
                last_synced_at=now,
                locally_deleted=False,
            )
            for d in surviving_docs
        ]
        self.ledger_service.commit_export_mapping(
            notebook_slug=notebook_slug,
            target_type=target_type,
            entries=new_entries,
            bundles=[new_manifest],
        )
        return bundle.remote_source_id, uploaded_id, skipped_missing

    def remove_sources_from_notebook(  # noqa: PLR0913
        self,
        notebook_slug: str,
        source_ids: Sequence[str],
        workspace_dir: Path | str,
        target_provider: TargetProvider,
        target_type: str = "notebooklm",
        delete_full_bundle: bool = False,  # noqa: FBT001, FBT002
        allow_quota_swap: bool = False,  # noqa: FBT001, FBT002
    ) -> SelectiveRemovalResult:
        """Selectively remove sources from a notebook, re-packing bundles losslessly."""
        self.reconcile_pending_deletes(workspace_dir, target_provider)

        preview = self.preview_selective_removal(
            notebook_slug=notebook_slug,
            source_ids=source_ids,
            workspace_dir=workspace_dir,
            target_type=target_type,
        )

        if preview.missing_siblings and not delete_full_bundle:
            msg = (
                f"Missing sibling sources for bundle re-packing: {preview.missing_siblings}. "
                "Confirm delete_full_bundle to proceed."
            )
            raise ValidationError(msg)

        remote_nb_id = target_provider.ensure_notebook_exists(notebook_slug)
        deleted_remote_ids = self._execute_standalone_deletions(
            remote_nb_id=remote_nb_id,
            standalone_remote_ids=preview.standalone_remote_ids,
            notebook_slug=notebook_slug,
            target_type=target_type,
            target_provider=target_provider,
        )
        uploaded_bundle_ids: list[str] = []
        skipped_missing: list[str] = []

        ws_path = Path(workspace_dir).resolve()
        norm_source_set = {normalize_source_id_key(sid) for sid in source_ids} | set(source_ids)

        for bundle in preview.affected_bundles:
            surviving_ids = [
                m
                for m in bundle.member_source_ids
                if m not in norm_source_set and normalize_source_id_key(m) not in norm_source_set
            ]

            if not surviving_ids or (
                delete_full_bundle and any(s in preview.missing_siblings for s in surviving_ids)
            ):
                if bundle.remote_source_id:
                    target_provider.delete_source(remote_nb_id, bundle.remote_source_id)
                    deleted_remote_ids.append(bundle.remote_source_id)
                self.ledger_service.clear_pending_delete(
                    target_type, notebook_slug, bundle.bundle_id
                )
                continue

            del_id, up_id, sk_missing = self._repack_single_bundle(
                bundle=bundle,
                surviving_ids=surviving_ids,
                notebook_slug=notebook_slug,
                remote_nb_id=remote_nb_id,
                target_type=target_type,
                target_provider=target_provider,
                ws_path=ws_path,
                allow_quota_swap=allow_quota_swap,
            )
            if del_id and del_id not in deleted_remote_ids:
                deleted_remote_ids.append(del_id)
            if up_id:
                uploaded_bundle_ids.append(up_id)
            skipped_missing.extend(sk_missing)

        # Remove deleted entries for notebook_slug only
        with self._ledger_lock:
            current_ledger = self.ledger_service.load_ledger()
            keys_to_remove = [
                k
                for k, e in current_ledger.entries.items()
                if e.target_type == target_type
                and e.notebook_slug == notebook_slug
                and (
                    e.source_id in norm_source_set
                    or normalize_source_id_key(e.source_id) in norm_source_set
                )
            ]
            for k in keys_to_remove:
                del current_ledger.entries[k]
            self.ledger_service.save_ledger(current_ledger)

        remaining = sum(1 for b in current_ledger.bundles.values() if b.pending_delete)
        return SelectiveRemovalResult(
            deleted_remote_ids=deleted_remote_ids,
            uploaded_bundle_ids=uploaded_bundle_ids,
            skipped_missing_siblings=skipped_missing,
            pending_deletes_remaining=remaining,
        )

    def plan_local_deletion(
        self,
        paths: Sequence[Path],
        workspace_dir: Path | str | None = None,
    ) -> LocalDeletionPlan:
        """Inspect candidate paths for deletion and derive linked remote notebooks."""
        _ = workspace_dir
        candidates = list(paths)
        linked_map: dict[str, list[str]] = {}

        for path in candidates:
            source_id = path.stem
            links = list(self.ledger_service.get_linked_notebooks(source_id))
            if not links:
                links = list(self.ledger_service.get_linked_notebooks(path.name))
            if links:
                linked_map[str(path)] = links

        return LocalDeletionPlan(
            deleted_candidates=candidates,
            linked_notebooks=linked_map,
        )

    def _resolve_deletion_source_ids(self, path: Path) -> set[str]:
        """Collect matching ledger source_id values from path and optional frontmatter."""
        candidate_ids: set[str] = {path.stem, path.name}
        try:
            if path.is_file() and path.suffix.lower() == ".md":
                raw_text = path.read_text(encoding="utf-8")
                fm_data, _ = self.library_service.split_frontmatter(raw_text)
                for key in ("source_id", "id"):
                    val = fm_data.get(key)
                    if val is not None:
                        val_str = str(val).strip()
                        if val_str:
                            candidate_ids.add(val_str)
        except (OSError, UnicodeDecodeError):
            logger.debug("Could not read frontmatter from '%s' before deletion", path)
        return candidate_ids

    def _check_blobs_dir_writable(
        self,
        paths: Sequence[Path],
        workspace_dir: Path | str,
    ) -> dict[Path, str]:
        """Return per-path errors if an existing CAS blobs directory is not writable."""
        blobs_dir = Path(workspace_dir).resolve() / ".library" / "blobs"
        if not paths or not blobs_dir.is_dir() or os.access(blobs_dir, os.W_OK | os.X_OK):
            return {}
        msg = f"Permission denied: blobs directory '{blobs_dir}' is not writable"
        logger.warning("%s", msg)
        return dict.fromkeys(paths, msg)

    def _vacuum_after_deletion(
        self,
        deleted_paths: Sequence[Path],
        deleted_source_ids: Sequence[str],
        failed_paths: dict[Path, str],
        workspace_dir: Path | str,
    ) -> list[str]:
        """Run CAS vacuum for deleted source IDs, capturing PermissionError/OSError."""
        if not deleted_source_ids:
            return []
        try:
            tombstoned = self.library_service.tombstone_and_vacuum(
                source_ids=deleted_source_ids,
                active_ledger=self.ledger_service.load_ledger(),
                workspace_dir=workspace_dir,
            )
        except (PermissionError, OSError) as exc:
            blobs_dir = Path(workspace_dir).resolve() / ".library" / "blobs"
            logger.warning("Failed to vacuum tombstoned blobs in '%s': %s", blobs_dir, exc)
            for path in deleted_paths:
                failed_paths.setdefault(path, str(exc))
            return []
        return [str(p) for p in tombstoned]

    def _prune_deleted_remote_sources(
        self,
        deleted_match_ids: Sequence[str],
        deleted_source_ids: Sequence[str],
        workspace_dir: Path | str,
        target_provider: TargetProvider | None,
        linked_slugs: Sequence[str] | None = None,
    ) -> SelectiveRemovalResult | None:
        """Remove deleted sources from all linked remote notebooks when requested."""
        if target_provider is None or not deleted_match_ids:
            return None
        all_linked_slugs = (
            set(linked_slugs)
            if linked_slugs is not None
            else {
                slug
                for sid in deleted_match_ids
                for slug in self.ledger_service.get_linked_notebooks(sid)
            }
        )
        deleted_remote_ids: list[str] = []
        uploaded_bundle_ids: list[str] = []
        skipped_missing_siblings: list[str] = []
        pending_deletes_remaining = 0
        for slug in sorted(all_linked_slugs):
            res = self.remove_sources_from_notebook(
                notebook_slug=slug,
                source_ids=deleted_source_ids,
                workspace_dir=workspace_dir,
                target_provider=target_provider,
            )
            for rid in res.deleted_remote_ids:
                if rid not in deleted_remote_ids:
                    deleted_remote_ids.append(rid)
            for bid in res.uploaded_bundle_ids:
                if bid not in uploaded_bundle_ids:
                    uploaded_bundle_ids.append(bid)
            for sid in res.skipped_missing_siblings:
                if sid not in skipped_missing_siblings:
                    skipped_missing_siblings.append(sid)
            pending_deletes_remaining += res.pending_deletes_remaining
        if not all_linked_slugs:
            return None
        return SelectiveRemovalResult(
            deleted_remote_ids=deleted_remote_ids,
            uploaded_bundle_ids=uploaded_bundle_ids,
            skipped_missing_siblings=skipped_missing_siblings,
            pending_deletes_remaining=pending_deletes_remaining,
        )

    @staticmethod
    def _record_deleted_ids(
        path: Path,
        match_ids: set[str],
        deleted_source_ids: list[str],
        deleted_match_ids: list[str],
    ) -> None:
        """Append path stem and resolved frontmatter IDs without duplicates."""
        if path.stem not in deleted_source_ids:
            deleted_source_ids.append(path.stem)
        for mid in sorted(match_ids):
            if mid not in deleted_match_ids:
                deleted_match_ids.append(mid)
            if mid != path.name and mid not in deleted_source_ids:
                deleted_source_ids.append(mid)

    def delete_local_sources(
        self,
        paths: Sequence[Path],
        workspace_dir: Path | str,
        remove_remote: bool = False,  # noqa: FBT001, FBT002
        target_provider: TargetProvider | None = None,
    ) -> LocalDeletionResult:
        """Safely delete local sources with permission capture, retaining CAS blobs."""
        deleted_paths: list[Path] = []
        failed_paths: dict[Path, str] = self._check_blobs_dir_writable(paths, workspace_dir)
        if failed_paths:
            return LocalDeletionResult(
                deleted_paths=[],
                failed_paths=failed_paths,
                tombstoned_blobs=[],
                remote_result=None,
            )

        deleted_source_ids: list[str] = []
        deleted_match_ids: list[str] = []
        linked_slugs_to_prune: set[str] = set()
        with self._ledger_lock:
            ledger = self.ledger_service.load_ledger()

            for path in paths:
                try:
                    match_ids = self._resolve_deletion_source_ids(path)
                    if path.exists():
                        path.unlink()
                    deleted_paths.append(path)
                    self._record_deleted_ids(path, match_ids, deleted_source_ids, deleted_match_ids)
                    for e in ledger.entries.values():
                        if e.source_id in match_ids:
                            if remove_remote and not e.locally_deleted:
                                slug = (
                                    e.notebook_slug
                                    or e.target_destination_name
                                    or e.target_destination_id
                                )
                                if slug:
                                    linked_slugs_to_prune.add(slug)
                            e.locally_deleted = True
                except (PermissionError, OSError) as exc:
                    logger.warning("Failed to delete local file '%s': %s", path, exc)
                    failed_paths[path] = str(exc)

            if deleted_paths:
                self.ledger_service.save_ledger(ledger)

        remote_res = (
            self._prune_deleted_remote_sources(
                deleted_match_ids,
                deleted_source_ids,
                workspace_dir,
                target_provider,
                linked_slugs=sorted(linked_slugs_to_prune),
            )
            if remove_remote
            else None
        )
        tombstoned_blobs = self._vacuum_after_deletion(
            deleted_paths,
            deleted_source_ids,
            failed_paths,
            workspace_dir,
        )

        return LocalDeletionResult(
            deleted_paths=deleted_paths,
            failed_paths=failed_paths,
            tombstoned_blobs=tombstoned_blobs,
            remote_result=remote_res,
        )

    def _resolve_isolated_sources(
        self,
        notebook_name: str,
        sources: Sequence[SourceDocument] | None = None,
        active_notebook: str | None = None,
        workspace_state: object | None = None,
    ) -> Sequence[SourceDocument] | None:
        """Resolve sources while strictly gating active notebook cache fallbacks (TD-028/TD-029)."""
        if sources is not None:
            return sources
        if workspace_state is None:
            return None

        target_slug = sanitize_notebook_slug(notebook_name)
        sessions = getattr(workspace_state, "sessions", None)
        if isinstance(sessions, dict) and target_slug in sessions:
            sess = sessions[target_slug]
            sess_docs = getattr(sess, "extracted_documents", [])
            if sess_docs:
                return list(sess_docs)

        act_nb = active_notebook or getattr(workspace_state, "active_notebook", None)
        if act_nb and sanitize_notebook_slug(act_nb) == target_slug:
            extracted = getattr(workspace_state, "extracted_documents", [])
            if extracted:
                return list(extracted)

        # Do not leak other notebooks' extracted documents!
        return []

    def preview_compaction(  # noqa: PLR0913
        self,
        notebook_name: str,
        sources: Sequence[SourceDocument] | None = None,
        max_words: int | None = None,
        *,
        active_notebook: str | None = None,
        workspace_state: object | None = None,
        archive_dir: Path | str | None = None,
        target_mode: CompactionTargetMode | str | None = None,
        new_notebook_name: str = "",
        skipped_unextractable: Sequence[str] | None = None,
    ) -> CompactionResult:
        """Preview compaction metrics for a notebook without performing remote mutations."""
        resolved_sources = self._resolve_isolated_sources(
            notebook_name=notebook_name,
            sources=sources,
            active_notebook=active_notebook,
            workspace_state=workspace_state,
        )
        kwargs: dict[str, Any] = {}
        if archive_dir is not None:
            kwargs["archive_dir"] = archive_dir
        if target_mode is not None:
            kwargs["target_mode"] = target_mode
        if new_notebook_name:
            kwargs["new_notebook_name"] = new_notebook_name
        if skipped_unextractable is not None:
            kwargs["skipped_unextractable"] = skipped_unextractable

        return self.compaction_engine.compact_notebook(
            notebook_name=notebook_name,
            sources=resolved_sources,
            max_words=max_words,
            dry_run=True,
            **kwargs,
        )

    def execute_compaction(  # noqa: PLR0913
        self,
        notebook_name: str,
        target_provider: TargetProvider | None = None,
        sources: Sequence[SourceDocument] | None = None,
        max_words: int | None = None,
        *,
        active_notebook: str | None = None,
        workspace_state: object | None = None,
        archive_dir: Path | str | None = None,
        target_mode: CompactionTargetMode | str | None = None,
        confirm_replace: bool = False,
        new_notebook_name: str = "",
        skipped_unextractable: Sequence[str] | None = None,
        auto_fix_metadata: bool = False,
        sync_anyway: bool = False,
        audit_consent_cb: Callable[[MetadataAuditReport], bool] | None = None,
    ) -> CompactionResult:
        """Execute single notebook compaction with remote mutations and state tracking."""
        resolved_sources = self._resolve_isolated_sources(
            notebook_name=notebook_name,
            sources=sources,
            active_notebook=active_notebook,
            workspace_state=workspace_state,
        )

        # Feature 36.3 Pre-update metadata audit gate
        if resolved_sources:
            target_slug = sanitize_notebook_slug(notebook_name)
            resolved_sources = self._run_audit_gate(
                docs=resolved_sources,
                target_type="notebooklm",
                destination_id=target_slug,
                auto_fix_metadata=auto_fix_metadata,
                sync_anyway=sync_anyway,
                audit_consent_cb=audit_consent_cb,
            )

        kwargs: dict[str, Any] = {}
        if archive_dir is not None:
            kwargs["archive_dir"] = archive_dir
        if target_mode is not None:
            kwargs["target_mode"] = target_mode
        if confirm_replace:
            kwargs["confirm_replace"] = confirm_replace
        if new_notebook_name:
            kwargs["new_notebook_name"] = new_notebook_name
        if skipped_unextractable is not None:
            kwargs["skipped_unextractable"] = skipped_unextractable

        return self.compaction_engine.compact_notebook(
            notebook_name=notebook_name,
            target_provider=target_provider,
            sources=resolved_sources,
            max_words=max_words,
            dry_run=False,
            **kwargs,
        )

    def execute_merge(  # noqa: PLR0913
        self,
        source_notebooks: Sequence[object],
        target_notebook_name: str,
        target_provider: TargetProvider | None = None,
        dry_run: bool = False,  # noqa: FBT001, FBT002
        *,
        allow_overwrite: bool | None = None,
        existing_destination_titles: Sequence[str] | None = None,
        skipped_unextractable: Sequence[str] | None = None,
        auto_fix_metadata: bool = False,
        sync_anyway: bool = False,
        audit_consent_cb: Callable[[MetadataAuditReport], bool] | None = None,
    ) -> MultiNotebookConsolidationResult:
        """Consolidate and compact source documents across multiple notebooks."""
        effective_source_notebooks: Sequence[object] = source_notebooks
        if not dry_run:
            candidate_docs = _extract_merge_candidate_docs(source_notebooks)
            if candidate_docs:
                target_slug = sanitize_notebook_slug(target_notebook_name)
                repaired_docs = list(
                    self._run_audit_gate(
                        docs=candidate_docs,
                        target_type="notebooklm",
                        destination_id=target_slug,
                        auto_fix_metadata=auto_fix_metadata,
                        sync_anyway=sync_anyway,
                        audit_consent_cb=audit_consent_cb,
                    )
                )
                effective_source_notebooks = _propagate_repaired_merge_docs(
                    source_notebooks=source_notebooks,
                    repaired_docs=repaired_docs,
                )

        return self.multi_consolidation_engine.consolidate_multi_notebooks(
            source_notebooks=effective_source_notebooks,
            target_notebook_name=target_notebook_name,
            target_provider=target_provider,
            dry_run=dry_run,
            allow_overwrite=allow_overwrite,
            existing_destination_titles=existing_destination_titles,
            skipped_unextractable=skipped_unextractable,
        )

    def export_to_obsidian(
        self,
        documents: Sequence[SourceDocument | ConsolidatedSource],
        vault_dir: Path | str,
        notebook_name: str | None = None,
        generate_index: bool = True,  # noqa: FBT001, FBT002
    ) -> list[Path]:
        """Export documents or compacted bundles to Obsidian vault directory (TD-036)."""
        exporter = ObsidianExporter()
        dest_root = Path(vault_dir).expanduser()
        dest_root.mkdir(parents=True, exist_ok=True)
        resolved_notebook = (
            notebook_name.strip()
            if isinstance(notebook_name, str) and notebook_name.strip()
            else None
        )
        return exporter.export_vault(
            documents=list(documents),
            vault_dir=dest_root,
            generate_index=generate_index,
            notebook_name=resolved_notebook,
        )

    def export_to_cloud_backup(
        self,
        documents: Sequence[SourceDocument | ConsolidatedSource],
        backup_dir: Path | str,
        notebook_name: str | None = None,
        timestamped: bool = False,  # noqa: FBT001, FBT002
    ) -> Path:
        """Create cloud backup archive directory containing documents or bundles (TD-036)."""
        root = Path(backup_dir).expanduser()
        clean_slug = sanitize_notebook_slug(notebook_name or "default")
        if timestamped:
            ts = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")
            target_dir = root / f"{clean_slug}_{ts}"
        else:
            target_dir = root / clean_slug
        target_dir.mkdir(parents=True, exist_ok=True)
        seen_names: set[str] = set()
        for idx, doc in enumerate(documents, 1):
            doc_id = doc.id or f"doc_{idx}"
            clean_file = sanitize_notebook_slug(doc.title or doc_id)
            if clean_file in seen_names:
                clean_file = f"{clean_file}_{sanitize_notebook_slug(doc_id)}"
            base_name = clean_file
            counter = 2
            while clean_file in seen_names:
                clean_file = f"{base_name}_{counter}"
                counter += 1
            seen_names.add(clean_file)
            target_file = target_dir / f"{clean_file}.md"
            header = f"# {doc.title}\n\n" if doc.title and not doc.content.startswith("#") else ""
            target_file.write_text(header + doc.content, encoding="utf-8")
        return target_dir

"""TargetPullService: Bidirectional target pull with 3-way conflict resolution (Feature 37.3)."""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING

from notebookbridge.domain.exceptions import MetadataAuditError
from notebookbridge.domain.models import (
    ContentHash,
    ContextMetadata,
    SourceDocument,
    sanitize_notebook_slug,
)
from notebookbridge.domain.state import normalize_source_id_key
from notebookbridge.services.metadata_audit import MetadataAuditReport, MetadataAuditService
from notebookbridge.services.source_library import (
    SourceLibraryService,
    _split_frontmatter,
    validate_library_folder_name,
)
from notebookbridge.services.sync_ledger import (
    SyncLedgerEntry,
    SyncLedgerService,
    SyncMappingLedger,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping

    from notebookbridge.domain.models import SourceLibraryEntry
    from notebookbridge.domain.target import TargetProvider

logger = logging.getLogger(__name__)

__all__ = [
    "PullConflictItem",
    "PullConflictPolicy",
    "PullExecutionResult",
    "PullPreviewResult",
    "TargetPullService",
]


class PullConflictPolicy(StrEnum):
    """Resolution policy when a remote pull conflicts with local edits."""

    KEEP_BOTH = "keep_both"
    OVERWRITE_LOCAL = "overwrite_local"
    SKIP = "skip"


@dataclass(frozen=True)
class PullConflictItem:
    """3-way conflict classification item for a pulled source document."""

    source_id: str
    title: str
    local_path: Path | None
    remote_hash: str
    ledger_hash: str
    local_hash: str
    status: str  # "concurrent_conflict" | "local_ahead"
    proposed_keep_both_path: Path | None = None
    message: str = ""


@dataclass(frozen=True)
class PullPreviewResult:
    """Non-destructive preview of a target pull operation."""

    target_type: str
    destination_id: str
    destination_name: str
    pulled_documents: list[SourceDocument] = field(default_factory=list)
    new_documents: list[SourceDocument] = field(default_factory=list)
    identical_source_ids: list[str] = field(default_factory=list)
    fast_forward_documents: list[SourceDocument] = field(default_factory=list)
    local_ahead_items: list[PullConflictItem] = field(default_factory=list)
    conflicts: list[PullConflictItem] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class PullExecutionResult:
    """Outcome summary of an executed bidirectional target pull."""

    target_type: str
    destination_id: str
    destination_name: str
    written_paths: list[Path] = field(default_factory=list)
    linked_source_ids: list[str] = field(default_factory=list)
    fast_forwarded_source_ids: list[str] = field(default_factory=list)
    local_ahead_source_ids: list[str] = field(default_factory=list)
    conflict_resolutions: dict[str, str] = field(default_factory=dict)
    skipped_source_ids: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    audit_report: MetadataAuditReport | None = None


@dataclass
class _ClassifiedDoc:
    """Internal classification record linking a pulled doc with local/ledger state."""

    doc: SourceDocument
    remote_hash: str
    logical_hash: str
    status: str  # new_remote | identical | fast_forward | local_ahead | conflict
    local_path: Path | None = None
    local_entry: SourceLibraryEntry | None = None
    local_hash: str = ""
    ledger_hash: str = ""
    conflict_item: PullConflictItem | None = None


@dataclass
class _PullClassificationBundle:
    """Internal aggregate of all classified items during pull preview/execution."""

    target_type: str
    destination_id: str
    destination_name: str
    dest_slug: str
    ws_path: Path
    clean_subdir: str
    target_dir: Path
    pulled_docs: list[SourceDocument]
    classified: list[_ClassifiedDoc]
    warnings: list[str]
    provider_meta: dict[str, dict[str, str]]


def _derive_expected_filename(doc: SourceDocument) -> str:
    """Derive deterministic .md filename matching SourceLibraryService.write_source."""
    meta = doc.metadata
    if meta and meta.filename:
        safe_name = Path(meta.filename).name
        if safe_name and safe_name not in {".", ".."}:
            return safe_name if safe_name.endswith(".md") else f"{safe_name}.md"
    base = doc.title or doc.id or doc.source_id or "source"
    return f"{sanitize_notebook_slug(base)}.md"


def _propose_keep_both_path(
    local_path: Path, date_str: str, reserved_paths: set[Path] | None = None
) -> Path:
    """Generate a non-colliding <stem>_pulled_<date>.md path alongside local_path."""
    taken = reserved_paths if reserved_paths is not None else set()
    candidate = local_path.parent / f"{local_path.stem}_pulled_{date_str}.md"
    if not candidate.exists() and candidate not in taken:
        return candidate
    idx = 2
    while True:
        numbered = local_path.parent / f"{local_path.stem}_pulled_{date_str}_{idx}.md"
        if not numbered.exists() and numbered not in taken:
            return numbered
        idx += 1


def _find_matching_ledger_entry(  # noqa: PLR0913
    ledger: SyncMappingLedger,
    source_id: str,
    target_type: str,
    destination_id: str,
    dest_slug: str,
    destination_name: str,
) -> SyncLedgerEntry | None:
    """Find active SyncLedgerEntry matching source_id and target destination."""
    norm_sid = normalize_source_id_key(source_id)
    dest_candidates = {d for d in (destination_id, dest_slug, destination_name) if d}
    for entry in ledger.entries.values():
        if entry.locally_deleted or entry.target_type != target_type:
            continue
        entry_dests = {
            d
            for d in (
                entry.target_destination_id,
                entry.notebook_slug,
                entry.target_destination_name,
            )
            if d
        }
        if not (dest_candidates & entry_dests):
            continue
        if entry.source_id == source_id or normalize_source_id_key(entry.source_id) == norm_sid:
            return entry
    return None


def _compute_remote_hashes(doc: SourceDocument) -> tuple[str, str]:
    """Compute (raw_body_hash, logical_body_hash) excluding any YAML frontmatter."""
    _, body = _split_frontmatter(doc.content)
    raw_h = ContentHash.from_payload(body).hash_value
    logical_h = ContentHash.from_logical_payload(body).hash_value
    return raw_h, logical_h


def _prepare_keep_both_doc(  # noqa: PLR0913
    doc: SourceDocument,
    keep_path: Path,
    ws_path: Path,
    local_entry: SourceLibraryEntry | None,
    date_str: str,
    existing_source_ids: set[str] | None = None,
) -> tuple[SourceDocument, str]:
    """Clone doc with non-colliding filename and distinct source_id if colliding."""
    new_subdir = (
        "" if keep_path.parent == ws_path else keep_path.parent.relative_to(ws_path).as_posix()
    )
    known_ids = existing_source_ids if existing_source_ids is not None else set()
    known_norm = {normalize_source_id_key(sid) for sid in known_ids if sid}
    if local_entry is not None and local_entry.source_id:
        known_ids.add(local_entry.source_id)
        known_norm.add(normalize_source_id_key(local_entry.source_id))

    new_id = doc.id
    collides_with_local = local_entry is not None and (
        local_entry.source_id == doc.id
        or normalize_source_id_key(local_entry.source_id) == normalize_source_id_key(doc.id)
    )
    collides_with_known = doc.id in known_ids or normalize_source_id_key(doc.id) in known_norm
    if collides_with_local or collides_with_known:
        suffix_match = re.search(rf"_pulled_{re.escape(date_str)}(_\d+)?$", keep_path.stem)
        path_suffix = suffix_match.group(1) or "" if suffix_match else ""
        base_pulled_id = f"{doc.id}_pulled_{date_str}"
        candidate_id = f"{base_pulled_id}{path_suffix}"
        counter = 2
        while candidate_id in known_ids or normalize_source_id_key(candidate_id) in known_norm:
            candidate_id = f"{base_pulled_id}_{counter}"
            counter += 1
        new_id = candidate_id
        known_ids.add(new_id)
    elif new_id:
        known_ids.add(new_id)

    base_meta = doc.metadata or ContextMetadata(title=doc.title)
    new_meta = replace(base_meta, filename=keep_path.name)
    updated_doc = SourceDocument(
        id=new_id,
        title=doc.title,
        content=doc.content,
        metadata=new_meta,
        content_hash=doc.content_hash,
        url=doc.url,
        part_index=doc.part_index,
    )
    return updated_doc, new_subdir


def _prepare_overwrite_doc(
    doc: SourceDocument,
    local_path: Path,
    ws_path: Path,
) -> tuple[SourceDocument, str]:
    """Prepare doc to overwrite an existing local file path in place."""
    target_subdir = (
        "" if local_path.parent == ws_path else local_path.parent.relative_to(ws_path).as_posix()
    )
    base_meta = doc.metadata or ContextMetadata(title=doc.title)
    new_meta = replace(base_meta, filename=local_path.name)
    updated_doc = SourceDocument(
        id=doc.id,
        title=doc.title,
        content=doc.content,
        metadata=new_meta,
        content_hash=doc.content_hash,
        url=doc.url,
        part_index=doc.part_index,
    )
    return updated_doc, target_subdir


class TargetPullService:
    """Service pulling sources from targets into Source Library with 3-way conflict detection."""

    def __init__(
        self,
        library_service: SourceLibraryService | None = None,
        ledger_service: SyncLedgerService | None = None,
        audit_service: MetadataAuditService | None = None,
        state_dir: Path | str | None = None,
    ) -> None:
        self.library_service = library_service or SourceLibraryService()
        self.ledger_service = ledger_service or SyncLedgerService(state_dir or ".")
        self.audit_service = audit_service or MetadataAuditService()

    def _classify_pull(
        self,
        provider: TargetProvider,
        destination_id: str,
        workspace_dir: Path | str,
        *,
        destination_name: str = "",
        relative_subdir: str = "",
    ) -> _PullClassificationBundle:
        ws_path = Path(workspace_dir).resolve()
        clean_subdir = validate_library_folder_name(relative_subdir)
        target_dir = (ws_path / clean_subdir).resolve() if clean_subdir else ws_path
        target_type = provider.target_name()
        resolved_name = destination_name.strip() or destination_id
        dest_slug = sanitize_notebook_slug(resolved_name)

        pulled_docs = provider.pull_sources(destination_id)
        raw_warnings = list(getattr(provider, "last_pull_warnings", []) or [])
        provider_meta = dict(getattr(provider, "last_pull_metadata", {}) or {})

        ledger = self.ledger_service.load_ledger()
        indexed_entries = self.library_service.index_workspace(ws_path, ledger=ledger)
        by_sid: dict[str, SourceLibraryEntry] = {}
        by_norm_sid: dict[str, SourceLibraryEntry] = {}
        by_path: dict[Path, SourceLibraryEntry] = {}
        for entry in indexed_entries:
            by_sid[entry.source_id] = entry
            by_norm_sid[normalize_source_id_key(entry.source_id)] = entry
            by_path[entry.path.resolve()] = entry

        date_str = datetime.now(UTC).strftime("%Y%m%d")
        classified: list[_ClassifiedDoc] = []
        warnings = list(raw_warnings)

        for doc in pulled_docs:
            sid = doc.id or doc.source_id
            remote_hash, logical_hash = _compute_remote_hashes(doc)
            expected_filename = _derive_expected_filename(doc)
            candidate_path = (target_dir / expected_filename).resolve()

            local_entry = (
                by_sid.get(sid)
                or by_norm_sid.get(normalize_source_id_key(sid))
                or by_path.get(candidate_path)
            )
            local_path: Path | None = None
            local_hash = ""
            if local_entry is not None and local_entry.path.is_file():
                local_path = local_entry.path
                local_hash = local_entry.content_hash
            elif candidate_path.is_file():
                local_path = candidate_path
                try:
                    raw_local = candidate_path.read_text(encoding="utf-8")
                    local_hash_obj, _ = self.library_service.compute_body_content_hash(raw_local)
                    local_hash = local_hash_obj.hash_value
                except UnicodeDecodeError:
                    warnings.append(
                        f"Could not decode local file '{candidate_path.name}' as UTF-8; "
                        "treating as concurrent conflict."
                    )

            ledger_entry = _find_matching_ledger_entry(
                ledger=ledger,
                source_id=sid,
                target_type=target_type,
                destination_id=destination_id,
                dest_slug=dest_slug,
                destination_name=resolved_name,
            )
            ledger_hash = ledger_entry.content_hash if ledger_entry is not None else ""

            item = self._classify_single_doc(
                doc=doc,
                remote_hash=remote_hash,
                logical_hash=logical_hash,
                local_path=local_path,
                local_entry=local_entry,
                local_hash=local_hash,
                ledger_hash=ledger_hash,
                date_str=date_str,
            )
            if item.status == "local_ahead" and item.conflict_item is not None:
                warnings.append(item.conflict_item.message)
            classified.append(item)

        return _PullClassificationBundle(
            target_type=target_type,
            destination_id=destination_id,
            destination_name=resolved_name,
            dest_slug=dest_slug,
            ws_path=ws_path,
            clean_subdir=clean_subdir,
            target_dir=target_dir,
            pulled_docs=pulled_docs,
            classified=classified,
            warnings=warnings,
            provider_meta=provider_meta,
        )

    @staticmethod
    def _classify_single_doc(  # noqa: PLR0913
        *,
        doc: SourceDocument,
        remote_hash: str,
        logical_hash: str,
        local_path: Path | None,
        local_entry: SourceLibraryEntry | None,
        local_hash: str,
        ledger_hash: str,
        date_str: str,
    ) -> _ClassifiedDoc:
        sid = doc.id or doc.source_id
        if local_path is None:
            return _ClassifiedDoc(
                doc=doc,
                remote_hash=remote_hash,
                logical_hash=logical_hash,
                status="new_remote",
            )

        if local_hash == remote_hash:
            return _ClassifiedDoc(
                doc=doc,
                remote_hash=remote_hash,
                logical_hash=logical_hash,
                status="identical",
                local_path=local_path,
                local_entry=local_entry,
                local_hash=local_hash,
                ledger_hash=ledger_hash,
            )

        if ledger_hash and local_hash == ledger_hash and remote_hash != ledger_hash:
            return _ClassifiedDoc(
                doc=doc,
                remote_hash=remote_hash,
                logical_hash=logical_hash,
                status="clean_fast_forward",
                local_path=local_path,
                local_entry=local_entry,
                local_hash=local_hash,
                ledger_hash=ledger_hash,
            )

        if ledger_hash and local_hash != ledger_hash and remote_hash == ledger_hash:
            msg = (
                f"Source '{sid}' has unpushed local edits (local_ahead); "
                "skipping overwrite so local changes are preserved."
            )
            return _ClassifiedDoc(
                doc=doc,
                remote_hash=remote_hash,
                logical_hash=logical_hash,
                status="local_ahead",
                local_path=local_path,
                local_entry=local_entry,
                local_hash=local_hash,
                ledger_hash=ledger_hash,
                conflict_item=PullConflictItem(
                    source_id=sid,
                    title=doc.title,
                    local_path=local_path,
                    remote_hash=remote_hash,
                    ledger_hash=ledger_hash,
                    local_hash=local_hash,
                    status="local_ahead",
                    message=msg,
                ),
            )

        keep_both_path = _propose_keep_both_path(local_path, date_str)
        reason = (
            "un-ledgered collision on disk"
            if not ledger_hash
            else "both local and remote modified since last sync"
        )
        msg = f"Concurrent conflict for '{sid}' ({reason})."
        return _ClassifiedDoc(
            doc=doc,
            remote_hash=remote_hash,
            logical_hash=logical_hash,
            status="concurrent_conflict",
            local_path=local_path,
            local_entry=local_entry,
            local_hash=local_hash,
            ledger_hash=ledger_hash,
            conflict_item=PullConflictItem(
                source_id=sid,
                title=doc.title,
                local_path=local_path,
                remote_hash=remote_hash,
                ledger_hash=ledger_hash,
                local_hash=local_hash,
                status="concurrent_conflict",
                proposed_keep_both_path=keep_both_path,
                message=msg,
            ),
        )

    def preview_pull(
        self,
        provider: TargetProvider,
        destination_id: str,
        workspace_dir: Path | str,
        *,
        destination_name: str = "",
        relative_subdir: str = "",
    ) -> PullPreviewResult:
        """Fetch remote sources and classify 3-way conflict status without modifying disk."""
        bundle = self._classify_pull(
            provider=provider,
            destination_id=destination_id,
            workspace_dir=workspace_dir,
            destination_name=destination_name,
            relative_subdir=relative_subdir,
        )
        new_docs: list[SourceDocument] = []
        identical_ids: list[str] = []
        ff_docs: list[SourceDocument] = []
        local_ahead_items: list[PullConflictItem] = []
        conflicts: list[PullConflictItem] = []

        for item in bundle.classified:
            sid = item.doc.id or item.doc.source_id
            if item.status == "new_remote":
                new_docs.append(item.doc)
            elif item.status == "identical":
                identical_ids.append(sid)
            elif item.status == "clean_fast_forward":
                ff_docs.append(item.doc)
            elif item.status == "local_ahead" and item.conflict_item is not None:
                local_ahead_items.append(item.conflict_item)
            elif item.status == "concurrent_conflict" and item.conflict_item is not None:
                conflicts.append(item.conflict_item)

        return PullPreviewResult(
            target_type=bundle.target_type,
            destination_id=bundle.destination_id,
            destination_name=bundle.destination_name,
            pulled_documents=bundle.pulled_docs,
            new_documents=new_docs,
            identical_source_ids=identical_ids,
            fast_forward_documents=ff_docs,
            local_ahead_items=local_ahead_items,
            conflicts=conflicts,
            warnings=bundle.warnings,
        )

    def _run_pull_audit_gate(
        self,
        docs_to_write: list[SourceDocument],
        bundle: _PullClassificationBundle,
        *,
        auto_fix_metadata: bool,
        audit_consent_cb: Callable[[MetadataAuditReport], bool] | None,
        warnings: list[str],
    ) -> tuple[list[SourceDocument], MetadataAuditReport | None]:
        """Run MetadataAuditService on accepted pulled documents."""
        if not docs_to_write:
            return [], None

        active_ledger = self.ledger_service.load_ledger()
        report = self.audit_service.audit(
            docs=docs_to_write,
            ledger=active_ledger,
            target_type=bundle.target_type,
            target_destination_id=bundle.destination_id,
        )
        working_docs = list(docs_to_write)
        if not report.passed and auto_fix_metadata:
            working_docs = list(
                self.audit_service.apply_audit_fixes(
                    docs=working_docs,
                    report=report,
                    ledger_service=self.ledger_service,
                    fix_approved=True,
                )
            )
            active_ledger = self.ledger_service.load_ledger()
            report = self.audit_service.audit(
                docs=working_docs,
                ledger=active_ledger,
                target_type=bundle.target_type,
                target_destination_id=bundle.destination_id,
            )

        if report.blocking_count > 0:
            msg = (
                f"Pull metadata audit failed for '{bundle.destination_id}' with "
                f"{report.blocking_count} blocking error(s)."
            )
            raise MetadataAuditError(msg)

        non_expected_warnings = [
            issue for issue in report.issues if issue.field_name != "ledger.content_hash"
        ]
        if non_expected_warnings:
            if audit_consent_cb is not None and not audit_consent_cb(report):
                msg = f"Pull metadata audit warnings rejected for '{bundle.destination_id}'."
                raise MetadataAuditError(msg)
            warnings.extend(
                f"Metadata audit warning ({issue.source_id}): {issue.field_name} "
                f"expected {issue.expected_value}, got {issue.actual_value!r}"
                for issue in non_expected_warnings
            )

        return working_docs, report

    def execute_pull(  # noqa: C901, PLR0912, PLR0913, PLR0915
        self,
        provider: TargetProvider,
        destination_id: str,
        workspace_dir: Path | str,
        *,
        destination_name: str = "",
        relative_subdir: str = "",
        conflict_policy: PullConflictPolicy = PullConflictPolicy.KEEP_BOTH,
        per_item_policies: Mapping[str, PullConflictPolicy] | None = None,
        auto_fix_metadata: bool = False,
        audit_consent_cb: Callable[[MetadataAuditReport], bool] | None = None,
    ) -> PullExecutionResult:
        """Execute bidirectional target pull with 3-way conflict resolution and ledger commit."""
        bundle = self._classify_pull(
            provider=provider,
            destination_id=destination_id,
            workspace_dir=workspace_dir,
            destination_name=destination_name,
            relative_subdir=relative_subdir,
        )

        date_str = datetime.now(UTC).strftime("%Y%m%d")
        policy_overrides = dict(per_item_policies or {})
        existing_ledger = self.ledger_service.load_ledger()
        existing_source_ids: set[str] = {
            e.source_id for e in existing_ledger.entries.values() if e.source_id
        }
        for item in bundle.classified:
            if item.local_entry is not None and item.local_entry.source_id:
                existing_source_ids.add(item.local_entry.source_id)

        pending_writes: list[tuple[SourceDocument, str, str]] = []  # (doc, subdir, classification)
        reserved_keep_paths: set[Path] = set()
        linked_ids: list[str] = []
        ff_ids: list[str] = []
        local_ahead_ids: list[str] = []
        conflict_resolutions: dict[str, str] = {}
        skipped_ids: list[str] = []
        ledger_entries: list[SyncLedgerEntry] = []
        now_iso = datetime.now(UTC).isoformat()

        for item in bundle.classified:
            doc = item.doc
            sid = doc.id or doc.source_id
            if item.status == "new_remote":
                pending_writes.append((doc, bundle.clean_subdir, "new_remote"))
            elif item.status == "identical":
                if sid not in linked_ids:
                    linked_ids.append(sid)
                ledger_entries.append(
                    self._build_pull_ledger_entry(
                        doc=doc,
                        raw_hash=item.remote_hash,
                        logical_hash=item.logical_hash,
                        bundle=bundle,
                        now_iso=now_iso,
                    )
                )
            elif item.status == "clean_fast_forward":
                if item.local_path is not None:
                    ff_doc, ff_subdir = _prepare_overwrite_doc(doc, item.local_path, bundle.ws_path)
                else:
                    ff_doc, ff_subdir = doc, bundle.clean_subdir
                pending_writes.append((ff_doc, ff_subdir, "clean_fast_forward"))
                ff_ids.append(sid)
            elif item.status == "local_ahead":
                local_ahead_ids.append(sid)
            elif item.status == "concurrent_conflict":
                chosen = policy_overrides.get(sid, conflict_policy)
                if chosen == PullConflictPolicy.SKIP:
                    skipped_ids.append(sid)
                    conflict_resolutions[sid] = PullConflictPolicy.SKIP.value
                elif chosen == PullConflictPolicy.OVERWRITE_LOCAL:
                    if item.local_path is not None:
                        ow_doc, ow_subdir = _prepare_overwrite_doc(
                            doc, item.local_path, bundle.ws_path
                        )
                    else:
                        ow_doc, ow_subdir = doc, bundle.clean_subdir
                    pending_writes.append((ow_doc, ow_subdir, "overwrite_local"))
                    conflict_resolutions[sid] = PullConflictPolicy.OVERWRITE_LOCAL.value
                else:
                    base_local = item.local_path or (
                        bundle.target_dir / _derive_expected_filename(doc)
                    )
                    keep_path = _propose_keep_both_path(base_local, date_str, reserved_keep_paths)
                    reserved_keep_paths.add(keep_path)
                    kb_doc, kb_subdir = _prepare_keep_both_doc(
                        doc=doc,
                        keep_path=keep_path,
                        ws_path=bundle.ws_path,
                        local_entry=item.local_entry,
                        date_str=date_str,
                        existing_source_ids=existing_source_ids,
                    )
                    pending_writes.append((kb_doc, kb_subdir, "keep_both"))
                    conflict_resolutions[sid] = f"{PullConflictPolicy.KEEP_BOTH.value}:{keep_path}"

        docs_to_audit = [d for d, _, _ in pending_writes]
        audited_docs, audit_report = self._run_pull_audit_gate(
            docs_to_write=docs_to_audit,
            bundle=bundle,
            auto_fix_metadata=auto_fix_metadata,
            audit_consent_cb=audit_consent_cb,
            warnings=bundle.warnings,
        )

        written_paths: list[Path] = []
        rollback_snapshots: dict[Path, bytes | None] = {}
        try:
            for idx, audited_doc in enumerate(audited_docs):
                _, target_subdir, _ = pending_writes[idx]
                target_dir = (
                    (bundle.ws_path / target_subdir).resolve() if target_subdir else bundle.ws_path
                )
                expected_path = (target_dir / _derive_expected_filename(audited_doc)).resolve()
                if expected_path not in rollback_snapshots:
                    rollback_snapshots[expected_path] = (
                        expected_path.read_bytes() if expected_path.is_file() else None
                    )
                tags = tuple(audited_doc.metadata.tags) if audited_doc.metadata else ()
                written_path = self.library_service.write_source(
                    audited_doc,
                    bundle.ws_path,
                    tags=tags,
                    relative_subdir=target_subdir,
                )
                written_paths.append(written_path)
                raw_h, logical_h = _compute_remote_hashes(audited_doc)
                w_sid = audited_doc.id or audited_doc.source_id
                if w_sid not in linked_ids:
                    linked_ids.append(w_sid)
                ledger_entries.append(
                    self._build_pull_ledger_entry(
                        doc=audited_doc,
                        raw_hash=raw_h,
                        logical_hash=logical_h,
                        bundle=bundle,
                        now_iso=now_iso,
                    )
                )

            if ledger_entries:
                self.ledger_service.commit_export_mapping(
                    notebook_slug=bundle.dest_slug,
                    target_type=bundle.target_type,
                    entries=ledger_entries,
                )
        except Exception:
            for path, original_bytes in reversed(list(rollback_snapshots.items())):
                try:
                    if original_bytes is not None:
                        path.write_bytes(original_bytes)
                    elif path.exists():
                        path.unlink(missing_ok=True)
                except OSError:
                    logger.warning("Failed to roll back pull file '%s'", path)
            raise

        return PullExecutionResult(
            target_type=bundle.target_type,
            destination_id=bundle.destination_id,
            destination_name=bundle.destination_name,
            written_paths=written_paths,
            linked_source_ids=linked_ids,
            fast_forwarded_source_ids=ff_ids,
            local_ahead_source_ids=local_ahead_ids,
            conflict_resolutions=conflict_resolutions,
            skipped_source_ids=skipped_ids,
            warnings=bundle.warnings,
            audit_report=audit_report,
        )

    @staticmethod
    def _build_pull_ledger_entry(
        *,
        doc: SourceDocument,
        raw_hash: str,
        logical_hash: str,
        bundle: _PullClassificationBundle,
        now_iso: str,
    ) -> SyncLedgerEntry:
        sid = doc.id or doc.source_id
        meta = doc.metadata
        p_meta = bundle.provider_meta.get(sid, {})
        remote_src_id = p_meta.get("remote_source_id") or sid
        remote_updated_at = p_meta.get("remote_updated_at") or (meta.creation_date if meta else "")
        return SyncLedgerEntry(
            source_id=sid,
            part_index=0,
            title=doc.title or sid,
            content_hash=raw_hash,
            logical_hash=logical_hash,
            target_type=bundle.target_type,
            notebook_slug=bundle.dest_slug,
            remote_source_id=remote_src_id,
            last_synced_at=now_iso,
            locally_deleted=False,
            origin_provider=(
                meta.origin_provider if meta and meta.origin_provider else bundle.target_type
            ),
            origin_uri=(
                meta.origin_uri if meta and meta.origin_uri else (meta.source_url if meta else "")
            ),
            target_destination_id=bundle.destination_id,
            target_destination_name=bundle.destination_name,
            sync_direction="pull",
            remote_updated_at=remote_updated_at,
        )

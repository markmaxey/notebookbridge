"""Single-Notebook Resource Compaction Engine."""

import logging
import math
import os
import re
import shutil
import tempfile
from collections.abc import Sequence
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml

from notebookbridge.adapters.atomic_json_state import atomic_replace_with_retry
from notebookbridge.domain.exceptions import (
    CompactionIntegrityError,
    NotebookCapacityExceededError,
    ValidationError,
)
from notebookbridge.domain.models import (
    ConsolidatedSource,
    ContentHash,
    ContextMetadata,
    MutationMetrics,
    SourceCapacityMetric,
    SourceDocument,
    parse_document_version,
    resolve_notebook_dir,
    sanitize_notebook_slug,
)
from notebookbridge.domain.state import StateRepository, normalize_source_id_key
from notebookbridge.domain.target import TargetProvider
from notebookbridge.domain.watchlist import SourceChangeStatus
from notebookbridge.extractors.boilerplate_filter import BoilerplateFilter
from notebookbridge.services.consolidation import ConsolidationService
from notebookbridge.services.deduplication_service import DeduplicationService
from notebookbridge.services.pruning_service import DEFAULT_BOILERPLATE_PATTERNS
from notebookbridge.services.redundancy_pruning import RedundancyPruningService

logger = logging.getLogger(__name__)

MAX_NOTEBOOK_SLOT_CAPACITY = 45
MAX_BUNDLE_WORD_LIMIT = 450_000
_MAX_FILENAME_BYTES = 240


def _truncate_utf8_bytes(text: str, max_bytes: int) -> str:
    """Truncate text to at most max_bytes in UTF-8 without splitting multibyte chars."""
    encoded = text.encode("utf-8")
    if len(encoded) <= max_bytes:
        return text
    return encoded[:max_bytes].decode("utf-8", errors="ignore").rstrip("._")


def _allocate_safe_markdown_stem(
    safe_base: str,
    fallback: str,
    used_names: set[str],
    initial_idx: int,
) -> str:
    """Truncate and deduplicate a sanitized Markdown filename stem."""
    base = _truncate_utf8_bytes(safe_base, _MAX_FILENAME_BYTES - 3) or fallback
    candidate = base
    suffix_num = initial_idx
    while candidate in used_names:
        suffix = f"_{suffix_num}"
        max_base_bytes = max(1, _MAX_FILENAME_BYTES - len(suffix.encode("utf-8")) - 3)
        candidate = f"{_truncate_utf8_bytes(base, max_base_bytes) or fallback}{suffix}"
        suffix_num += 1
    used_names.add(candidate)
    return candidate


def _write_text_atomic(target: Path, content: str) -> None:
    """Atomically write UTF-8 text to target via a sibling temp file and replace."""
    tmp_path: Path | None = None
    replaced = False
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=target.parent,
            delete=False,
            suffix=".tmp",
        ) as tmp_file:
            tmp_path = Path(tmp_file.name)
            tmp_file.write(content)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        atomic_replace_with_retry(tmp_path, target)
        replaced = True
    finally:
        if not replaced and tmp_path is not None:
            with suppress(OSError):
                tmp_path.unlink()


class CompactionTargetMode(StrEnum):
    """Target execution mode for single-notebook compaction."""

    REPLACE_IN_PLACE = "replace_in_place"
    CREATE_NEW_NOTEBOOK = "create_new_notebook"


@dataclass(frozen=True)
class CompactionDiffSummary:
    """Summary of word count and line/paragraph pruning diffs per source."""

    source_id: str
    original_word_count: int
    transformed_word_count: int
    removed_boilerplate_lines: int
    removed_duplicate_paragraphs: int


@dataclass(frozen=True)
class LosslessVerificationReport:
    """Audit report from round-trip uncompaction verification prior to upload."""

    passed: bool
    input_count: int
    uncompacted_count: int
    mismatched_source_ids: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    diff_summaries: list[CompactionDiffSummary] = field(default_factory=list)


@dataclass
class CompactionResult:
    """Dataclass storing statistics and output of a notebook compaction run."""

    notebook_name: str
    original_word_count: int
    compacted_word_count: int
    word_count_savings: int
    original_source_count: int
    compacted_bundle_count: int
    bundle_count_reduction: int
    changes_needed: bool
    is_optimal: bool
    backup_path: Path | None = None
    consolidated_sources: list[ConsolidatedSource] = field(default_factory=list)
    remote_synced: bool = False
    state_updated: bool = False
    deleted_remote_ids: list[str] = field(default_factory=list)
    uploaded_remote_ids: dict[str, str] = field(default_factory=dict)
    skipped_unextractable: list[str] = field(default_factory=list)
    before_source_metrics: list[SourceCapacityMetric] = field(default_factory=list)
    after_bundle_metrics: list[SourceCapacityMetric] = field(default_factory=list)
    mutation_metrics: MutationMetrics = field(default_factory=MutationMetrics)
    unextractable_warnings: list[str] = field(default_factory=list)
    target_notebook_name: str = ""
    diff_summaries: list[CompactionDiffSummary] = field(default_factory=list)

    def format_metrics_summary(self) -> str:
        """Format human-readable summary of compaction and mutation metrics."""
        savings_pct = (
            round((self.word_count_savings / self.original_word_count) * 100.0, 1)
            if self.original_word_count > 0
            else 0.0
        )
        lines = [
            f"Notebook: {self.notebook_name} (dry_run={not self.remote_synced}):",
            (
                f"Original Words: {self.original_word_count} | "
                f"Compacted Words: {self.compacted_word_count} | "
                f"Saved: {self.word_count_savings} ({savings_pct}%) | "
                f"savings={self.word_count_savings}w"
            ),
            (
                f"Original Sources: {self.original_source_count} | "
                f"Compacted Bundles: {self.compacted_bundle_count} | "
                f"Reduction: {self.bundle_count_reduction} | "
                f"bundle_reduction={self.bundle_count_reduction} | "
                f"remote_synced={self.remote_synced}"
            ),
            (
                f"Mutations: added={self.mutation_metrics.added_count}, "
                f"updated={self.mutation_metrics.updated_count}, "
                f"deleted={self.mutation_metrics.deleted_count}, "
                f"unchanged_skipped={self.mutation_metrics.unchanged_skipped_count}, "
                f"superseded_skipped={self.mutation_metrics.superseded_skipped_count}, "
                f"unextractable_preserved={self.mutation_metrics.unextractable_preserved_count}"
            ),
        ]
        if self.before_source_metrics:
            lines.append("Before Sources:")
            lines.extend(
                (
                    f"  - {m.source_id} ({m.title}): {m.word_count} words, {m.byte_size} bytes, "
                    f"capacity used: {m.capacity_used_pct}% "
                    f"(remaining: {m.remaining_capacity_words})"
                )
                for m in self.before_source_metrics
            )
        if self.after_bundle_metrics:
            lines.append("After Bundles:")
            lines.extend(
                (
                    f"  - {m.source_id} ({m.title}): {m.word_count} words, {m.byte_size} bytes, "
                    f"capacity used: {m.capacity_used_pct}% "
                    f"(remaining: {m.remaining_capacity_words})"
                )
                for m in self.after_bundle_metrics
            )
        if self.unextractable_warnings:
            lines.append("Unextractable Warnings:")
            lines.extend(f"  - {w}" for w in self.unextractable_warnings)
        return "\n".join(lines)


class SingleNotebookCompactionEngine:
    """Engine for compacting single-notebook resources.

    Strips web layout boilerplate noise and paragraph redundancy across sources,
    re-bundles remaining content into capacity-optimized consolidated sources,
    creates local timestamped backups prior to remote modification, and syncs
    results to a target provider.
    """

    def __init__(
        self,
        consolidation_service: ConsolidationService | None = None,
        redundancy_service: RedundancyPruningService | None = None,
        boilerplate_filter: BoilerplateFilter | None = None,
        state_repository: StateRepository | None = None,
        call_log: list[str] | None = None,
    ) -> None:
        self.consolidation_service = consolidation_service or ConsolidationService()
        self.redundancy_service = redundancy_service or RedundancyPruningService()
        self.boilerplate_filter = boilerplate_filter or BoilerplateFilter()
        self.state_repository: StateRepository | None = state_repository
        self.call_log: list[str] | None = call_log
        self._notebooks: dict[str, list[SourceDocument]] = {}

    @staticmethod
    def compute_slot_aware_max_words(
        existing_bundle_count: int,
        total_words: int,
        configured_max_words: int = MAX_BUNDLE_WORD_LIMIT,
    ) -> int:
        """Compute effective max words per bundle respecting slot limits and word capacity."""
        if existing_bundle_count < 0:
            msg = f"existing_bundle_count must be non-negative, got {existing_bundle_count}"
            raise ValidationError(msg)
        if total_words < 0:
            msg = f"total_words must be non-negative, got {total_words}"
            raise ValidationError(msg)
        if configured_max_words <= 0:
            msg = f"configured_max_words must be greater than 0, got {configured_max_words}"
            raise ValidationError(msg)
        if existing_bundle_count >= MAX_NOTEBOOK_SLOT_CAPACITY:
            msg = (
                f"Notebook bundle capacity reached: {existing_bundle_count} "
                f"bundles exist (limit {MAX_NOTEBOOK_SLOT_CAPACITY})."
            )
            raise NotebookCapacityExceededError(msg)
        available_slots = max(1, MAX_NOTEBOOK_SLOT_CAPACITY - existing_bundle_count)
        required_words_per_slot = math.ceil(total_words / available_slots)
        if required_words_per_slot > MAX_BUNDLE_WORD_LIMIT:
            msg = (
                f"Required words per bundle ({required_words_per_slot}) exceeds "
                f"{MAX_BUNDLE_WORD_LIMIT:,} across {available_slots} available slots."
            )
            raise NotebookCapacityExceededError(msg)
        return min(MAX_BUNDLE_WORD_LIMIT, max(configured_max_words, required_words_per_slot))

    @staticmethod
    def split_oversized_document(
        doc: SourceDocument,
        max_words: int = MAX_BUNDLE_WORD_LIMIT,
    ) -> list[SourceDocument]:
        """Split document exceeding max_words into sequential parts with part_index = 1..K."""
        if max_words <= 0:
            msg = f"max_words must be greater than 0, got {max_words}"
            raise ValidationError(msg)
        words = doc.content.split()
        if len(words) <= max_words:
            return [doc]

        parts: list[SourceDocument] = []
        k = math.ceil(len(words) / max_words)
        for part_idx in range(1, k + 1):
            start_idx = (part_idx - 1) * max_words
            end_idx = part_idx * max_words
            chunk = " ".join(words[start_idx:end_idx])
            part_id = f"{doc.id}__part_{part_idx}"
            part_title = (
                f"{doc.title} (Part {part_idx}/{k})" if doc.title else f"Part {part_idx}/{k}"
            )
            part_doc = SourceDocument(
                id=part_id,
                title=part_title,
                content=chunk,
                metadata=doc.metadata,
                url=doc.url,
            )
            object.__setattr__(part_doc, "part_index", part_idx)
            parts.append(part_doc)
        return parts

    def register_notebook(self, notebook_name: str, sources: Sequence[SourceDocument]) -> None:
        """Register or update source documents for a notebook in local memory."""
        self._notebooks[notebook_name] = list(sources)

    def get_notebook_sources(self, notebook_name: str) -> list[SourceDocument]:
        """Retrieve registered source documents for a notebook."""
        return self._notebooks.get(notebook_name, [])

    def strip_boilerplate(self, content: str) -> str:
        """Strip HTML structure, web layout clutter, and boilerplate noise from content."""
        if not content or not content.strip():
            return ""

        cleaned = content
        if "<" in cleaned and ">" in cleaned:
            cleaned = self.boilerplate_filter.clean_html(cleaned)

        lines = cleaned.splitlines()
        retained: list[str] = []
        for line in lines:
            stripped = line.strip()
            if not stripped:
                retained.append("")
                continue
            if any(pat.search(stripped) for pat in DEFAULT_BOILERPLATE_PATTERNS):
                continue
            if re.match(
                r"^(nav|footer|header|sidebar|navigation|cookie policy|"
                r"privacy policy|terms of service):?$",
                stripped,
                re.IGNORECASE,
            ):
                continue
            retained.append(line)

        result = "\n".join(retained)
        return re.sub(r"\n{3,}", "\n\n", result).strip()

    def create_local_backup(
        self,
        notebook_name: str,
        sources: Sequence[SourceDocument],
        archive_dir: Path | str,
    ) -> Path:
        """Create a local timestamped backup directory containing original Markdown sources."""
        archive_path = Path(archive_dir)
        timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S_%f")
        slug_name = sanitize_notebook_slug(notebook_name)
        backup_dir = archive_path / f"{slug_name}_{timestamp}"
        backup_dir.mkdir(parents=True, exist_ok=True)

        used_names: set[str] = set()
        try:
            for idx, doc in enumerate(sources, 1):
                raw_id = doc.id or f"source_{idx}"
                base_id = raw_id.removesuffix(".md")
                safe_id = re.sub(r"[^\w.-]", "_", base_id).strip("._") or f"source_{idx}"
                safe_id = safe_id.replace("..", "_")
                candidate = _allocate_safe_markdown_stem(safe_id, f"source_{idx}", used_names, idx)
                file_path = backup_dir / f"{candidate}.md"
                header = (
                    f"# {doc.title}\n\n" if doc.title and not doc.content.startswith("#") else ""
                )
                _write_text_atomic(file_path, f"{header}{doc.content}")
        except OSError:
            shutil.rmtree(backup_dir, ignore_errors=True)
            raise

        if self.call_log is not None:
            self.call_log.append("local_backup_created")

        return backup_dir

    def verify_lossless_roundtrip(
        self,
        input_docs: Sequence[SourceDocument],
        bundles: Sequence[ConsolidatedSource],
        *,
        raise_on_error: bool = False,
    ) -> LosslessVerificationReport:
        """Verify that bundles uncompact to restore input_docs verbatim without data loss.

        Raises CompactionIntegrityError if raise_on_error is True and any verification check fails.
        """
        try:
            uncompacted_docs = self.consolidation_service.uncompact(bundles)
        except CompactionIntegrityError as exc:
            if raise_on_error:
                raise
            return LosslessVerificationReport(
                passed=False,
                input_count=len(input_docs),
                uncompacted_count=0,
                mismatched_source_ids=[d.id for d in input_docs],
                errors=[str(exc)],
            )

        uncompacted_by_id = {doc.id: doc for doc in uncompacted_docs}
        input_by_id = {doc.id: doc for doc in input_docs}

        mismatched_ids: list[str] = []
        errors: list[str] = []

        for doc in input_docs:
            if doc.id not in uncompacted_by_id:
                mismatched_ids.append(doc.id)
                errors.append(f"SourceDocument '{doc.id}' missing from uncompacted bundles")
                continue

            uncompacted = uncompacted_by_id[doc.id]
            if uncompacted.content != doc.content:
                mismatched_ids.append(doc.id)
                errors.append(f"Content mismatch for SourceDocument '{doc.id}'")

            if uncompacted.title != doc.title:
                mismatched_ids.append(doc.id)
                errors.append(
                    f"Title mismatch for SourceDocument '{doc.id}': "
                    f"expected '{doc.title}', got '{uncompacted.title}'"
                )

        for uncompacted in uncompacted_docs:
            if uncompacted.id not in input_by_id:
                mismatched_ids.append(uncompacted.id)
                errors.append(f"Unexpected document '{uncompacted.id}' in uncompacted bundles")

        dedup_mismatches = list(dict.fromkeys(mismatched_ids))
        passed = len(errors) == 0

        report = LosslessVerificationReport(
            passed=passed,
            input_count=len(input_docs),
            uncompacted_count=len(uncompacted_docs),
            mismatched_source_ids=dedup_mismatches,
            errors=errors,
        )

        if not passed and raise_on_error:
            msg = f"Lossless round-trip verification failed: {'; '.join(errors)}"
            raise CompactionIntegrityError(msg)

        return report

    def compact_notebook(  # noqa: C901, PLR0912, PLR0913, PLR0915
        self,
        notebook_name: str,
        target_provider: TargetProvider | None = None,
        dry_run: bool = False,  # noqa: FBT001, FBT002
        archive_dir: Path | str | None = None,
        sources: Sequence[SourceDocument] | None = None,
        max_words: int | None = None,
        target_mode: CompactionTargetMode = CompactionTargetMode.CREATE_NEW_NOTEBOOK,
        confirm_replace: bool = False,  # noqa: FBT001, FBT002
        new_notebook_name: str | None = None,
        skipped_unextractable: Sequence[str] | None = None,
        lossless: bool = False,  # noqa: FBT001, FBT002
        *,
        enable_transforms: bool | None = None,
    ) -> CompactionResult:
        """Execute single-notebook compaction engine.

        Strips boilerplate and paragraph redundancy, re-bundles into consolidated sources,
        creates local timestamped backups prior to remote modification, and syncs to target.
        """
        if target_mode == CompactionTargetMode.REPLACE_IN_PLACE and not confirm_replace:
            msg = "Confirmation required to replace existing notebook in-place."
            raise ValidationError(msg)

        cleaned_new_name = (new_notebook_name or "").strip()
        dest_notebook_name = (
            cleaned_new_name
            if (target_mode == CompactionTargetMode.CREATE_NEW_NOTEBOOK and cleaned_new_name)
            else notebook_name
        )

        unextractable_list = list(skipped_unextractable or [])
        unextractable_warnings: list[str] = (
            [
                (
                    f"Unextractable source '{item}' remains only in original notebook "
                    f"'{notebook_name}' and was not copied to '{dest_notebook_name}'."
                )
                for item in unextractable_list
            ]
            if target_mode == CompactionTargetMode.CREATE_NEW_NOTEBOOK and unextractable_list
            else []
        )

        input_sources = (
            list(sources) if sources is not None else self._notebooks.get(notebook_name, [])
        )
        if not input_sources:
            return CompactionResult(
                notebook_name=notebook_name,
                original_word_count=0,
                compacted_word_count=0,
                word_count_savings=0,
                original_source_count=0,
                compacted_bundle_count=0,
                bundle_count_reduction=0,
                changes_needed=False,
                is_optimal=True,
                skipped_unextractable=unextractable_list,
                unextractable_warnings=unextractable_warnings,
                target_notebook_name=dest_notebook_name,
            )

        original_word_count = sum(len(doc.content.split()) for doc in input_sources)
        original_source_count = len(input_sources)

        apply_transforms = enable_transforms if enable_transforms is not None else (not lossless)

        if apply_transforms:
            # Step 1: Strip layout noise and web boilerplate per source
            cleaned_docs: list[SourceDocument] = []
            for doc in input_sources:
                cleaned_content = self.strip_boilerplate(doc.content)
                cleaned_doc = SourceDocument(
                    id=doc.id,
                    title=doc.title,
                    content=cleaned_content,
                    metadata=doc.metadata,
                    url=doc.url,
                )
                cleaned_docs.append(cleaned_doc)

            # Step 2: Deduplicate redundant paragraphs across documents
            deduped_docs = self.redundancy_service.deduplicate_paragraphs_across_documents(
                cleaned_docs
            )
        else:
            cleaned_docs = list(input_sources)
            deduped_docs = list(input_sources)

        # Step 3: Re-bundle into capacity-optimized consolidated sources
        consolidated_bundles = self.consolidation_service.consolidate(
            deduped_docs,
            notebook_name=dest_notebook_name,
            max_words=max_words,
            lossless=lossless,
        )

        diff_summaries: list[CompactionDiffSummary] = []
        for orig, dedup in zip(input_sources, deduped_docs, strict=False):
            orig_wc = len(orig.content.split())
            trans_wc = len(dedup.content.split())
            orig_lines = len(orig.content.splitlines())
            cleaned_lines = len(self.strip_boilerplate(orig.content).splitlines())
            removed_bp_lines = max(0, orig_lines - cleaned_lines)
            norm_orig = orig.content.replace("\r\n", "\n").replace("\r", "\n")
            norm_dedup = dedup.content.replace("\r\n", "\n").replace("\r", "\n")
            cleaned_paras = len([p for p in norm_orig.split("\n\n") if p.strip()])
            dedup_paras = len([p for p in norm_dedup.split("\n\n") if p.strip()])
            removed_dup_paras = max(0, cleaned_paras - dedup_paras)
            diff_summaries.append(
                CompactionDiffSummary(
                    source_id=orig.id,
                    original_word_count=orig_wc,
                    transformed_word_count=trans_wc,
                    removed_boilerplate_lines=removed_bp_lines,
                    removed_duplicate_paragraphs=removed_dup_paras,
                )
            )

        effective_max_words = max_words or self.consolidation_service.default_max_words
        before_source_metrics = [
            SourceCapacityMetric.from_document(doc, effective_max_words) for doc in input_sources
        ]
        after_bundle_metrics = [
            SourceCapacityMetric.from_document(bundle, effective_max_words)
            for bundle in consolidated_bundles
        ]

        compacted_word_count = sum(len(bundle.content.split()) for bundle in consolidated_bundles)
        compacted_bundle_count = len(consolidated_bundles)

        word_count_savings = max(0, original_word_count - compacted_word_count)
        bundle_count_reduction = max(0, original_source_count - compacted_bundle_count)

        has_content_changes = any(
            doc.content.strip() != deduped.content.strip()
            for doc, deduped in zip(input_sources, deduped_docs, strict=False)
        )

        changes_needed = has_content_changes or word_count_savings > 0 or bundle_count_reduction > 0

        if not changes_needed:
            return CompactionResult(
                notebook_name=notebook_name,
                original_word_count=original_word_count,
                compacted_word_count=compacted_word_count,
                word_count_savings=0,
                original_source_count=original_source_count,
                compacted_bundle_count=compacted_bundle_count,
                bundle_count_reduction=0,
                changes_needed=False,
                is_optimal=True,
                consolidated_sources=consolidated_bundles,
                remote_synced=False,
                state_updated=False,
                before_source_metrics=before_source_metrics,
                after_bundle_metrics=after_bundle_metrics,
                skipped_unextractable=unextractable_list,
                unextractable_warnings=unextractable_warnings,
                target_notebook_name=dest_notebook_name,
                diff_summaries=diff_summaries,
            )

        if dry_run:
            return CompactionResult(
                notebook_name=notebook_name,
                original_word_count=original_word_count,
                compacted_word_count=compacted_word_count,
                word_count_savings=word_count_savings,
                original_source_count=original_source_count,
                compacted_bundle_count=compacted_bundle_count,
                bundle_count_reduction=bundle_count_reduction,
                changes_needed=True,
                is_optimal=False,
                consolidated_sources=consolidated_bundles,
                remote_synced=False,
                state_updated=False,
                before_source_metrics=before_source_metrics,
                after_bundle_metrics=after_bundle_metrics,
                skipped_unextractable=unextractable_list,
                unextractable_warnings=unextractable_warnings,
                target_notebook_name=dest_notebook_name,
                diff_summaries=diff_summaries,
            )

        # Non-dry-run mode:
        # Create local timestamped backup BEFORE any remote deletion or update
        target_archive_dir = archive_dir or Path("archives")
        backup_path = self.create_local_backup(notebook_name, input_sources, target_archive_dir)

        remote_synced = False
        uploaded_remote_ids: dict[str, str] = {}
        if target_provider:
            if lossless:
                self.verify_lossless_roundtrip(
                    deduped_docs, consolidated_bundles, raise_on_error=True
                )
            notebook_id = target_provider.ensure_notebook_exists(dest_notebook_name)
            for bundle in consolidated_bundles:
                bundle_doc = SourceDocument(
                    id=bundle.id,
                    title=bundle.title,
                    content=bundle.content,
                )
                remote_id = target_provider.upload_document(notebook_id, bundle_doc)
                uploaded_remote_ids[bundle.id] = remote_id
            remote_synced = True

        state_updated = False
        if self.state_repository:
            state = self.state_repository.load()
            for bundle in consolidated_bundles:
                hash_val = (
                    bundle.composite_hash.hash_value if bundle.composite_hash else bundle.content
                )
                remote_id = uploaded_remote_ids.get(bundle.id, dest_notebook_name)
                state.register_source(
                    source_id=bundle.id,
                    content_hash=hash_val,
                    notebooklm_id=remote_id,
                )
            self.state_repository.save(state)
            state_updated = True

        return CompactionResult(
            notebook_name=notebook_name,
            original_word_count=original_word_count,
            compacted_word_count=compacted_word_count,
            word_count_savings=word_count_savings,
            original_source_count=original_source_count,
            compacted_bundle_count=compacted_bundle_count,
            bundle_count_reduction=bundle_count_reduction,
            changes_needed=True,
            is_optimal=False,
            backup_path=backup_path,
            consolidated_sources=consolidated_bundles,
            remote_synced=remote_synced,
            state_updated=state_updated,
            uploaded_remote_ids=uploaded_remote_ids,
            before_source_metrics=before_source_metrics,
            after_bundle_metrics=after_bundle_metrics,
            skipped_unextractable=unextractable_list,
            unextractable_warnings=unextractable_warnings,
            target_notebook_name=dest_notebook_name,
            diff_summaries=diff_summaries,
        )

    def _reconcile_mutations(  # noqa: C901, PLR0912, PLR0915
        self,
        base_sources: Sequence[SourceDocument],
        added_or_updated: Sequence[SourceDocument],
        removed_source_ids: Sequence[str],
        obsolete_remote_ids: Sequence[str],
        notebook_name: str = "",
    ) -> tuple[dict[str, SourceDocument], list[str], set[str], MutationMetrics]:
        working_sources: dict[str, SourceDocument] = {
            (doc.id or doc.source_id): doc for doc in base_sources
        }
        obsolete_ids: list[str] = list(obsolete_remote_ids)
        superseded_keys: set[str] = set()
        state = self.state_repository.load() if self.state_repository else None
        dedup = DeduplicationService()

        added_count = 0
        updated_count = 0
        deleted_count = 0
        unchanged_skipped_count = 0
        superseded_skipped_count = 0
        unextractable_preserved_count = 0

        # Handle removals
        for rem_id in removed_source_ids:
            norm_key = normalize_source_id_key(rem_id)
            target_key: str | None = None
            for k in list(working_sources.keys()):
                if normalize_source_id_key(k) == norm_key:
                    target_key = k
                    break
            existed_in_working = target_key is not None
            if target_key is not None:
                del working_sources[target_key]
            entry = state.get_entry(rem_id) if state is not None else None
            if entry and entry.notebooklm_id and entry.notebooklm_id not in obsolete_ids:
                obsolete_ids.append(entry.notebooklm_id)
            if existed_in_working or entry is not None:
                deleted_count += 1

        # Handle additions / updates
        for doc in added_or_updated:
            doc_id = doc.id or doc.source_id
            norm_id = normalize_source_id_key(doc_id)
            doc_url = (doc.url or (doc.metadata.source_url if doc.metadata else "")).strip()

            direct_match_key: str | None = None
            for k in list(working_sources.keys()):
                if normalize_source_id_key(k) == norm_id:
                    direct_match_key = k
                    break

            matched_superseded_key: str | None = None
            if state is not None:
                result = dedup.classify_change_detailed(doc, state)
                if result.status == SourceChangeStatus.UNCHANGED:
                    unchanged_skipped_count += 1
                    continue
                if result.status == SourceChangeStatus.SUPERSEDED_OLDER:
                    superseded_skipped_count += 1
                    continue
                if (
                    result.status
                    in (SourceChangeStatus.VERSION_UPGRADE, SourceChangeStatus.MODIFIED)
                    and result.superseded_entry
                ):
                    matched_superseded_key = result.superseded_entry.source_id
                    if (
                        result.superseded_entry.notebooklm_id
                        and result.superseded_entry.notebooklm_id not in obsolete_ids
                    ):
                        obsolete_ids.append(result.superseded_entry.notebooklm_id)
            elif direct_match_key is not None and ContentHash.from_logical_payload(
                doc.content
            ) == ContentHash.from_logical_payload(working_sources[direct_match_key].content):
                unchanged_skipped_count += 1
                continue

            if direct_match_key is not None:
                working_sources[direct_match_key] = doc
                updated_count += 1
                if state is not None:
                    entry = state.get_entry(direct_match_key)
                    if entry and entry.notebooklm_id and entry.notebooklm_id not in obsolete_ids:
                        obsolete_ids.append(entry.notebooklm_id)
                continue

            if not matched_superseded_key:
                new_ver = parse_document_version(doc.title or doc_id) or parse_document_version(
                    doc_id
                )
                if new_ver:
                    for ex_id, ex_doc in list(working_sources.items()):
                        ex_ver = parse_document_version(
                            ex_doc.title or ex_id
                        ) or parse_document_version(ex_id)
                        if (
                            ex_ver
                            and ex_ver.doc_family == new_ver.doc_family
                            and ex_ver.version_key < new_ver.version_key
                        ):
                            matched_superseded_key = ex_id
                            break

            if not matched_superseded_key and doc_url:
                for ex_id, ex_doc in list(working_sources.items()):
                    ex_url = (
                        ex_doc.url or (ex_doc.metadata.source_url if ex_doc.metadata else "")
                    ).strip()
                    if ex_url and ex_url == doc_url:
                        matched_superseded_key = ex_id
                        break

            if matched_superseded_key is not None:
                superseded_keys.add(matched_superseded_key)
                if state is not None:
                    entry = state.get_entry(matched_superseded_key)
                    if entry and entry.notebooklm_id and entry.notebooklm_id not in obsolete_ids:
                        obsolete_ids.append(entry.notebooklm_id)
                for k in list(working_sources.keys()):
                    if normalize_source_id_key(k) == normalize_source_id_key(
                        matched_superseded_key
                    ):
                        del working_sources[k]
                working_sources[doc_id] = doc
                updated_count += 1
            else:
                working_sources[doc_id] = doc
                added_count += 1

        if state is not None and (added_count > 0 or updated_count > 0 or deleted_count > 0):
            for base_doc in base_sources:
                base_id = base_doc.id or base_doc.source_id
                base_entry = state.get_entry(base_id)
                if (
                    base_entry
                    and base_entry.notebooklm_id
                    and base_entry.notebooklm_id != notebook_name
                    and base_entry.notebooklm_id not in obsolete_ids
                ):
                    obsolete_ids.append(base_entry.notebooklm_id)

        metrics = MutationMetrics(
            added_count=added_count,
            updated_count=updated_count,
            deleted_count=deleted_count,
            unchanged_skipped_count=unchanged_skipped_count,
            superseded_skipped_count=superseded_skipped_count,
            unextractable_preserved_count=unextractable_preserved_count,
        )
        return working_sources, obsolete_ids, superseded_keys, metrics

    def _persist_mutation_state(  # noqa: PLR0913
        self,
        removed_source_ids: Sequence[str],
        superseded_keys: set[str],
        active_docs: Sequence[SourceDocument],
        consolidated_bundles: Sequence[ConsolidatedSource],
        uploaded_remote_ids: dict[str, str],
        notebook_name: str,
    ) -> bool:
        if not self.state_repository:
            return False
        state = self.state_repository.load()
        for s_id in removed_source_ids:
            state.entries.pop(normalize_source_id_key(s_id), None)
        for s_key in superseded_keys:
            state.entries.pop(normalize_source_id_key(s_key), None)

        doc_to_remote_id: dict[str, str] = {}
        for bundle in consolidated_bundles:
            bundle_remote_id = uploaded_remote_ids.get(bundle.id, notebook_name)
            for s_id in bundle.source_ids:
                doc_to_remote_id[normalize_source_id_key(s_id)] = bundle_remote_id

        first_remote_id = next(iter(uploaded_remote_ids.values()), notebook_name)
        for doc in active_docs:
            doc_id = doc.id or doc.source_id
            norm_doc_key = normalize_source_id_key(doc_id)
            doc_remote_id = doc_to_remote_id.get(norm_doc_key, first_remote_id)
            doc_url = (doc.url or (doc.metadata.source_url if doc.metadata else "")).strip()
            doc_hash = doc.content_hash or ContentHash.from_payload(doc.content)
            doc_logical_h = ContentHash.from_logical_payload(doc.content)
            state.register_source(
                source_id=doc_id,
                content_hash=doc_hash,
                notebooklm_id=doc_remote_id,
                url=doc_url,
                logical_hash=doc_logical_h,
            )

        for bundle in consolidated_bundles:
            hash_val = bundle.composite_hash.hash_value if bundle.composite_hash else bundle.content
            logical_h = ContentHash.from_logical_payload(bundle.content)
            remote_id = uploaded_remote_ids.get(bundle.id, notebook_name)
            state.register_source(
                source_id=bundle.id,
                content_hash=hash_val,
                notebooklm_id=remote_id,
                logical_hash=logical_h,
            )
        self.state_repository.save(state)
        return True

    @staticmethod
    def _prune_remote_sources(
        target_provider: TargetProvider,
        notebook_id: str,
        obsolete_ids: Sequence[str],
        uploaded_remote_ids: dict[str, str],
    ) -> list[str]:
        delete_fn = getattr(target_provider, "delete_source", None)
        if not callable(delete_fn):
            return []
        deleted: list[str] = []
        seen: set[str] = set(uploaded_remote_ids.values())
        for r_id in obsolete_ids:
            if r_id and r_id not in seen:
                try:
                    delete_fn(notebook_id, r_id)
                except TypeError:
                    delete_fn(r_id)
                deleted.append(r_id)
                seen.add(r_id)
        return deleted

    def apply_source_mutations(  # noqa: PLR0913
        self,
        notebook_name: str,
        added_or_updated: Sequence[SourceDocument] = (),
        removed_source_ids: Sequence[str] = (),
        existing_sources: Sequence[SourceDocument] | None = None,
        target_provider: TargetProvider | None = None,
        archive_dir: Path | str | None = None,
        max_words: int | None = None,
        dry_run: bool = False,  # noqa: FBT001, FBT002
        obsolete_remote_ids: Sequence[str] = (),
        force_compaction: bool = False,  # noqa: FBT001, FBT002
        target_notebook_id: str | None = None,
    ) -> CompactionResult:
        """Apply source mutations and re-compact bundles under capacity limits.

        Two-phase upload safety:
        - Phase 0: Local timestamped backup of current sources.
        - Phase 1: Upload re-packed bundles to target provider. If any upload fails,
          the operation aborts immediately, leaving existing remote sources intact.
        - Phase 2: Once all uploads succeed, prune obsolete remote sources and update state.
        """
        base_sources = (
            list(existing_sources)
            if existing_sources is not None
            else list(self._notebooks.get(notebook_name, []))
        )
        (
            working_sources,
            obsolete_ids,
            superseded_keys,
            mutation_metrics,
        ) = self._reconcile_mutations(
            base_sources=base_sources,
            added_or_updated=added_or_updated,
            removed_source_ids=removed_source_ids,
            obsolete_remote_ids=obsolete_remote_ids,
            notebook_name=notebook_name,
        )

        effective_max_words = max_words or self.consolidation_service.default_max_words

        # Compute pre-compaction source metrics
        before_docs: list[SourceDocument] = list(base_sources)
        seen_before_ids = {normalize_source_id_key(d.id or d.source_id) for d in before_docs}
        for d in added_or_updated:
            if normalize_source_id_key(d.id or d.source_id) not in seen_before_ids:
                before_docs.append(d)
                seen_before_ids.add(normalize_source_id_key(d.id or d.source_id))

        before_source_metrics = [
            SourceCapacityMetric.from_document(d, effective_max_words) for d in before_docs
        ]
        original_word_count = sum(m.word_count for m in before_source_metrics)
        original_source_count = len(before_source_metrics)

        if (
            not force_compaction
            and mutation_metrics.added_count == 0
            and mutation_metrics.updated_count == 0
            and mutation_metrics.deleted_count == 0
        ):
            return CompactionResult(
                notebook_name=notebook_name,
                original_word_count=original_word_count,
                compacted_word_count=original_word_count,
                word_count_savings=0,
                original_source_count=original_source_count,
                compacted_bundle_count=len(base_sources),
                bundle_count_reduction=0,
                changes_needed=False,
                is_optimal=True,
                remote_synced=False,
                state_updated=False,
                before_source_metrics=before_source_metrics,
                mutation_metrics=mutation_metrics,
            )

        # Clean boilerplate and deduplicate active working set
        active_docs = list(working_sources.values())
        cleaned_docs = [
            SourceDocument(
                id=doc.id,
                title=doc.title,
                content=self.strip_boilerplate(doc.content),
                metadata=doc.metadata,
                url=doc.url,
            )
            for doc in active_docs
        ]

        deduped_docs = self.redundancy_service.deduplicate_paragraphs_across_documents(cleaned_docs)
        consolidated_bundles = self.consolidation_service.consolidate(
            deduped_docs,
            notebook_name=notebook_name,
            max_words=max_words,
        )

        after_bundle_metrics = [
            SourceCapacityMetric.from_document(b, effective_max_words) for b in consolidated_bundles
        ]
        compacted_word_count = sum(m.word_count for m in after_bundle_metrics)
        compacted_bundle_count = len(consolidated_bundles)
        word_count_savings = max(0, original_word_count - compacted_word_count)
        bundle_count_reduction = max(0, original_source_count - compacted_bundle_count)

        has_content_changes = any(
            doc.content.strip() != deduped.content.strip()
            for doc, deduped in zip(active_docs, deduped_docs, strict=False)
        )
        changes_needed = (
            has_content_changes
            or word_count_savings > 0
            or bundle_count_reduction > 0
            or mutation_metrics.added_count > 0
            or mutation_metrics.updated_count > 0
            or mutation_metrics.deleted_count > 0
        )

        if not changes_needed:
            return CompactionResult(
                notebook_name=notebook_name,
                original_word_count=original_word_count,
                compacted_word_count=compacted_word_count,
                word_count_savings=0,
                original_source_count=original_source_count,
                compacted_bundle_count=compacted_bundle_count,
                bundle_count_reduction=0,
                changes_needed=False,
                is_optimal=True,
                consolidated_sources=consolidated_bundles,
                remote_synced=False,
                state_updated=False,
                before_source_metrics=before_source_metrics,
                after_bundle_metrics=after_bundle_metrics,
                mutation_metrics=mutation_metrics,
            )

        if dry_run:
            return CompactionResult(
                notebook_name=notebook_name,
                original_word_count=original_word_count,
                compacted_word_count=compacted_word_count,
                word_count_savings=word_count_savings,
                original_source_count=original_source_count,
                compacted_bundle_count=compacted_bundle_count,
                bundle_count_reduction=bundle_count_reduction,
                changes_needed=True,
                is_optimal=False,
                consolidated_sources=consolidated_bundles,
                remote_synced=False,
                state_updated=False,
                before_source_metrics=before_source_metrics,
                after_bundle_metrics=after_bundle_metrics,
                mutation_metrics=mutation_metrics,
            )

        # Phase 0: Create local backup prior to any remote mutation
        target_archive_dir = archive_dir or Path("archives")
        backup_path = self.create_local_backup(
            notebook_name, base_sources or active_docs, target_archive_dir
        )

        # Phase 1: Upload newly compacted bundles to target provider
        uploaded_remote_ids: dict[str, str] = {}
        remote_synced = False
        notebook_id = target_notebook_id or ""
        if target_provider:
            if not notebook_id:
                notebook_id = target_provider.ensure_notebook_exists(notebook_name)
            for bundle in consolidated_bundles:
                bundle_doc = SourceDocument(
                    id=bundle.id,
                    title=bundle.title,
                    content=bundle.content,
                )
                remote_id = target_provider.upload_document(notebook_id, bundle_doc)
                uploaded_remote_ids[bundle.id] = remote_id
            remote_synced = True

        # Phase 2: Prune obsolete remote sources after Phase 1 succeeds
        deleted_remote_ids: list[str] = []
        if target_provider and remote_synced:
            deleted_remote_ids = self._prune_remote_sources(
                target_provider,
                notebook_id,
                obsolete_ids,
                uploaded_remote_ids,
            )

        # Persist updated IngestionState
        state_updated = self._persist_mutation_state(
            removed_source_ids=removed_source_ids,
            superseded_keys=superseded_keys,
            active_docs=active_docs,
            consolidated_bundles=consolidated_bundles,
            uploaded_remote_ids=uploaded_remote_ids,
            notebook_name=notebook_name,
        )

        self._notebooks[notebook_name] = active_docs

        return CompactionResult(
            notebook_name=notebook_name,
            original_word_count=original_word_count,
            compacted_word_count=compacted_word_count,
            word_count_savings=word_count_savings,
            original_source_count=original_source_count,
            compacted_bundle_count=compacted_bundle_count,
            bundle_count_reduction=bundle_count_reduction,
            changes_needed=True,
            is_optimal=False,
            backup_path=backup_path,
            consolidated_sources=consolidated_bundles,
            remote_synced=remote_synced,
            state_updated=state_updated,
            deleted_remote_ids=deleted_remote_ids,
            uploaded_remote_ids=uploaded_remote_ids,
            before_source_metrics=before_source_metrics,
            after_bundle_metrics=after_bundle_metrics,
            mutation_metrics=mutation_metrics,
        )

    def compact_live_notebook(  # noqa: PLR0913
        self,
        notebook_id: str,
        notebook_name: str,
        target_provider: TargetProvider,
        new_sources: Sequence[SourceDocument] = (),
        max_words: int | None = None,
        archive_dir: Path | str | None = None,
        dry_run: bool = False,  # noqa: FBT001, FBT002
        removed_source_ids: Sequence[str] = (),
        target_mode: CompactionTargetMode | None = None,
        confirm_replace: bool = False,  # noqa: FBT001, FBT002
        new_notebook_name: str | None = None,
    ) -> CompactionResult:
        """Fetch remote sources, preserve unextractable items, and compact live notebook.

        1. Fetches remote sources via target_provider.list_sources(notebook_id).
        2. Partitions unextractable items into skipped_unextractable.
        3. Converts extractable items to SourceDocuments and combines with new_sources.
        4. Applies source mutations with obsolete remote IDs of extractable items.
        5. Preserves unextractable remote items untouched and attaches metrics.
        """
        if target_mode == CompactionTargetMode.REPLACE_IN_PLACE and not confirm_replace:
            msg = "Confirmation required to replace existing notebook in-place."
            raise ValidationError(msg)

        raw_sources = target_provider.list_sources(notebook_id)
        extractable_items: list[dict[str, Any]] = []
        skipped_unextractable: list[str] = []

        for item in raw_sources:
            ext_val = str(item.get("extractable", "true")).strip().lower()
            content_str = str(item.get("content", "")).strip()
            if ext_val == "false" or not content_str:
                name = str(item.get("title") or item.get("id") or "unextractable")
                skipped_unextractable.append(name)
            else:
                extractable_items.append(item)

        extractable_docs = [
            SourceDocument(
                id=str(item.get("id", "")),
                title=str(item.get("title") or item.get("id", "")),
                content=str(item.get("content", "")),
            )
            for item in extractable_items
        ]

        cleaned_new_name = (new_notebook_name or "").strip()
        if target_mode == CompactionTargetMode.CREATE_NEW_NOTEBOOK:
            today_str = datetime.now(UTC).strftime("%Y-%m-%d")
            dest_nb_name = cleaned_new_name or f"{notebook_name} (Compacted {today_str})"
            # In CREATE_NEW_NOTEBOOK, do NOT delete obsolete sources from original notebook
            obsolete_ids: list[str] = []
            target_nb_id = (
                target_provider.ensure_notebook_exists(dest_nb_name)
                if target_provider and not dry_run
                else None
            )
        else:
            obsolete_ids = [str(item["id"]) for item in extractable_items if item.get("id")]
            target_nb_id = notebook_id
            dest_nb_name = notebook_name

        result = self.apply_source_mutations(
            notebook_name=notebook_name,
            added_or_updated=new_sources,
            removed_source_ids=removed_source_ids,
            existing_sources=extractable_docs,
            target_provider=target_provider,
            archive_dir=archive_dir,
            max_words=max_words,
            dry_run=dry_run,
            obsolete_remote_ids=obsolete_ids,
            force_compaction=True,
            target_notebook_id=target_nb_id,
        )

        unextractable_warnings: list[str] = (
            [
                (
                    f"Unextractable source '{name}' remains only in original notebook "
                    f"'{notebook_name}' and was not copied to '{dest_nb_name}'."
                )
                for name in skipped_unextractable
            ]
            if target_mode == CompactionTargetMode.CREATE_NEW_NOTEBOOK and skipped_unextractable
            else []
        )

        result.skipped_unextractable = skipped_unextractable
        result.unextractable_warnings = unextractable_warnings
        result.target_notebook_name = dest_nb_name
        result.mutation_metrics = replace(
            result.mutation_metrics, unextractable_preserved_count=len(skipped_unextractable)
        )
        return result


class _QuotedDumper(yaml.SafeDumper):
    def represent_mapping(
        self,
        tag: str,
        mapping: object,
        flow_style: object = None,
    ) -> yaml.MappingNode:
        value: list[tuple[yaml.Node, yaml.Node]] = []
        node = yaml.MappingNode(tag, value, flow_style=flow_style)
        if self.alias_key is not None:
            self.represented_objects[self.alias_key] = node
        items: list[tuple[Any, Any]] = list(mapping.items()) if isinstance(mapping, dict) else []
        for item_key, item_value in items:
            node_key = self.represent_scalar("tag:yaml.org,2002:str", str(item_key))
            node_value = self.represent_data(item_value)
            value.append((node_key, node_value))
        return node


def _str_representer(dumper: yaml.SafeDumper, data: str) -> yaml.ScalarNode:
    return dumper.represent_scalar("tag:yaml.org,2002:str", data, style='"')


_QuotedDumper.add_representer(str, _str_representer)


class LocalNotebookExporter:
    """Service for extracting notebook sources to local Markdown files with YAML metadata."""

    def __init__(
        self,
        compaction_engine: SingleNotebookCompactionEngine | None = None,
        target_provider: TargetProvider | None = None,
    ) -> None:
        self.compaction_engine = compaction_engine or SingleNotebookCompactionEngine()
        self.target_provider = target_provider

    def format_yaml_frontmatter(self, doc: SourceDocument) -> str:
        """Render a standardized YAML frontmatter header block for a source document."""
        title = doc.title or ""
        meta = doc.metadata or ContextMetadata()

        res_loc = meta.resource_location or meta.source_url or doc.url or ""
        scraped_at = meta.scraped_at or meta.created_at or ""
        creation_date = meta.creation_date or meta.date or ""
        modification_date = meta.modification_date or ""
        file_format = meta.file_format or meta.content_type or doc.content_type or "text/markdown"

        frontmatter: dict[str, object] = {
            "title": title,
            "id": doc.id,
            "resource_location": res_loc,
            "scraped_at": scraped_at,
            "creation_date": creation_date,
            "modification_date": modification_date,
            "file_format": file_format,
            "source_url": meta.source_url or doc.url or "",
            "author": meta.author or "",
            "created_at": meta.created_at or "",
            "filename": meta.filename or "",
            "content_type": meta.content_type or file_format,
            "file_size": meta.file_size,
            "sender": meta.sender or "",
            "subject": meta.subject or "",
            "date": meta.date or "",
            "is_attachment": meta.is_attachment,
            "is_cached": meta.is_cached,
            "is_local": meta.is_local,
            "duration_seconds": meta.duration_seconds,
            "breadcrumbs": list(meta.breadcrumbs),
            "origin_provider": meta.origin_provider or "",
            "origin_uri": meta.origin_uri or "",
            "tags": list(meta.tags),
        }

        yaml_str = yaml.dump(frontmatter, Dumper=_QuotedDumper, sort_keys=False, allow_unicode=True)
        return f"---\n{yaml_str.rstrip()}\n---"

    def extract_notebook_sources(  # noqa: PLR0913
        self,
        notebook_name_or_id: str,
        output_dir: Path | str,
        compact: bool = False,  # noqa: FBT001, FBT002
        max_words: int | None = None,
        sources: Sequence[SourceDocument] | None = None,
        isolate_notebook_dir: bool = False,  # noqa: FBT001, FBT002
    ) -> list[Path]:
        """Extract all sources for a notebook to local disk Markdown files.

        Args:
            notebook_name_or_id: Name or ID of the notebook.
            output_dir: Output root directory.
            compact: Whether to compact sources before exporting.
            max_words: Maximum words per compacted bundle.
            sources: Optional explicit sources to export.
            isolate_notebook_dir: If True, writes into <output_dir>/notebooks/<slug>/.
                If False, writes flat into <output_dir>.
        """
        input_sources: list[SourceDocument] = []
        if sources is not None:
            input_sources = list(sources)
        else:
            input_sources = self.compaction_engine.get_notebook_sources(notebook_name_or_id)

        if not input_sources:
            msg = (
                f"Notebook '{notebook_name_or_id}' contains no source documents or does not exist."
            )
            raise ValidationError(msg)

        if isolate_notebook_dir:
            output_path = resolve_notebook_dir(output_dir, notebook_name_or_id)
        else:
            output_path = Path(output_dir)
        output_path.mkdir(parents=True, exist_ok=True)
        written_files: list[Path] = []

        if compact:
            compaction_res = self.compaction_engine.compact_notebook(
                notebook_name=notebook_name_or_id,
                sources=input_sources,
                dry_run=True,
                max_words=max_words,
            )
            bundles = compaction_res.consolidated_sources
            used_names: set[str] = set()
            for idx, bundle in enumerate(bundles, 1):
                bundle_id = (bundle.id or f"bundle_{idx}").removesuffix(".md")
                clean_base = (
                    re.sub(r"[^\w\s-]", "", bundle_id.lower()).replace(" ", "_") or f"bundle_{idx}"
                )
                clean_name = _allocate_safe_markdown_stem(
                    clean_base, f"bundle_{idx}", used_names, idx
                )
                file_path = output_path / f"{clean_name}.md"

                doc = SourceDocument(
                    id=bundle.id,
                    title=bundle.title,
                    content=bundle.content,
                )
                yaml_header = self.format_yaml_frontmatter(doc)
                content_header = (
                    f"# {bundle.title}\n\n"
                    if bundle.title and not bundle.content.startswith("#")
                    else ""
                )
                _write_text_atomic(file_path, f"{yaml_header}\n\n{content_header}{bundle.content}")
                written_files.append(file_path)
        else:
            used_names = set()
            for idx, doc in enumerate(input_sources, 1):
                doc_id = (doc.id or f"source_{idx}").removesuffix(".md")
                clean_base = (
                    re.sub(r"[^\w\s-]", "", doc_id.lower()).replace(" ", "_") or f"source_{idx}"
                )
                clean_name = _allocate_safe_markdown_stem(
                    clean_base, f"source_{idx}", used_names, idx
                )
                file_path = output_path / f"{clean_name}.md"

                yaml_header = self.format_yaml_frontmatter(doc)
                content_header = (
                    f"# {doc.title}\n\n" if doc.title and not doc.content.startswith("#") else ""
                )
                _write_text_atomic(file_path, f"{yaml_header}\n\n{content_header}{doc.content}")
                written_files.append(file_path)

        return written_files

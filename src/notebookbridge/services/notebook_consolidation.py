"""Multi-Notebook Consolidation and Compaction Engine."""

import unicodedata
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from typing import Any

from notebookbridge.domain.exceptions import ConsolidationError
from notebookbridge.domain.models import ConsolidatedSource, ContentHash, Notebook, SourceDocument
from notebookbridge.services.consolidation import ConsolidationService
from notebookbridge.services.notebook_compaction import SingleNotebookCompactionEngine
from notebookbridge.services.redundancy_pruning import RedundancyPruningService


def validate_merge_destination_name(
    dest_name: str,
    selected_source_titles: Sequence[str],
    existing_titles: Sequence[str],
    *,
    allow_overwrite: bool = False,
) -> tuple[bool, str]:
    """Validate merge destination notebook name against collisions with source and existing titles.

    Args:
        dest_name: Proposed destination notebook title.
        selected_source_titles: Titles of notebooks selected for merging.
        existing_titles: Titles of all existing notebooks.
        allow_overwrite: If True, bypass collision guard and allow overwrite.

    Returns:
        A tuple of (is_valid, final_or_suggested_name). If a collision occurs and allow_overwrite
        is False, returns (False, f"{dest_name} (Merged YYYY-MM-DD)").
    """
    cleaned_dest = dest_name.strip()
    if not cleaned_dest:
        return False, ""
    if allow_overwrite:
        return True, cleaned_dest

    dest_lower = unicodedata.normalize("NFC", cleaned_dest).casefold()
    collision_set = {
        unicodedata.normalize("NFC", t).strip().casefold()
        for t in selected_source_titles
        if t.strip()
    } | {unicodedata.normalize("NFC", t).strip().casefold() for t in existing_titles if t.strip()}

    if dest_lower in collision_set:
        today_str = datetime.now(UTC).strftime("%Y-%m-%d")
        suggested = f"{cleaned_dest} (Merged {today_str})"
        return False, suggested

    return True, cleaned_dest


@dataclass
class MultiNotebookConsolidationResult:
    """Result payload returned by multi-notebook consolidation and compaction."""

    target_notebook_name: str
    target_notebook_id: str | None
    bundles: list[ConsolidatedSource]
    original_documents: list[SourceDocument]
    compacted_documents: list[SourceDocument]
    word_count_savings: int
    bundle_count_reduction: int
    deduplication_stats: dict[str, object]
    dry_run: bool = False
    status: str = "success"
    message: str = ""
    uploaded_doc_ids: list[str] = field(default_factory=list)
    skipped_unextractable: list[str] = field(default_factory=list)
    unextractable_warnings: list[str] = field(default_factory=list)

    def get(self, key: str, default: object = None) -> object:
        """Dictionary-like get access for result properties."""
        return getattr(self, key, default)

    def __getitem__(self, item: str) -> object:
        """Dictionary-like subscript access for result properties."""
        try:
            return getattr(self, item)
        except AttributeError:
            msg = f"Key '{item}' not found in MultiNotebookConsolidationResult"
            raise KeyError(msg) from None


class MultiNotebookConsolidationEngine:
    """Consolidates and compacts source documents across multiple notebooks."""

    def __init__(
        self,
        consolidation_service: ConsolidationService | None = None,
        redundancy_pruning_service: RedundancyPruningService | None = None,
        compaction_engine: SingleNotebookCompactionEngine | None = None,
    ) -> None:
        self.consolidation_service = consolidation_service or ConsolidationService()
        self.redundancy_pruning_service = redundancy_pruning_service or RedundancyPruningService()
        self.compaction_engine = compaction_engine or SingleNotebookCompactionEngine(
            consolidation_service=self.consolidation_service
        )

    def _extract_documents(
        self, source_notebooks: Sequence[object]
    ) -> tuple[list[SourceDocument], list[str]]:
        """Extract all SourceDocument objects and unextractable names from input notebooks."""
        extracted: list[SourceDocument] = []
        unextractable: list[str] = []
        for item in source_notebooks:
            docs, unext = self._extract_from_item(item)
            extracted.extend(docs)
            for u in unext:
                if u not in unextractable:
                    unextractable.append(u)
        return extracted, unextractable

    def _extract_from_item(  # noqa: C901, PLR0912
        self, item: object
    ) -> tuple[list[SourceDocument], list[str]]:
        """Extract documents and unextractables from a single notebook item."""
        if isinstance(item, SourceDocument):
            return [item], []
        if isinstance(item, Notebook):
            return [self._to_source_document(src) for src in item.sources], []

        docs: list[object] = []
        unextractable: list[str] = []
        if isinstance(item, dict):
            raw_docs = item.get("documents") or item.get("sources") or item.get("docs")
            if isinstance(raw_docs, list | tuple):
                docs = list(raw_docs)
            unext = item.get("skipped_unextractable") or item.get("unextractable_sources")
            if isinstance(unext, list | tuple):
                unextractable.extend(str(u) for u in unext if u)
        elif isinstance(item, list | tuple):
            docs = list(item)
        elif hasattr(item, "documents"):
            raw_docs = getattr(item, "documents", None)
            if isinstance(raw_docs, list | tuple):
                docs = list(raw_docs)
        if not docs and not isinstance(item, dict | list | tuple) and hasattr(item, "sources"):
            raw_sources = getattr(item, "sources", None)
            if isinstance(raw_sources, list | tuple):
                docs = list(raw_sources)

        if hasattr(item, "skipped_unextractable"):
            unext = getattr(item, "skipped_unextractable", None)
            if isinstance(unext, list | tuple):
                unextractable.extend(str(u) for u in unext if u)

        extracted_docs: list[SourceDocument] = []
        for doc in docs:
            if isinstance(doc, dict):
                raw_ext = doc.get("extractable", True)
                is_unextractable_flag = (
                    raw_ext is False
                    or (isinstance(raw_ext, int) and not isinstance(raw_ext, bool) and raw_ext == 0)
                    or str(raw_ext).strip().lower() in {"false", "0"}
                )
                content_val = str(doc.get("content") or "").strip()
                if is_unextractable_flag or not content_val:
                    name = str(doc.get("title") or doc.get("id") or "unextractable")
                    if name not in unextractable:
                        unextractable.append(name)
                    continue
            extracted_docs.append(self._to_source_document(doc))

        return extracted_docs, unextractable

    def _to_source_document(self, item: object) -> SourceDocument:
        """Convert a document or source representation to SourceDocument."""
        if isinstance(item, SourceDocument):
            return item
        if isinstance(item, ConsolidatedSource):
            return SourceDocument(
                id=item.id,
                title=item.title,
                content=item.content,
            )
        if isinstance(item, dict):
            raw_url = item.get("url")
            url_str = str(raw_url) if raw_url else ""
            return SourceDocument(
                id=str(item.get("id") or item.get("source_id") or "doc"),
                title=str(item.get("title") or "Untitled"),
                content=str(item.get("content") or ""),
                url=url_str,
            )
        doc_id = str(getattr(item, "id", None) or getattr(item, "source_id", None) or "doc")
        title = str(getattr(item, "title", None) or "Untitled")
        content = str(getattr(item, "content", None) or "")
        raw_url = getattr(item, "url", None)
        url_str = str(raw_url) if raw_url else ""
        return SourceDocument(id=doc_id, title=title, content=content, url=url_str)

    def consolidate_multi_notebooks(  # noqa: C901, PLR0912, PLR0913, PLR0915
        self,
        source_notebooks: Sequence[object],
        target_notebook_name: str,
        target_provider: Any = None,  # noqa: ANN401
        dry_run: bool = False,  # noqa: FBT001, FBT002
        *,
        allow_overwrite: bool | None = None,
        existing_destination_titles: Sequence[str] | None = None,
        skipped_unextractable: Sequence[str] | None = None,
        lossless: bool = True,
    ) -> MultiNotebookConsolidationResult:
        """Deduplicate and compact multiple source notebooks into consolidated bundles.

        Args:
            source_notebooks: Sequence of Notebook objects, dicts, or lists of source documents.
            target_notebook_name: Name of the target notebook.
            target_provider: Optional TargetProvider backend instance.
            dry_run: If True, preview stats without mutating remote target or local state.
            allow_overwrite: If True, allow overwriting existing destination notebook.
                If False, strictly reject collision against source titles.
                If None, skips implicit collision guard unless existing_destination_titles is set.
            existing_destination_titles: Optional existing titles to check for collisions.
            skipped_unextractable: Optional list of unextractable source names across inputs.

        Returns:
            MultiNotebookConsolidationResult containing stats, bundles, and execution status.

        Raises:
            ConsolidationError: If source notebooks contain no documents or on destination
                collision.
        """
        source_titles: list[str] = []
        for item in source_notebooks:
            if isinstance(item, SourceDocument | ConsolidatedSource):
                continue
            if isinstance(item, Notebook):
                source_titles.append(item.name)
            elif isinstance(item, dict):
                t = item.get("title") or item.get("name")
                if t:
                    source_titles.append(str(t))
            else:
                title_attr = getattr(item, "title", None)
                if title_attr:
                    source_titles.append(str(title_attr))
                else:
                    name_attr = getattr(item, "name", None)
                    if name_attr:
                        source_titles.append(str(name_attr))

        should_check_collision = (
            existing_destination_titles is not None or allow_overwrite is not None
        )
        if should_check_collision:
            titles_to_check: list[str] = (
                list(existing_destination_titles) if existing_destination_titles is not None else []
            )
            is_valid, suggested_name = validate_merge_destination_name(
                dest_name=target_notebook_name,
                selected_source_titles=source_titles,
                existing_titles=titles_to_check,
                allow_overwrite=bool(allow_overwrite),
            )
            if not is_valid:
                if not suggested_name:
                    msg = "Destination notebook name cannot be empty or whitespace-only."
                    raise ConsolidationError(msg)
                msg = (
                    f"Destination notebook name collision: '{target_notebook_name}' already exists "
                    f"or collides with source titles. Suggested: '{suggested_name}'. "
                    "Pass allow_overwrite=True to overwrite."
                )
                raise ConsolidationError(msg)

        raw_documents, item_unextractable = self._extract_documents(source_notebooks)
        if not raw_documents:
            msg = "No source documents found across provided source notebooks"
            raise ConsolidationError(msg)

        aggregated_unextractable: list[str] = list(dict.fromkeys(skipped_unextractable or []))
        for u in item_unextractable:
            if u not in aggregated_unextractable:
                aggregated_unextractable.append(u)

        unextractable_warnings: list[str] = [
            f"Unextractable source '{name}' remaining in original notebook was omitted "
            f"from merged notebook '{target_notebook_name}'."
            for name in aggregated_unextractable
        ]

        initial_word_count = sum(len(doc.content.split()) for doc in raw_documents)

        # 1. Document-level near-duplicate pruning across notebooks
        pruned_docs = self.redundancy_pruning_service.prune_near_duplicates(raw_documents)

        # 2. Paragraph-level redundancy deduplication across documents.
        # Refresh content_hash because dataclasses.replace(..., content=...)
        # retains the stale pre-deduplication hash.
        deduped_docs = self.redundancy_pruning_service.deduplicate_paragraphs_across_documents(
            pruned_docs
        )
        compacted_docs: list[SourceDocument] = []
        for doc in deduped_docs:
            computed_hash = ContentHash.from_payload(doc.content)
            if doc.content_hash != computed_hash:
                compacted_docs.append(replace(doc, content_hash=computed_hash))
            else:
                compacted_docs.append(doc)

        compacted_word_count = sum(len(doc.content.split()) for doc in compacted_docs)

        # 3. Consolidation into capacity bundles
        bundles = self.consolidation_service.consolidate(
            compacted_docs,
            notebook_name=target_notebook_name,
            lossless=lossless,
        )

        final_word_count = sum(bundle.word_count for bundle in bundles)
        word_count_savings = max(0, initial_word_count - compacted_word_count)
        raw_bundle_count = len(raw_documents)
        final_bundle_count = len(bundles)
        bundle_count_reduction = max(0, raw_bundle_count - final_bundle_count)

        deduplication_stats: dict[str, object] = {
            "raw_documents_count": len(raw_documents),
            "deduplicated_documents_count": len(compacted_docs),
            "initial_word_count": initial_word_count,
            "compacted_word_count": compacted_word_count,
            "final_word_count": final_word_count,
            "word_count_savings": word_count_savings,
            "raw_bundle_count": raw_bundle_count,
            "final_bundle_count": final_bundle_count,
            "bundle_count_reduction": bundle_count_reduction,
        }

        target_notebook_id: str | None = None
        uploaded_doc_ids: list[str] = []

        if target_provider is not None and not dry_run:
            if lossless:
                self.compaction_engine.verify_lossless_roundtrip(
                    compacted_docs, bundles, raise_on_error=True
                )
            if hasattr(target_provider, "ensure_notebook_exists"):
                target_notebook_id = target_provider.ensure_notebook_exists(target_notebook_name)
            if target_notebook_id and hasattr(target_provider, "upload_document"):
                for bundle in bundles:
                    doc = SourceDocument(
                        id=bundle.id,
                        title=bundle.title,
                        content=bundle.content,
                    )
                    uploaded_id = target_provider.upload_document(target_notebook_id, doc)
                    uploaded_doc_ids.append(uploaded_id)

        return MultiNotebookConsolidationResult(
            target_notebook_name=target_notebook_name,
            target_notebook_id=target_notebook_id,
            bundles=bundles,
            original_documents=raw_documents,
            compacted_documents=compacted_docs,
            word_count_savings=word_count_savings,
            bundle_count_reduction=bundle_count_reduction,
            deduplication_stats=deduplication_stats,
            dry_run=dry_run,
            status="success",
            message=f"Consolidated {len(raw_documents)} documents into {len(bundles)} bundles",
            uploaded_doc_ids=uploaded_doc_ids,
            skipped_unextractable=aggregated_unextractable,
            unextractable_warnings=unextractable_warnings,
        )

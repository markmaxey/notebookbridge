"""Multi-Notebook Consolidation and Compaction Engine."""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from notebookbridge.domain.exceptions import ConsolidationError
from notebookbridge.domain.models import ConsolidatedSource, Notebook, SourceDocument
from notebookbridge.services.consolidation import ConsolidationService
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
    if allow_overwrite:
        return True, cleaned_dest

    dest_lower = cleaned_dest.lower()
    collision_set = {t.strip().lower() for t in selected_source_titles if t.strip()} | {
        t.strip().lower() for t in existing_titles if t.strip()
    }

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
    ) -> None:
        self.consolidation_service = consolidation_service or ConsolidationService()
        self.redundancy_pruning_service = redundancy_pruning_service or RedundancyPruningService()

    def _extract_documents(self, source_notebooks: Sequence[object]) -> list[SourceDocument]:
        """Extract all SourceDocument objects from input notebooks."""
        extracted: list[SourceDocument] = []
        for item in source_notebooks:
            extracted.extend(self._extract_from_item(item))
        return extracted

    def _extract_from_item(self, item: object) -> list[SourceDocument]:
        """Extract documents from a single notebook item."""
        if isinstance(item, SourceDocument):
            return [item]
        if isinstance(item, Notebook):
            return [self._to_source_document(src) for src in item.sources]

        docs: list[object] = []
        if isinstance(item, dict):
            docs = item.get("documents") or item.get("sources") or item.get("docs") or []
        elif isinstance(item, list | tuple):
            docs = list(item)
        elif hasattr(item, "documents"):
            raw_docs = getattr(item, "documents", None)
            if isinstance(raw_docs, list | tuple):
                docs = list(raw_docs)
        elif hasattr(item, "sources"):
            raw_sources = getattr(item, "sources", None)
            if isinstance(raw_sources, list | tuple):
                docs = list(raw_sources)

        return [self._to_source_document(doc) for doc in docs]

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
        doc_id = str(getattr(item, "id", None) or getattr(item, "source_id", "doc"))
        title = str(getattr(item, "title", "Untitled"))
        content = str(getattr(item, "content", ""))
        raw_url = getattr(item, "url", None)
        url_str = str(raw_url) if raw_url else ""
        return SourceDocument(id=doc_id, title=title, content=content, url=url_str)

    def consolidate_multi_notebooks(
        self,
        source_notebooks: Sequence[object],
        target_notebook_name: str,
        target_provider: Any = None,  # noqa: ANN401
        dry_run: bool = False,  # noqa: FBT001, FBT002
    ) -> MultiNotebookConsolidationResult:
        """Deduplicate and compact multiple source notebooks into consolidated bundles.

        Args:
            source_notebooks: Sequence of Notebook objects, dicts, or lists of source documents.
            target_notebook_name: Name of the target notebook.
            target_provider: Optional TargetProvider backend instance.
            dry_run: If True, preview stats without mutating remote target or local state.

        Returns:
            MultiNotebookConsolidationResult containing stats, bundles, and execution status.

        Raises:
            ConsolidationError: If source notebooks contain no documents.
        """
        raw_documents = self._extract_documents(source_notebooks)
        if not raw_documents:
            msg = "No source documents found across provided source notebooks"
            raise ConsolidationError(msg)

        initial_word_count = sum(len(doc.content.split()) for doc in raw_documents)

        # 1. Document-level near-duplicate pruning across notebooks
        pruned_docs = self.redundancy_pruning_service.prune_near_duplicates(raw_documents)

        # 2. Paragraph-level redundancy deduplication across documents
        compacted_docs = self.redundancy_pruning_service.deduplicate_paragraphs_across_documents(
            pruned_docs
        )

        compacted_word_count = sum(len(doc.content.split()) for doc in compacted_docs)

        # 3. Consolidation into capacity bundles
        bundles = self.consolidation_service.consolidate(
            compacted_docs, notebook_name=target_notebook_name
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
        )

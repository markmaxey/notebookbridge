"""Bundle optimizer for consolidating source documents into NotebookLM capacity bundles."""

import logging

from notebookbridge.domain.models import ConsolidatedSource, SourceDocument

logger = logging.getLogger(__name__)


class BundleOptimizer:
    """Consolidates documents into optimal word-count capacity bundles for NotebookLM."""

    @staticmethod
    def _normalize_text(text: str) -> str:
        return (
            text.replace("\ufeff", "")
            .replace("\r\n", "\n")
            .replace("\r", "\n")
            .replace("\u2028", "\n")
            .replace("\u2029", "\n")
        )

    def _format_document_entry(self, doc: SourceDocument) -> str:
        title = self._normalize_text(doc.title)
        content = self._normalize_text(doc.content)
        return f"# {title}\nSource URL: {doc.url or 'N/A'}\n\n{content}"

    def _count_words(self, text: str) -> int:
        return len(text.split())

    def create_optimal_bundles(
        self, documents: list[SourceDocument], max_words_per_bundle: int = 450000
    ) -> list[ConsolidatedSource]:
        """Groups documents into consolidated source files up to max_words_per_bundle."""
        if not documents:
            return []

        bundles: list[ConsolidatedSource] = []
        current_docs: list[SourceDocument] = []
        current_word_count = 0

        for doc in documents:
            doc_words = self._count_words(self._format_document_entry(doc))

            if doc_words > max_words_per_bundle:
                logger.warning(
                    "Document '%s' has %d words (including header), exceeding "
                    "max_words_per_bundle=%d; placing in isolated bundle.",
                    doc.source_id,
                    doc_words,
                    max_words_per_bundle,
                )
                if current_docs:
                    bundles.append(self._build_consolidated_source(len(bundles) + 1, current_docs))
                    current_docs = []
                    current_word_count = 0
                bundles.append(self._build_consolidated_source(len(bundles) + 1, [doc]))
                continue

            separator_words = 1 if current_docs else 0
            if current_docs and (
                current_word_count + separator_words + doc_words > max_words_per_bundle
            ):
                # Finalize current bundle
                bundles.append(self._build_consolidated_source(len(bundles) + 1, current_docs))
                current_docs = []
                current_word_count = 0
                separator_words = 0

            current_docs.append(doc)
            current_word_count += separator_words + doc_words

        if current_docs:
            bundles.append(self._build_consolidated_source(len(bundles) + 1, current_docs))

        return bundles

    def _build_consolidated_source(
        self, index: int, docs: list[SourceDocument]
    ) -> ConsolidatedSource:
        combined_content = "\n\n---\n\n".join(self._format_document_entry(d) for d in docs)
        source_ids = tuple(d.source_id for d in docs)

        return ConsolidatedSource(
            id=f"bundle_{index}",
            title=f"Consolidated Bundle {index}",
            content=combined_content,
            source_ids=source_ids,
        )

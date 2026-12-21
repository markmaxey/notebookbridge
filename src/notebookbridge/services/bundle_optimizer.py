"""Bundle optimizer for consolidating source documents into NotebookLM capacity bundles."""

import logging
import re

from notebookbridge.domain.models import ConsolidatedSource, SourceDocument

logger = logging.getLogger(__name__)
_WORD_RE = re.compile(r"\S+")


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
        return sum(1 for _ in _WORD_RE.finditer(text))

    def create_optimal_bundles(
        self, documents: list[SourceDocument], max_words_per_bundle: int = 450000
    ) -> list[ConsolidatedSource]:
        """Groups documents into consolidated source files up to max_words_per_bundle."""
        if not documents:
            return []

        bundles: list[ConsolidatedSource] = []
        current_docs: list[SourceDocument] = []
        current_formatted: list[str] = []
        current_word_count = 0

        for doc in documents:
            formatted = self._format_document_entry(doc)
            doc_words = self._count_words(formatted)

            if doc_words > max_words_per_bundle:
                logger.warning(
                    "Document '%s' has %d words (including header), exceeding "
                    "max_words_per_bundle=%d; placing in isolated bundle.",
                    doc.source_id,
                    doc_words,
                    max_words_per_bundle,
                )
                if current_docs:
                    bundles.append(
                        self._build_consolidated_source(
                            len(bundles) + 1, current_docs, current_formatted
                        )
                    )
                    current_docs = []
                    current_formatted = []
                    current_word_count = 0
                bundles.append(
                    self._build_consolidated_source(len(bundles) + 1, [doc], [formatted])
                )
                continue

            separator_words = 1 if current_docs else 0
            if current_docs and (
                current_word_count + separator_words + doc_words > max_words_per_bundle
            ):
                # Finalize current bundle
                bundles.append(
                    self._build_consolidated_source(
                        len(bundles) + 1, current_docs, current_formatted
                    )
                )
                current_docs = []
                current_formatted = []
                current_word_count = 0
                separator_words = 0

            current_docs.append(doc)
            current_formatted.append(formatted)
            current_word_count += separator_words + doc_words

        if current_docs:
            bundles.append(
                self._build_consolidated_source(len(bundles) + 1, current_docs, current_formatted)
            )

        return bundles

    def _build_consolidated_source(
        self,
        index: int,
        docs: list[SourceDocument],
        formatted_entries: list[str] | None = None,
    ) -> ConsolidatedSource:
        entries = (
            formatted_entries
            if formatted_entries is not None
            else [self._format_document_entry(d) for d in docs]
        )
        combined_content = "\n\n---\n\n".join(entries)
        source_ids = tuple(d.source_id for d in docs)

        return ConsolidatedSource(
            id=f"bundle_{index}",
            title=f"Consolidated Bundle {index}",
            content=combined_content,
            source_ids=source_ids,
        )

"""Bundle optimizer for consolidating source documents into NotebookLM capacity bundles."""

from notebookbridge.domain.models import ConsolidatedSource, SourceDocument


class BundleOptimizer:
    """Consolidates documents into optimal word-count capacity bundles for NotebookLM."""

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
            doc_words = self._count_words(doc.content)

            if current_docs and (current_word_count + doc_words > max_words_per_bundle):
                # Finalize current bundle
                bundles.append(self._build_consolidated_source(len(bundles) + 1, current_docs))
                current_docs = []
                current_word_count = 0

            current_docs.append(doc)
            current_word_count += doc_words

        if current_docs:
            bundles.append(self._build_consolidated_source(len(bundles) + 1, current_docs))

        return bundles

    def _build_consolidated_source(
        self, index: int, docs: list[SourceDocument]
    ) -> ConsolidatedSource:
        combined_content = "\n\n---\n\n".join(
            f"# {d.title}\nSource URL: {d.url or 'N/A'}\n\n{d.content}" for d in docs
        )
        source_ids = tuple(d.source_id for d in docs)

        return ConsolidatedSource(
            id=f"bundle_{index}",
            title=f"Consolidated Bundle {index}",
            content=combined_content,
            source_ids=source_ids,
        )

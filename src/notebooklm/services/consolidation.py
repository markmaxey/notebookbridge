"""Consolidation domain service for packaging source documents into consolidated sources."""

import hashlib
import re
from collections.abc import Sequence

from notebooklm.domain.exceptions import ConsolidationError
from notebooklm.domain.models import ConsolidatedSource, SourceDocument


class ConsolidationService:
    """Consolidates SourceDocument entities into ConsolidatedSource bundles.

    Enforces maximum word count limits per bundle without splitting document boundaries
    when possible, and splits single oversized documents across multiple bundles when necessary.
    """

    def __init__(self, default_max_words: int = 500_000) -> None:
        if default_max_words <= 0:
            msg = f"default_max_words must be greater than 0, got {default_max_words}"
            raise ConsolidationError(msg)
        self.default_max_words = default_max_words

    def consolidate(
        self,
        documents: Sequence[SourceDocument],
        notebook_name: str = "default",
        max_words: int | None = None,
    ) -> list[ConsolidatedSource]:
        """Consolidate source documents into one or more ConsolidatedSource aggregate bundles.

        Args:
            documents: Sequence of SourceDocument items to consolidate.
            notebook_name: Target notebook name for naming bundles.
            max_words: Maximum word count cap per bundle. Defaults to self.default_max_words.

        Returns:
            List of ConsolidatedSource aggregate objects.

        Raises:
            ConsolidationError: If max_words is <= 0.
        """
        cap = max_words if max_words is not None else self.default_max_words
        if cap <= 0:
            msg = f"max_words must be greater than 0, got {cap}"
            raise ConsolidationError(msg)

        if not documents:
            return []

        bundles: list[ConsolidatedSource] = []
        current_parts: list[tuple[str, str]] = []  # (doc_id, formatted_markdown_block)
        current_word_count = 0

        slug = self._slugify(notebook_name)

        def flush_bundle() -> None:
            nonlocal current_parts, current_word_count
            if not current_parts:
                return

            bundle_idx = len(bundles) + 1
            bundle_id = f"{slug}_bundle_{bundle_idx}"
            bundle_title = f"{notebook_name} - Bundle {bundle_idx}"
            bundle_content = "\n\n".join(chunk for _, chunk in current_parts)
            source_ids = tuple(dict.fromkeys(doc_id for doc_id, _ in current_parts))

            bundles.append(
                ConsolidatedSource(
                    id=bundle_id,
                    title=bundle_title,
                    content=bundle_content,
                    source_ids=source_ids,
                )
            )
            current_parts = []
            current_word_count = 0

        for doc in documents:
            formatted_doc = self._format_doc_markdown(doc)
            doc_words = len(formatted_doc.split())

            if doc_words > cap:
                # Flush any pending accumulated docs first
                flush_bundle()
                # Split oversized document into chunks
                chunks = self._split_document_content(doc, cap)
                for chunk_idx, chunk_text in enumerate(chunks, 1):
                    header = self._format_chunk_header(doc.title, chunk_idx)
                    formatted_chunk = f"{header}\n\n{chunk_text}"
                    bundle_idx = len(bundles) + 1
                    bundle_id = f"{slug}_bundle_{bundle_idx}"
                    bundle_title = f"{notebook_name} - Bundle {bundle_idx}"
                    bundles.append(
                        ConsolidatedSource(
                            id=bundle_id,
                            title=bundle_title,
                            content=formatted_chunk,
                            source_ids=(doc.id,),
                        )
                    )
            else:
                if current_parts and (current_word_count + doc_words > cap):
                    flush_bundle()

                current_parts.append((doc.id, formatted_doc))
                current_word_count += doc_words

        flush_bundle()
        return bundles

    def process_documents(
        self,
        documents: Sequence[SourceDocument],
        notebook_name: str = "default",
        max_words: int | None = None,
    ) -> list[ConsolidatedSource]:
        """Alias for consolidate to support process_documents terminology."""
        return self.consolidate(documents, notebook_name=notebook_name, max_words=max_words)

    @staticmethod
    def _format_doc_markdown(doc: SourceDocument) -> str:
        return f"# {doc.title}\n\n{doc.content}"

    @staticmethod
    def _format_chunk_header(title: str, chunk_idx: int) -> str:
        return f"# {title} (Part {chunk_idx})"

    @staticmethod
    def _slugify(text: str) -> str:
        cleaned = re.sub(r"[^\w\s-]", "", text.lower())
        slug = re.sub(r"[-\s]+", "_", cleaned).strip("_") or "notebook"
        title_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()[:6]
        return f"{slug}_{title_hash}"

    @staticmethod
    def _split_document_content(doc: SourceDocument, cap: int) -> list[str]:
        words = doc.content.split()
        if not words:
            return [""]

        # Calculate exact header word cost dynamically for chunks
        sample_header = ConsolidationService._format_chunk_header(doc.title, chunk_idx=100)
        header_word_cost = len(sample_header.split())
        effective_cap = max(1, cap - header_word_cost)

        chunks: list[str] = []
        for i in range(0, len(words), effective_cap):
            chunk_words = words[i : i + effective_cap]
            chunks.append(" ".join(chunk_words))
        return chunks

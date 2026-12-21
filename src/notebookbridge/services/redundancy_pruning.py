"""Logical Redundancy and Paragraph-Level Deduplication Engine."""

import hashlib
import logging
import re
from collections.abc import Sequence
from dataclasses import replace

from notebookbridge.domain.models import ContentHash, SourceDocument
from notebookbridge.services.pruning_service import DEFAULT_STOP_WORDS

logger = logging.getLogger(__name__)


def _normalize_text(text: str) -> str:
    """Normalize CRLF, bare CR, Unicode line separators to LF and strip BOM."""
    return (
        text.replace("\ufeff", "")
        .replace("\r\n", "\n")
        .replace("\r", "\n")
        .replace("\u2028", "\n")
        .replace("\u2029", "\n")
    )


class RedundancyPruningService:
    """Service to prune document-level near-duplicates and intra-document paragraph redundancies."""

    def __init__(
        self,
        max_doc_similarity: float = 0.85,
        min_paragraph_words: int = 4,
    ) -> None:
        """Initialize service with max similarity threshold and minimum paragraph word length."""
        self.max_doc_similarity = max_doc_similarity
        self.min_paragraph_words = min_paragraph_words

    def compute_doc_similarity(self, doc1: SourceDocument, doc2: SourceDocument) -> float:
        """Compute Jaccard similarity score between two source documents based on token overlap."""
        tokens1 = set(re.findall(r"\b[a-z]{3,}\b", doc1.content.lower())) - DEFAULT_STOP_WORDS
        tokens2 = set(re.findall(r"\b[a-z]{3,}\b", doc2.content.lower())) - DEFAULT_STOP_WORDS

        if not tokens1 or not tokens2:
            return 0.0

        intersection = tokens1 & tokens2
        union = tokens1 | tokens2
        if not union:
            return 0.0

        return len(intersection) / len(union)

    def prune_near_duplicates(
        self,
        documents: Sequence[SourceDocument],
        max_similarity: float | None = None,
    ) -> list[SourceDocument]:
        """Prune near-duplicate documents exceeding the pairwise similarity threshold."""
        threshold = max_similarity if max_similarity is not None else self.max_doc_similarity
        if not documents:
            return []

        retained: list[SourceDocument] = []
        # Process in batches of <= 100 items to avoid O(N^2) memory/compute blowup
        batch_size = 100

        for i in range(0, len(documents), batch_size):
            batch = documents[i : i + batch_size]
            for doc in batch:
                is_duplicate = False
                for existing in retained:
                    sim = self.compute_doc_similarity(doc, existing)
                    if sim >= threshold:
                        is_duplicate = True
                        logger.info(
                            "Pruning document '%s' (similarity %.2f with '%s' >= threshold %.2f)",
                            doc.id,
                            sim,
                            existing.id,
                            threshold,
                        )
                        break

                if not is_duplicate:
                    retained.append(doc)

        return retained

    def deduplicate_paragraphs(
        self,
        document: SourceDocument,
    ) -> SourceDocument:
        """Deduplicate repeated paragraphs within a single document while preserving structure."""
        normalized = _normalize_text(document.content)
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", normalized) if p.strip()]
        if not paragraphs:
            return document

        seen_exact: set[str] = set()
        seen_fuzzy: set[str] = set()
        kept_paragraphs: list[str] = []

        for p in paragraphs:
            words = p.split()
            p_exact = p.strip()

            if len(words) < self.min_paragraph_words:
                # Exempt short structural elements (< 4 words) unless exact 100% duplicate
                if p_exact in seen_exact:
                    continue
                seen_exact.add(p_exact)
                kept_paragraphs.append(p)
            else:
                # Normal paragraph (>= 4 words): fuzzy normalized comparison & exact check
                p_norm = re.sub(r"\W+", " ", p_exact.lower()).strip()
                if not p_norm:
                    # Punctuation/symbol/emoji-only paragraphs share empty p_norm; match exactly
                    if p_exact in seen_exact:
                        continue
                    seen_exact.add(p_exact)
                    kept_paragraphs.append(p)
                    continue

                p_hash = hashlib.sha256(p_norm.encode("utf-8")).hexdigest()

                if p_exact in seen_exact or p_norm in seen_fuzzy or p_hash in seen_fuzzy:
                    continue

                seen_exact.add(p_exact)
                seen_fuzzy.add(p_norm)
                seen_fuzzy.add(p_hash)
                kept_paragraphs.append(p)

        new_content = "\n\n".join(kept_paragraphs)
        return replace(
            document,
            content=new_content,
            content_hash=ContentHash.from_payload(new_content),
        )

    def deduplicate_paragraphs_across_documents(
        self,
        documents: Sequence[SourceDocument],
    ) -> list[SourceDocument]:
        """Deduplicate repeated paragraphs across a collection of source documents."""
        seen_exact: set[str] = set()
        seen_fuzzy: set[str] = set()
        result_docs: list[SourceDocument] = []

        for doc in documents:
            normalized = _normalize_text(doc.content)
            paragraphs = [p.strip() for p in re.split(r"\n\s*\n", normalized) if p.strip()]
            kept_paragraphs: list[str] = []

            for p in paragraphs:
                words = p.split()
                p_exact = p.strip()

                if len(words) < self.min_paragraph_words:
                    if p_exact in seen_exact:
                        continue
                    seen_exact.add(p_exact)
                    kept_paragraphs.append(p)
                else:
                    p_norm = re.sub(r"\W+", " ", p_exact.lower()).strip()
                    if not p_norm:
                        if p_exact in seen_exact:
                            continue
                        seen_exact.add(p_exact)
                        kept_paragraphs.append(p)
                        continue

                    p_hash = hashlib.sha256(p_norm.encode("utf-8")).hexdigest()

                    if p_exact in seen_exact or p_norm in seen_fuzzy or p_hash in seen_fuzzy:
                        continue

                    seen_exact.add(p_exact)
                    seen_fuzzy.add(p_norm)
                    seen_fuzzy.add(p_hash)
                    kept_paragraphs.append(p)

            new_content = "\n\n".join(kept_paragraphs)
            result_docs.append(
                replace(
                    doc,
                    content=new_content,
                    content_hash=ContentHash.from_payload(new_content),
                )
            )

        return result_docs

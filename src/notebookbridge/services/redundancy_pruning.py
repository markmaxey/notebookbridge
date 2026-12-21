"""Logical Redundancy and Paragraph-Level Deduplication Engine."""

import hashlib
import logging
import re
from collections.abc import Sequence
from dataclasses import replace

from notebookbridge.domain.models import ContentHash, SourceDocument
from notebookbridge.services.pruning_service import DEFAULT_STOP_WORDS
from notebookbridge.services.semantic_clustering import _validate_similarity_threshold

logger = logging.getLogger(__name__)
_TOKEN_RE = re.compile(r"\b[a-z]{3,}\b")
_PARAGRAPH_SPLIT_RE = re.compile(r"\n(?:[^\S\n]*\n)+")
_NON_WORD_RE = re.compile(r"\W+")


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
        self.max_doc_similarity = _validate_similarity_threshold(max_doc_similarity)
        self.min_paragraph_words = min_paragraph_words

    @staticmethod
    def _extract_tokens(content: str) -> frozenset[str]:
        """Extract normalized non-stopword token set for Jaccard similarity."""
        return frozenset(_TOKEN_RE.findall(content.lower())) - DEFAULT_STOP_WORDS

    @staticmethod
    def _jaccard_similarity(tokens1: frozenset[str], tokens2: frozenset[str]) -> float:
        """Compute Jaccard similarity between two pre-extracted token sets."""
        if not tokens1 or not tokens2:
            return 0.0
        intersection_size = len(tokens1 & tokens2)
        union_size = len(tokens1) + len(tokens2) - intersection_size
        if not union_size:
            return 0.0
        return intersection_size / union_size

    @staticmethod
    def _sha256_bytes(text: str) -> bytes:
        """Return compact 32-byte SHA-256 digest for text deduplication sets."""
        return hashlib.sha256(text.encode("utf-8")).digest()

    def compute_doc_similarity(self, doc1: SourceDocument, doc2: SourceDocument) -> float:
        """Compute Jaccard similarity score between two source documents based on token overlap."""
        tokens1 = self._extract_tokens(doc1.content)
        tokens2 = self._extract_tokens(doc2.content)
        return self._jaccard_similarity(tokens1, tokens2)

    def prune_near_duplicates(
        self,
        documents: Sequence[SourceDocument],
        max_similarity: float | None = None,
    ) -> list[SourceDocument]:
        """Prune near-duplicate documents exceeding the pairwise similarity threshold."""
        threshold = (
            _validate_similarity_threshold(max_similarity)
            if max_similarity is not None
            else self.max_doc_similarity
        )
        if not documents:
            return []

        retained: list[SourceDocument] = []
        retained_tokens: list[frozenset[str]] = []

        for doc in documents:
            doc_tokens = self._extract_tokens(doc.content)
            doc_len = len(doc_tokens)
            is_duplicate = False

            for existing, existing_tokens in zip(retained, retained_tokens, strict=True):
                if threshold > 0:
                    existing_len = len(existing_tokens)
                    if not doc_len or not existing_len:
                        continue
                    smaller = min(doc_len, existing_len)
                    larger = max(doc_len, existing_len)
                    if smaller / larger < threshold:
                        continue
                sim = self._jaccard_similarity(doc_tokens, existing_tokens)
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
                retained_tokens.append(doc_tokens)

        return retained

    def deduplicate_paragraphs(
        self,
        document: SourceDocument,
    ) -> SourceDocument:
        """Deduplicate repeated paragraphs within a single document while preserving structure."""
        normalized = _normalize_text(document.content)
        paragraphs = [p.strip() for p in _PARAGRAPH_SPLIT_RE.split(normalized) if p.strip()]
        if not paragraphs:
            return document

        seen_exact: set[bytes] = set()
        seen_fuzzy: set[bytes] = set()
        kept_paragraphs: list[str] = []

        for p in paragraphs:
            words = p.split()
            p_exact = p.strip()
            exact_digest = self._sha256_bytes(p_exact)

            if len(words) < self.min_paragraph_words:
                # Exempt short structural elements (< 4 words) unless exact 100% duplicate
                if exact_digest in seen_exact:
                    continue
                seen_exact.add(exact_digest)
                kept_paragraphs.append(p)
            else:
                # Normal paragraph (>= 4 words): fuzzy normalized comparison & exact check
                p_norm = _NON_WORD_RE.sub(" ", p_exact.lower()).strip()
                if not p_norm:
                    # Punctuation/symbol/emoji-only paragraphs share empty p_norm; match exactly
                    if exact_digest in seen_exact:
                        continue
                    seen_exact.add(exact_digest)
                    kept_paragraphs.append(p)
                    continue

                fuzzy_digest = self._sha256_bytes(p_norm)

                if exact_digest in seen_exact or fuzzy_digest in seen_fuzzy:
                    continue

                seen_exact.add(exact_digest)
                seen_fuzzy.add(fuzzy_digest)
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
        seen_exact: set[bytes] = set()
        seen_fuzzy: set[bytes] = set()
        result_docs: list[SourceDocument] = []

        for doc in documents:
            normalized = _normalize_text(doc.content)
            paragraphs = [p.strip() for p in _PARAGRAPH_SPLIT_RE.split(normalized) if p.strip()]
            kept_paragraphs: list[str] = []

            for p in paragraphs:
                words = p.split()
                p_exact = p.strip()
                exact_digest = self._sha256_bytes(p_exact)

                if len(words) < self.min_paragraph_words:
                    if exact_digest in seen_exact:
                        continue
                    seen_exact.add(exact_digest)
                    kept_paragraphs.append(p)
                else:
                    p_norm = _NON_WORD_RE.sub(" ", p_exact.lower()).strip()
                    if not p_norm:
                        if exact_digest in seen_exact:
                            continue
                        seen_exact.add(exact_digest)
                        kept_paragraphs.append(p)
                        continue

                    fuzzy_digest = self._sha256_bytes(p_norm)

                    if exact_digest in seen_exact or fuzzy_digest in seen_fuzzy:
                        continue

                    seen_exact.add(exact_digest)
                    seen_fuzzy.add(fuzzy_digest)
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

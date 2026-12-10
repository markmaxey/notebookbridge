"""Source Pruning and Automatic Bundle Compaction Engine."""

import math
import re
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime
from urllib.parse import urlparse

from notebooklm.domain.exceptions import ValidationError
from notebooklm.domain.models import ConsolidatedSource, SourceDocument
from notebooklm.services.consolidation import ConsolidationMode, ConsolidationService

DEFAULT_STOP_WORDS: set[str] = {
    "a",
    "about",
    "above",
    "after",
    "again",
    "against",
    "all",
    "am",
    "an",
    "and",
    "any",
    "are",
    "as",
    "at",
    "be",
    "because",
    "been",
    "before",
    "being",
    "below",
    "between",
    "both",
    "but",
    "by",
    "can",
    "did",
    "do",
    "does",
    "doing",
    "down",
    "during",
    "each",
    "few",
    "for",
    "from",
    "further",
    "had",
    "has",
    "have",
    "having",
    "he",
    "her",
    "here",
    "hers",
    "herself",
    "him",
    "himself",
    "his",
    "how",
    "i",
    "if",
    "in",
    "into",
    "is",
    "it",
    "its",
    "itself",
    "just",
    "me",
    "more",
    "most",
    "my",
    "myself",
    "no",
    "nor",
    "not",
    "of",
    "off",
    "on",
    "once",
    "only",
    "or",
    "other",
    "our",
    "ours",
    "ourselves",
    "out",
    "over",
    "own",
    "same",
    "she",
    "should",
    "so",
    "some",
    "such",
    "than",
    "that",
    "the",
    "their",
    "theirs",
    "them",
    "themselves",
    "then",
    "there",
    "these",
    "they",
    "this",
    "those",
    "through",
    "to",
    "too",
    "under",
    "until",
    "up",
    "very",
    "was",
    "we",
    "were",
    "what",
    "when",
    "where",
    "which",
    "while",
    "who",
    "whom",
    "why",
    "with",
    "you",
    "your",
    "yours",
    "yourself",
    "yourselves",
}

DEFAULT_BOILERPLATE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"all rights reserved", re.IGNORECASE),
    re.compile(r"cookie policy", re.IGNORECASE),
    re.compile(r"terms of (service|use)", re.IGNORECASE),
    re.compile(r"privacy policy", re.IGNORECASE),
    re.compile(r"subscribe to (our )?newsletter", re.IGNORECASE),
    re.compile(r"click here to", re.IGNORECASE),
    re.compile(r"copyright \d{4}", re.IGNORECASE),
    re.compile(r"share on (twitter|facebook|linkedin)", re.IGNORECASE),
]

TOKEN_PATTERN = re.compile(r"\b[a-zA-Z0-9_]+\b")


def parse_datetime(dt_val: datetime | str | None) -> datetime | None:
    """Parse string or datetime to UTC datetime."""
    if dt_val is None:
        return None
    if isinstance(dt_val, datetime):
        return dt_val.astimezone(UTC) if dt_val.tzinfo else dt_val.replace(tzinfo=UTC)
    if isinstance(dt_val, str):
        cleaned = dt_val.strip()
        if not cleaned:
            return None
        # Replace Z with +00:00 for fromisoformat compatibility
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(cleaned)
            return parsed.astimezone(UTC) if parsed.tzinfo else parsed.replace(tzinfo=UTC)
        except ValueError:
            return None
    return None


class SourcePruningEngine:
    """3-tier source document pruning engine with post-pruning bundle compaction.

    Tier 1: Metadata filtering (domain blacklists, date bounds, word count/boilerplate ratios).
    Tier 2: Pattern scrubbing (regex noise removal).
    Tier 3: Semantic relevance threshold filtering (TF-IDF cosine similarity).
    """

    def __init__(  # noqa: PLR0913
        self,
        domain_blacklist: Sequence[str] | set[str] | None = None,
        min_date: datetime | str | None = None,
        max_date: datetime | str | None = None,
        min_word_count: int | None = None,
        max_boilerplate_ratio: float | None = None,
        noise_patterns: Sequence[str | re.Pattern[str]] | None = None,
        min_relevance_score: float = 0.0,
        consolidation_service: ConsolidationService | None = None,
    ) -> None:
        if min_relevance_score < 0.0 or min_relevance_score > 1.0:
            msg = f"min_relevance_score must be between 0.0 and 1.0, got {min_relevance_score}"
            raise ValidationError(msg)

        if min_word_count is not None and min_word_count < 0:
            msg = f"min_word_count cannot be negative, got {min_word_count}"
            raise ValidationError(msg)

        if max_boilerplate_ratio is not None and (
            max_boilerplate_ratio < 0.0 or max_boilerplate_ratio > 1.0
        ):
            msg = f"max_boilerplate_ratio must be between 0.0 and 1.0, got {max_boilerplate_ratio}"
            raise ValidationError(msg)

        self.domain_blacklist: set[str] = {
            d.strip().lower() for d in (domain_blacklist or []) if d.strip()
        }
        self.min_date: datetime | None = parse_datetime(min_date)
        self.max_date: datetime | None = parse_datetime(max_date)
        self.min_word_count: int | None = min_word_count
        self.max_boilerplate_ratio: float | None = max_boilerplate_ratio

        compiled_patterns: list[re.Pattern[str]] = []
        if noise_patterns:
            for pat in noise_patterns:
                if isinstance(pat, str):
                    compiled_patterns.append(re.compile(pat, re.IGNORECASE))
                else:
                    compiled_patterns.append(pat)
        self.noise_patterns: list[re.Pattern[str]] = compiled_patterns

        self.min_relevance_score: float = min_relevance_score
        self.consolidation_service: ConsolidationService = (
            consolidation_service or ConsolidationService()
        )

    def calculate_boilerplate_ratio(self, content: str) -> float:
        """Calculate the ratio of boilerplate content matches in the document text."""
        if not content or not content.strip():
            return 0.0

        words = content.split()
        if not words:
            return 0.0

        matched_char_count = 0
        for pattern in DEFAULT_BOILERPLATE_PATTERNS:
            for match in pattern.finditer(content):
                matched_char_count += len(match.group(0))

        ratio = matched_char_count / len(content)
        return min(1.0, ratio)

    def is_domain_blacklisted(self, url: str) -> bool:
        """Check if URL host matches any blacklisted domain."""
        if not url or not self.domain_blacklist:
            return False

        parsed = urlparse(url if "://" in url else f"http://{url}")
        host = (parsed.netloc or parsed.path).lower()

        for blacklisted in self.domain_blacklist:
            if host == blacklisted or host.endswith(f".{blacklisted}"):
                return True
        return False

    def is_date_out_of_bounds(self, doc: SourceDocument) -> bool:
        """Check if document creation date falls outside [min_date, max_date]."""
        if self.min_date is None and self.max_date is None:
            return False

        doc_date_str = ""
        if doc.metadata:
            doc_date_str = doc.metadata.created_at or doc.metadata.date

        doc_dt = parse_datetime(doc_date_str)
        if doc_dt is None:
            # If date filtering is required but doc has no date, treat as out of bounds
            return True

        if self.min_date and doc_dt < self.min_date:
            return True
        return bool(self.max_date and doc_dt > self.max_date)

    def filter_by_metadata(self, documents: Sequence[SourceDocument]) -> list[SourceDocument]:
        """Tier 1: Filter out documents failing domain, date, word count, or boilerplate rules."""
        valid_docs: list[SourceDocument] = []
        for doc in documents:
            # Domain blacklist check
            doc_url = doc.url or (doc.metadata.source_url if doc.metadata else "")
            if self.is_domain_blacklisted(doc_url):
                continue

            # Date bounds check
            if self.is_date_out_of_bounds(doc):
                continue

            # Min word count check
            if self.min_word_count is not None and doc.word_count < self.min_word_count:
                continue

            # Max boilerplate ratio check
            if self.max_boilerplate_ratio is not None:
                b_ratio = self.calculate_boilerplate_ratio(doc.content)
                if b_ratio > self.max_boilerplate_ratio:
                    continue

            valid_docs.append(doc)
        return valid_docs

    def scrub_patterns(self, documents: Sequence[SourceDocument]) -> list[SourceDocument]:
        """Tier 2: Remove noise patterns from document content using regex."""
        if not self.noise_patterns:
            return list(documents)

        scrubbed_docs: list[SourceDocument] = []
        for doc in documents:
            content = doc.content
            for pattern in self.noise_patterns:
                content = pattern.sub("", content)

            # Clean up residual blank lines or excess whitespace
            lines = [line.rstrip() for line in content.splitlines()]
            cleaned_content = "\n".join(lines).strip()

            if self.min_word_count is not None:
                word_count = len(cleaned_content.split())
                if word_count < self.min_word_count:
                    continue

            new_doc = SourceDocument(
                id=doc.id,
                title=doc.title,
                content=cleaned_content,
                metadata=doc.metadata,
                url=doc.url,
            )
            scrubbed_docs.append(new_doc)

        return scrubbed_docs

    def compute_relevance_score(self, doc: SourceDocument, query: str) -> float:
        """Compute TF-IDF cosine similarity relevance score between query and document."""
        if not query or not query.strip():
            return 1.0

        query_tokens = [
            t.lower()
            for t in TOKEN_PATTERN.findall(query)
            if t.lower() not in DEFAULT_STOP_WORDS and len(t) > 1
        ]
        if not query_tokens:
            return 1.0

        doc_text = f"{doc.title} {doc.content}" if doc.title else doc.content
        doc_tokens = [
            t.lower()
            for t in TOKEN_PATTERN.findall(doc_text)
            if t.lower() not in DEFAULT_STOP_WORDS and len(t) > 1
        ]
        if not doc_tokens:
            return 0.0

        # Term frequencies
        query_tf = Counter(query_tokens)
        doc_tf = Counter(doc_tokens)

        # Vector dot product over query terms
        common_terms = set(query_tf.keys()) & set(doc_tf.keys())
        if not common_terms:
            return 0.0

        dot = sum(query_tf[t] * doc_tf[t] for t in common_terms)
        norm_q = math.sqrt(sum(v * v for v in query_tf.values()))
        norm_d = math.sqrt(sum(v * v for v in doc_tf.values()))

        if norm_q == 0.0 or norm_d == 0.0:
            return 0.0

        return dot / (norm_q * norm_d)

    def filter_by_relevance(
        self, documents: Sequence[SourceDocument], query: str = ""
    ) -> list[SourceDocument]:
        """Tier 3: Filter documents falling below min_relevance_score against target query."""
        if not query or not query.strip() or self.min_relevance_score <= 0.0:
            return list(documents)

        relevant_docs: list[SourceDocument] = []
        for doc in documents:
            score = self.compute_relevance_score(doc, query)
            if score >= self.min_relevance_score:
                relevant_docs.append(doc)
        return relevant_docs

    def prune(self, documents: Sequence[SourceDocument], query: str = "") -> list[SourceDocument]:
        """Execute complete 3-tier pruning pipeline: metadata -> pattern scrubbing -> relevance."""
        tier1_docs = self.filter_by_metadata(documents)
        tier2_docs = self.scrub_patterns(tier1_docs)
        return self.filter_by_relevance(tier2_docs, query=query)

    def prune_and_compact(  # noqa: PLR0913
        self,
        documents: Sequence[SourceDocument],
        notebook_name: str = "default",
        max_words: int | None = None,
        mode: ConsolidationMode = ConsolidationMode.FULL_SYNC,
        target_capacity: int = 50,
        query: str = "",
    ) -> list[ConsolidatedSource]:
        """Prune source documents and re-pack remaining items into ConsolidatedSource bundles."""
        pruned_docs = self.prune(documents, query=query)
        if not pruned_docs:
            return []
        return self.consolidation_service.consolidate(
            pruned_docs,
            notebook_name=notebook_name,
            max_words=max_words,
            mode=mode,
            target_capacity=target_capacity,
        )

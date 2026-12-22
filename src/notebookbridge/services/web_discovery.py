"""Web Resource Discovery Engine and interactive hyperlink checklist service."""

import logging
import math
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlparse

from notebookbridge.domain.models import SourceDocument
from notebookbridge.services.pruning_service import DEFAULT_STOP_WORDS

logger = logging.getLogger(__name__)


@dataclass
class WebCandidateResource:
    """Dataclass representing a candidate web resource discovered for ingested documents."""

    url: str
    title: str
    snippet: str = ""
    relevance_score: float = 0.0
    auto_approved: bool = False
    source: str = "web_search"


def _canonical_url_key(url: str) -> str:
    parsed_url = urlparse(url)
    if not (parsed_url.scheme and parsed_url.netloc):
        return url
    norm_path = parsed_url.path.rstrip("/") or "/"
    query = f"?{parsed_url.query}" if parsed_url.query else ""
    return f"{parsed_url.scheme.lower()}://{parsed_url.netloc.lower()}{norm_path}{query}"


def _extract_valid_url(item: object) -> tuple[dict[str, Any], str] | None:
    if not isinstance(item, dict):
        return None
    raw_url = item.get("url", "")
    if not isinstance(raw_url, str):
        return None
    url = raw_url.strip()
    return (item, url) if url else None


class WebResourceDiscoveryService:
    """Engine for discovering external web resources using search adapters."""

    def __init__(
        self,
        domain_blacklist: Sequence[str] | None = None,
        search_adapter: Callable[[str], list[dict[str, Any]]] | None = None,
    ) -> None:
        """Initialize discovery service with optional domain blacklist and search adapter."""
        self.domain_blacklist = [d.lower().strip() for d in (domain_blacklist or [])]
        self.search_adapter = search_adapter

    def extract_keywords(
        self,
        documents: Sequence[SourceDocument],
        top_n: int = 5,
    ) -> list[str]:
        """Extract core topic keywords from document bodies using term frequency analysis."""
        counter: Counter[str] = Counter()
        for doc in documents:
            combined_text = f"{doc.title} {doc.content}".lower()
            tokens = re.findall(r"\b[a-z]{3,}\b", combined_text)
            filtered_tokens = [t for t in tokens if t not in DEFAULT_STOP_WORDS]
            counter.update(filtered_tokens)

        return [word for word, _ in counter.most_common(top_n)]

    def compute_relevance(
        self,
        query_keywords: Sequence[str],
        candidate_text: str,
    ) -> float:
        """Compute relevance similarity score between candidate text and topic keywords."""
        if not query_keywords or not candidate_text.strip():
            return 0.0

        target_words = {w.lower() for w in query_keywords}
        candidate_tokens = set(re.findall(r"\b[a-z]{3,}\b", candidate_text.lower()))
        candidate_tokens_no_stops = candidate_tokens - DEFAULT_STOP_WORDS

        if not candidate_tokens_no_stops:
            return 0.0

        intersection = target_words & candidate_tokens_no_stops
        union = target_words | candidate_tokens_no_stops
        if not union:
            return 0.0

        jaccard = len(intersection) / len(target_words)
        return min(1.0, max(0.0, jaccard))

    def is_blacklisted(self, url: str) -> bool:
        """Check if target URL domain matches the domain blacklist."""
        if not self.domain_blacklist:
            return False

        parsed = urlparse(url)
        domain = (parsed.hostname or "").lower()
        if not domain:
            return False

        for blacklisted in self.domain_blacklist:
            if domain == blacklisted or domain.endswith(f".{blacklisted}"):
                return True

        return False

    def discover_candidates(
        self,
        documents: Sequence[SourceDocument],
        auto_approve_threshold: float = 0.85,
        min_relevance: float = 0.60,
        external_urls: Sequence[str] | None = None,
    ) -> list[WebCandidateResource]:
        """Query SERP search adapters and outgoing links to discover candidate web resources."""
        keywords = self.extract_keywords(documents, top_n=5)
        raw_candidates: list[dict[str, Any]] = []

        # 1. External URLs or outgoing links
        if external_urls:
            raw_candidates.extend(
                [
                    {
                        "url": url,
                        "title": f"External Link ({urlparse(url).netloc})",
                        "snippet": f"Resource linked from input sources: {url}",
                        "source": "outgoing_link",
                    }
                    for url in external_urls
                ]
            )

        # 2. Search adapter fallback
        if self.search_adapter and keywords:
            query = " ".join(keywords)
            try:
                results = self.search_adapter(query)
                if results:
                    raw_candidates.extend(results)
            except Exception as err:  # noqa: BLE001
                logger.warning("Web search adapter failed; falling back to links: %s", err)

        candidates: list[WebCandidateResource] = []
        seen_urls: set[str] = set()

        for raw_item in raw_candidates:
            extracted = _extract_valid_url(raw_item)
            if extracted is None:
                continue
            item, url = extracted
            canonical_key = _canonical_url_key(url)
            if canonical_key in seen_urls or self.is_blacklisted(url):
                continue

            seen_urls.add(canonical_key)
            title = item.get("title", url)
            snippet = item.get("snippet", "")
            source = item.get("source", "web_search")

            # Check if pre-computed relevance or compute it
            raw_score = item.get("relevance_score")
            if (
                "relevance_score" in item
                and not isinstance(raw_score, bool)
                and isinstance(raw_score, float | int)
            ):
                rel_score = float(raw_score)
            else:
                combined_candidate_text = f"{title} {snippet}"
                rel_score = self.compute_relevance(keywords, combined_candidate_text)

            if not math.isfinite(rel_score) or rel_score < min_relevance:
                continue

            auto_approved = rel_score >= auto_approve_threshold
            candidates.append(
                WebCandidateResource(
                    url=url,
                    title=title,
                    snippet=snippet,
                    relevance_score=rel_score,
                    auto_approved=auto_approved,
                    source=source,
                )
            )

        return candidates

    def filter_auto_approved(
        self,
        candidates: Sequence[WebCandidateResource],
        threshold: float = 0.85,
    ) -> list[WebCandidateResource]:
        """Return candidate resources exceeding the specified auto-approval threshold."""
        return [c for c in candidates if c.relevance_score >= threshold or c.auto_approved]

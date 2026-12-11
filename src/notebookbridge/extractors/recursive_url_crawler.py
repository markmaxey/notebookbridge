"""Recursive document URL link scraper with loop protection and depth controls."""

import logging
import re
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass, field
from http import HTTPStatus
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

import httpx
from bs4 import BeautifulSoup

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.services.policy import EthicalCrawlingPolicy

logger = logging.getLogger(__name__)


@dataclass
class _CrawlState:
    visited: set[str] = field(default_factory=set)
    domain_counts: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    queue: deque[tuple[str, int]] = field(default_factory=deque)
    results: list[SourceDocument] = field(default_factory=list)


def _normalize_path(path: str) -> str:
    """Normalize URL path component."""
    if not path:
        return "/"
    if len(path) > 1 and path.endswith("/"):
        return path.rstrip("/")
    return path


def _normalize_query(query: str) -> str:
    """Normalize query parameters by sorting keys and values."""
    if not query:
        return ""
    query_pairs = parse_qsl(query, keep_blank_values=True)
    query_pairs.sort()
    return urlencode(query_pairs)


def canonicalize_url(url: str, base_url: str = "") -> str:
    """Normalize and canonicalize a URL string.

    Resolves relative URLs against base_url, removes fragments, lowercases scheme/host,
    strips default ports (80 for HTTP, 443 for HTTPS), sorts query parameters,
    and normalizes empty or trailing slash paths.

    Args:
        url: Target URL to canonicalize.
        base_url: Optional base URL for relative resolution.

    Returns:
        Canonicalized URL string, or empty string if URL is invalid.
    """
    if not url or not url.strip():
        return ""

    raw_url = url.strip()
    if base_url:
        raw_url = urljoin(base_url, raw_url)

    try:
        parsed = urlparse(raw_url)
    except (ValueError, TypeError):
        return ""

    scheme = parsed.scheme.lower()
    if scheme not in ("http", "https"):
        return ""

    netloc = parsed.netloc.lower()
    if not netloc:
        return ""

    if scheme == "http" and netloc.endswith(":80"):
        netloc = netloc[:-3]
    elif scheme == "https" and netloc.endswith(":443"):
        netloc = netloc[:-4]

    path = _normalize_path(parsed.path)
    query = _normalize_query(parsed.query)

    return urlunparse((scheme, netloc, path, parsed.params, query, ""))


def extract_anchor_links(content: str, base_url: str = "") -> list[str]:
    """Extract embedded anchor links from HTML or Markdown document content.

    Args:
        content: HTML or Markdown document content string.
        base_url: Base URL to resolve relative links against.

    Returns:
        List of unique canonicalized URL strings.
    """
    if not content or not content.strip():
        return []

    discovered: list[str] = []
    seen: set[str] = set()

    def _add_url(raw_href: str) -> None:
        if not raw_href or raw_href.startswith(("#", "javascript:")):
            return
        canon = canonicalize_url(raw_href, base_url)
        if canon and canon not in seen:
            seen.add(canon)
            discovered.append(canon)

    if "<" in content and ">" in content:
        try:
            soup = BeautifulSoup(content, "html.parser")
            for tag in soup.find_all("a", href=True):
                href_attr = tag.get("href")
                if isinstance(href_attr, str):
                    _add_url(href_attr)
        except (ValueError, TypeError):
            logger.debug("Failed to parse HTML for anchor link extraction.")

    md_matches = re.findall(r"\[[^\]]*\]\(([^)\s]+)\)", content)
    for match_url in md_matches:
        _add_url(match_url)

    return discovered


def _extract_title(content: str, default: str = "") -> str:
    """Extract document title from HTML content if present."""
    if "<title>" in content.lower():
        try:
            soup = BeautifulSoup(content, "html.parser")
            if soup.title and soup.title.string:
                return soup.title.string.strip()
        except (ValueError, TypeError):
            logger.debug("Failed to parse title from HTML.")
    return default


class RecursiveUrlCrawler:
    """Recursive web document scraper enforcing depth and per-domain page limits."""

    def __init__(
        self,
        max_pages_per_domain: int = 10,
        max_depth: int = 2,
        fetcher: Callable[[str], SourceDocument | str | None] | None = None,
        policy: EthicalCrawlingPolicy | None = None,
    ) -> None:
        if max_pages_per_domain < 1:
            msg = f"max_pages_per_domain must be at least 1, got {max_pages_per_domain}"
            raise ValidationError(msg)
        if max_depth < 0:
            msg = f"max_depth must be non-negative, got {max_depth}"
            raise ValidationError(msg)

        self.max_pages_per_domain = max_pages_per_domain
        self.max_depth = max_depth
        self.fetcher = fetcher or self._default_fetcher
        self.policy = policy or EthicalCrawlingPolicy()

    def _default_fetcher(self, url: str) -> SourceDocument | None:
        """Default HTTP fetcher using httpx."""
        try:
            headers = self.policy.get_headers()
            response = httpx.get(url, headers=headers, follow_redirects=True, timeout=10.0)
            if response.status_code != HTTPStatus.OK:
                return None
            content = response.text
            title = _extract_title(content, default=url)
            meta = ContextMetadata(source_url=url, title=title)
            return SourceDocument(url=url, title=title, content=content, metadata=meta)
        except (httpx.HTTPError, OSError):
            logger.warning("Failed to fetch URL %r", url)
            return None

    def _fetch_and_wrap(self, url: str) -> SourceDocument | None:
        """Execute fetcher and wrap string response as SourceDocument if needed."""
        try:
            fetch_res = self.fetcher(url)
            if fetch_res is None:
                return None
            if isinstance(fetch_res, SourceDocument):
                return fetch_res
            if isinstance(fetch_res, str):
                title = _extract_title(fetch_res, default=url)
                meta = ContextMetadata(source_url=url, title=title)
                return SourceDocument(url=url, title=title, content=fetch_res, metadata=meta)
        except (ValidationError, OSError, ValueError, TypeError) as exc:
            logger.warning("Error fetching URL %r: %s", url, exc)
            return None
        return None

    def _enqueue_links(
        self,
        doc: SourceDocument,
        current_url: str,
        current_depth: int,
        state: _CrawlState,
    ) -> None:
        """Extract and enqueue discovered links within depth and domain limits."""
        if current_depth >= self.max_depth:
            return

        links = extract_anchor_links(doc.content, base_url=current_url)
        for link in links:
            if link not in state.visited:
                link_domain = urlparse(link).netloc
                if state.domain_counts[link_domain] < self.max_pages_per_domain:
                    state.visited.add(link)
                    state.queue.append((link, current_depth + 1))

    def crawl(self, seed_url: str | list[str]) -> list[SourceDocument]:
        """Recursively crawl document URLs starting from seed URL(s).

        Args:
            seed_url: Seed URL string or list of seed URL strings.

        Returns:
            List of extracted SourceDocument objects.

        Raises:
            ValidationError: If no valid seed URL is provided.
        """
        seeds = [seed_url] if isinstance(seed_url, str) else list(seed_url)
        valid_seeds: list[str] = []
        for seed in seeds:
            canon = canonicalize_url(seed)
            if canon and self.policy.can_fetch(canon):
                valid_seeds.append(canon)

        if not valid_seeds:
            msg = f"No valid HTTP/HTTPS seed URLs provided: {seed_url!r}"
            raise ValidationError(msg)

        state = _CrawlState()
        for canon_seed in valid_seeds:
            state.visited.add(canon_seed)
            state.queue.append((canon_seed, 0))

        while state.queue:
            current_url, current_depth = state.queue.popleft()
            domain = urlparse(current_url).netloc

            if state.domain_counts[domain] >= self.max_pages_per_domain:
                continue

            doc = self._fetch_and_wrap(current_url)
            if doc is None:
                continue

            state.domain_counts[domain] += 1
            state.results.append(doc)
            self._enqueue_links(doc, current_url, current_depth, state)

        return state.results

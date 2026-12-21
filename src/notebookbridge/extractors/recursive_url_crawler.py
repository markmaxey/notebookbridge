"""Recursive document URL link scraper with loop protection and depth controls."""

import logging
import re
import socket
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import Literal, Protocol
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse

import httpx
from bs4 import BeautifulSoup

from notebookbridge.domain.exceptions import NetworkError, ValidationError
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.services.policy import EthicalCrawlingPolicy

logger = logging.getLogger(__name__)


class SupportsIsSet(Protocol):
    """Protocol for cancellation events exposing an ``is_set()`` method."""

    def is_set(self) -> bool:
        """Return True when cancellation has been requested."""
        ...


CrawlFailureReason = Literal["dns", "http_status", "robots_disallowed", "timeout", "transport"]


@dataclass(frozen=True)
class CrawlErrorRecord:
    """Structured failure record for a single URL during crawling."""

    url: str
    status_code: int | None
    reason: CrawlFailureReason
    message: str


@dataclass(frozen=True)
class CrawlOutcome:
    """Structured outcome returned by :meth:`RecursiveUrlCrawler.crawl_with_report`."""

    documents: list[SourceDocument]
    failures: list[CrawlErrorRecord]
    cancelled: bool = False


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
    try:
        if base_url:
            raw_url = urljoin(base_url, raw_url)
        parsed = urlparse(raw_url)
        _ = parsed.port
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
        cleaned_href = raw_href.strip()
        if (
            not cleaned_href
            or cleaned_href.startswith("#")
            or cleaned_href.lower().startswith("javascript:")
        ):
            return
        canon = canonicalize_url(cleaned_href, base_url)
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
        doc, _ = self._default_fetch_with_error(url)
        return doc

    def _classify_transport_error(self, url: str, exc: BaseException) -> CrawlErrorRecord:
        """Classify an httpx/socket exception into a structured CrawlErrorRecord."""
        if isinstance(exc, httpx.TimeoutException):
            return CrawlErrorRecord(
                url=url,
                status_code=None,
                reason="timeout",
                message=f"Timed out fetching {url}: {exc}",
            )
        msg_lower = str(exc).lower()
        dns_markers = (
            "name or service not known",
            "nodename nor servname",
            "temporary failure in name resolution",
            "getaddrinfo",
            "dns",
            "resolve",
        )
        is_dns = isinstance(exc.__cause__, socket.gaierror) or any(
            marker in msg_lower for marker in dns_markers
        )
        if isinstance(exc, httpx.ConnectError) and is_dns:
            return CrawlErrorRecord(
                url=url,
                status_code=None,
                reason="dns",
                message=f"Could not resolve host for {url}: {exc}",
            )
        return CrawlErrorRecord(
            url=url,
            status_code=None,
            reason="transport",
            message=f"Network transport error fetching {url}: {exc}",
        )

    def _default_fetch_with_error(
        self, url: str
    ) -> tuple[SourceDocument | None, CrawlErrorRecord | None]:
        """Default HTTP fetcher returning both optional SourceDocument and CrawlErrorRecord."""
        try:
            headers = self.policy.get_headers()
            response = httpx.get(url, headers=headers, follow_redirects=True, timeout=10.0)
            if response.status_code != HTTPStatus.OK:
                return None, CrawlErrorRecord(
                    url=url,
                    status_code=response.status_code,
                    reason="http_status",
                    message=f"HTTP {response.status_code} while fetching {url}",
                )
            content = response.text
            title = _extract_title(content, default=url)
            meta = ContextMetadata(source_url=url, title=title)
            return SourceDocument(url=url, title=title, content=content, metadata=meta), None
        except (httpx.HTTPError, OSError) as exc:
            logger.warning("Failed to fetch URL %r: %s", url, exc)
            return None, self._classify_transport_error(url, exc)

    def _fetch_with_error(self, url: str) -> tuple[SourceDocument | None, CrawlErrorRecord | None]:
        """Execute configured fetcher and capture structured errors when available."""
        if self.fetcher == self._default_fetcher:
            return self._default_fetch_with_error(url)
        doc: SourceDocument | None = None
        err: CrawlErrorRecord | None = None
        try:
            fetch_res = self.fetcher(url)
            if isinstance(fetch_res, SourceDocument):
                doc = fetch_res
            elif isinstance(fetch_res, str):
                title = _extract_title(fetch_res, default=url)
                meta = ContextMetadata(source_url=url, title=title)
                doc = SourceDocument(url=url, title=title, content=fetch_res, metadata=meta)
            else:
                reason_msg = (
                    f"No document returned while fetching {url}"
                    if fetch_res is None
                    else f"Unsupported fetcher response for {url}"
                )
                err = CrawlErrorRecord(
                    url=url,
                    status_code=None,
                    reason="transport",
                    message=reason_msg,
                )
        except (httpx.HTTPError, OSError) as exc:
            logger.warning("Network error fetching URL %r: %s", url, exc)
            err = self._classify_transport_error(url, exc)
        except (ValidationError, ValueError, TypeError) as exc:
            logger.warning("Error fetching URL %r: %s", url, exc)
            err = CrawlErrorRecord(
                url=url,
                status_code=None,
                reason="transport",
                message=f"Error fetching {url}: {exc}",
            )
        return doc, err

    def _fetch_and_wrap(self, url: str) -> SourceDocument | None:
        """Execute fetcher and wrap string response as SourceDocument if needed."""
        doc, _ = self._fetch_with_error(url)
        return doc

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
            if canon_seed in state.visited:
                continue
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

    def crawl_with_report(  # noqa: C901, PLR0912
        self,
        seed_url: str | list[str],
        *,
        cancel_event: SupportsIsSet | None = None,
        progress_callback: Callable[[int, str], None] | None = None,
        raise_on_empty_failure: bool = False,
    ) -> CrawlOutcome:
        """Recursively crawl URLs returning documents, structured failures, and cancel status."""
        seeds = [seed_url] if isinstance(seed_url, str) else list(seed_url)
        valid_seeds: list[str] = []
        failures: list[CrawlErrorRecord] = []

        for seed in seeds:
            canon = canonicalize_url(seed)
            if not canon:
                continue
            if not self.policy.can_fetch(canon):
                failures.append(
                    CrawlErrorRecord(
                        url=canon,
                        status_code=None,
                        reason="robots_disallowed",
                        message=f"Blocked by site's robots.txt policy: {canon}",
                    )
                )
                continue
            valid_seeds.append(canon)

        if not valid_seeds and not failures:
            msg = f"No valid HTTP/HTTPS seed URLs provided: {seed_url!r}"
            raise ValidationError(msg)

        state = _CrawlState()
        for canon_seed in valid_seeds:
            if canon_seed in state.visited:
                continue
            state.visited.add(canon_seed)
            state.queue.append((canon_seed, 0))

        cancelled = False
        while state.queue:
            if cancel_event is not None and cancel_event.is_set():
                cancelled = True
                break

            current_url, current_depth = state.queue.popleft()
            domain = urlparse(current_url).netloc

            if state.domain_counts[domain] >= self.max_pages_per_domain:
                continue

            if not self.policy.can_fetch(current_url):
                failures.append(
                    CrawlErrorRecord(
                        url=current_url,
                        status_code=None,
                        reason="robots_disallowed",
                        message=f"Blocked by site's robots.txt policy: {current_url}",
                    )
                )
                continue

            doc, err = self._fetch_with_error(current_url)
            if err is not None:
                failures.append(err)
            if doc is None:
                continue

            state.domain_counts[domain] += 1
            state.results.append(doc)
            if progress_callback is not None:
                progress_callback(len(state.results), current_url)
            if cancel_event is not None and cancel_event.is_set():
                cancelled = True
                break
            self._enqueue_links(doc, current_url, current_depth, state)

        if raise_on_empty_failure and not state.results and not cancelled and failures:
            first_failure = failures[0]
            if all(f.reason == "robots_disallowed" for f in failures):
                raise ValidationError(first_failure.message)
            raise NetworkError(first_failure.message)

        return CrawlOutcome(documents=state.results, failures=failures, cancelled=cancelled)

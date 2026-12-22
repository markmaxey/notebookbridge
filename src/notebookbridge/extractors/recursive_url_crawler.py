"""Recursive document URL link scraper with loop protection and depth controls."""

import ipaddress
import logging
import posixpath
import re
import socket
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import Literal, Protocol
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlsplit, urlunparse

import httpx
from bs4 import BeautifulSoup

from notebookbridge.domain.exceptions import NetworkError, ValidationError
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.services.policy import EthicalCrawlingPolicy

logger = logging.getLogger(__name__)

_ASCII_SPACE = 0x20
_ASCII_DEL = 0x7F
_MAX_REDIRECTS = 10
_REDIRECT_STATUS_CODES = frozenset({301, 302, 303, 307, 308})
_BLOCKED_HOSTNAMES = frozenset({"localhost", "metadata.google.internal"})
_ALLOWED_TEXT_APPLICATION_TYPES = frozenset(
    {
        "application/xhtml+xml",
        "application/json",
        "application/xml",
    }
)


def _is_text_content_type(content_type: str | None) -> bool:
    """Return True when Content-Type is missing/empty or represents a textual payload."""
    if not content_type or not content_type.strip():
        return True
    media_type = content_type.split(";", 1)[0].strip().lower()
    if not media_type:
        return True
    return (
        media_type.startswith("text/")
        or media_type in _ALLOWED_TEXT_APPLICATION_TYPES
        or media_type.endswith(("+xml", "+json"))
    )


def _has_control_chars(value: str) -> bool:
    return any(ord(ch) < _ASCII_SPACE or ord(ch) == _ASCII_DEL for ch in value)


def _is_disallowed_ip(ip: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped
    return (
        ip.is_loopback
        or ip.is_link_local
        or ip.is_unspecified
        or ip.is_private
        or ip.is_multicast
        or ip.is_reserved
    )


_MAX_IPV4_PARTS = 4
_MAX_IPV4_OCTET = 255
_HEX_PREFIX_LEN = 2
_HEX_DIGITS = frozenset("0123456789abcdefABCDEF")
_OCTAL_DIGITS = frozenset("01234567")


def _parse_ipv4_part(part: str) -> int | None:
    result: int | None = None
    if part.startswith(("0x", "0X")):
        if len(part) > _HEX_PREFIX_LEN and all(ch in _HEX_DIGITS for ch in part[2:]):
            result = int(part, 16)
    elif part.startswith("0") and len(part) > 1:
        if all(ch in _OCTAL_DIGITS for ch in part[1:]):
            result = int(part, 8)
    elif part.isdigit():
        result = int(part, 10)
    return result


def _parse_ipv4_noncanonical(host: str) -> ipaddress.IPv4Address | None:
    """Parse POSIX inet_aton-style IPv4 literals (decimal, hex, octal, 1-4 parts)."""
    parts = host.split(".")
    if not 1 <= len(parts) <= _MAX_IPV4_PARTS:
        return None
    parsed = [_parse_ipv4_part(part) for part in parts]
    if any(v is None for v in parsed):
        return None
    values = [v for v in parsed if v is not None]
    if any(v < 0 or v > _MAX_IPV4_OCTET for v in values[:-1]):
        return None
    shifts = (32, 24, 16, 8)
    last_max = (1 << shifts[len(values) - 1]) - 1
    if values[-1] < 0 or values[-1] > last_max:
        return None
    addr = values[-1]
    for idx, val in enumerate(values[:-1]):
        addr |= val << (24 - 8 * idx)
    return ipaddress.IPv4Address(addr)


def _parse_ip_literal(host: str) -> ipaddress.IPv4Address | ipaddress.IPv6Address | None:
    """Parse standard IPv4/IPv6 or non-canonical POSIX IPv4 host literals."""
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return _parse_ipv4_noncanonical(host)


def _validate_crawl_url(url: str, *, allow_local: bool = False) -> str | None:
    """Return an error message if a crawl target URL is unsafe or an SSRF target, else None."""
    if not url or _has_control_chars(url):
        return "Invalid crawl URL: empty or contains control characters"
    try:
        parsed = urlsplit(url)
    except ValueError:
        return "Invalid crawl URL: malformed"
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        return f"Disallowed crawl URL scheme or missing host: {parsed.scheme!r}"
    if allow_local:
        return None
    host = parsed.hostname.lower().rstrip(".")
    error: str | None = None
    if host in _BLOCKED_HOSTNAMES or host.endswith(".localhost"):
        error = f"Disallowed crawl target host: {host!r}"
    else:
        ip = _parse_ip_literal(host)
        if ip is not None and _is_disallowed_ip(ip):
            error = f"Disallowed crawl target IP: {host!r}"
    return error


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


def _response_error(url: str, response: httpx.Response | None) -> CrawlErrorRecord | None:
    """Return a structured error if the HTTP response status or Content-Type is unacceptable."""
    if response is None or response.status_code != HTTPStatus.OK:
        code = response.status_code if response is not None else None
        return CrawlErrorRecord(
            url=url,
            status_code=code,
            reason="http_status",
            message=f"HTTP {code} while fetching {url}",
        )
    content_type = response.headers.get("content-type", "")
    if not _is_text_content_type(content_type):
        return CrawlErrorRecord(
            url=url,
            status_code=response.status_code,
            reason="transport",
            message=f"Skipped non-text Content-Type {content_type!r} while fetching {url}",
        )
    return None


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
    """Normalize URL path component including dot-segments and trailing slashes."""
    if not path:
        return "/"
    normalized = posixpath.normpath(path)
    if normalized == ".":
        return "/"
    if not normalized.startswith("/"):
        normalized = f"/{normalized}"
    if normalized.startswith("//"):
        normalized = "/" + normalized.lstrip("/")
    if len(normalized) > 1 and normalized.endswith("/"):
        return normalized.rstrip("/")
    return normalized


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
    if _has_control_chars(raw_url) or (base_url and _has_control_chars(base_url)):
        return ""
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

    netloc = parsed.netloc.rsplit("@", 1)[-1].lower()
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
    if re.search(r"<title(?:\s|>)", content, re.IGNORECASE):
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
        *,
        allow_local: bool = False,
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
        self.allow_local = allow_local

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
        """Default HTTP fetcher with SSRF validation and safe redirect handling."""
        ssrf_err = _validate_crawl_url(url, allow_local=self.allow_local)
        if ssrf_err is not None:
            return None, CrawlErrorRecord(
                url=url,
                status_code=None,
                reason="transport",
                message=ssrf_err,
            )

        current_url = url
        try:
            headers = self.policy.get_headers()
            response: httpx.Response | None = None
            for _ in range(_MAX_REDIRECTS + 1):
                response = httpx.get(
                    current_url,
                    headers=headers,
                    follow_redirects=False,
                    timeout=10.0,
                )
                if response.status_code not in _REDIRECT_STATUS_CODES:
                    break
                location = response.headers.get("location", "")
                if not location:
                    break
                next_url = canonicalize_url(location, current_url)
                redirect_err = (
                    f"Blocked unsafe redirect target: {location!r}"
                    if not next_url
                    else _validate_crawl_url(next_url, allow_local=self.allow_local)
                )
                if redirect_err is not None:
                    return None, CrawlErrorRecord(
                        url=url,
                        status_code=response.status_code,
                        reason="transport",
                        message=redirect_err,
                    )
                current_url = next_url
            else:
                return None, CrawlErrorRecord(
                    url=url,
                    status_code=response.status_code if response is not None else None,
                    reason="transport",
                    message=f"Exceeded maximum redirects ({_MAX_REDIRECTS}) while fetching {url}",
                )

            resp_err = _response_error(url, response)
            if resp_err is not None or response is None:
                return None, resp_err
            content = response.text
            title = _extract_title(content, default=current_url)
            meta = ContextMetadata(source_url=current_url, title=title)
            return SourceDocument(
                url=current_url,
                title=title,
                content=content,
                metadata=meta,
            ), None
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

            if not self.policy.can_fetch(current_url):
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

"""DOM cleaner and RSS feed discovery using Trafilatura and BeautifulSoup."""

from urllib.parse import urljoin, urlsplit

import trafilatura
from bs4 import BeautifulSoup

_UNSAFE_HTML_TAGS = (
    "script",
    "style",
    "noscript",
    "svg",
    "math",
    "iframe",
    "object",
    "embed",
    "template",
)
_ALLOWED_FEED_SCHEMES = frozenset({"http", "https"})
_ASCII_SPACE = 0x20
_ASCII_DEL = 0x7F


def clean_html_to_markdown(raw_html: str, url: str = "") -> str:
    """Extract clean main content text from raw HTML payload formatted as markdown.

    Args:
        raw_html: The raw HTML content string.
        url: Optional canonical or fetch URL for link resolution.

    Returns:
        Cleaned markdown string, or empty string if extraction fails.
    """
    if not raw_html or not raw_html.strip():
        return ""

    extracted = trafilatura.extract(
        raw_html,
        url=url or None,
        output_format="markdown",
        include_links=True,
        include_images=True,
    )
    if extracted and extracted.strip():
        return extracted

    soup = BeautifulSoup(raw_html, "html.parser")
    for tag in soup(list(_UNSAFE_HTML_TAGS)):
        tag.decompose()
    fallback_text = soup.get_text(separator="\n", strip=True)
    lines = [line.strip() for line in fallback_text.splitlines() if line.strip()]
    return "\n".join(lines)


def _has_control_chars(value: str) -> bool:
    return any(ord(ch) < _ASCII_SPACE or ord(ch) == _ASCII_DEL for ch in value)


def _resolve_feed_url(base_url: str, href: str) -> str | None:
    """Resolve feed href against base_url, rejecting unsafe schemes and control chars."""
    result: str | None = None
    if href and not _has_control_chars(href) and (not base_url or not _has_control_chars(base_url)):
        try:
            candidate = urljoin(base_url, href) if base_url else href
            scheme = urlsplit(candidate).scheme.lower()
        except ValueError:
            return None
        if base_url:
            if scheme in _ALLOWED_FEED_SCHEMES:
                result = candidate
        elif not scheme or scheme in _ALLOWED_FEED_SCHEMES:
            result = candidate
    return result


def discover_rss_feeds(raw_html: str, base_url: str = "") -> list[str]:
    """Scan raw HTML head/DOM for RSS and Atom feed URLs.

    Args:
        raw_html: The raw HTML content string.
        base_url: Base URL to resolve relative feed hrefs against.

    Returns:
        List of absolute feed URLs discovered in the HTML document.
    """
    if not raw_html or not raw_html.strip():
        return []

    soup = BeautifulSoup(raw_html, "html.parser")
    feed_urls: list[str] = []

    feed_types = {
        "application/rss+xml",
        "application/atom+xml",
        "application/rdf+xml",
        "application/feed+json",
        "text/xml",
        "application/xml",
    }

    for link in soup.find_all("link"):
        rel_val = link.get("rel")
        if isinstance(rel_val, list):
            rel_str = " ".join(str(item) for item in rel_val).lower()
        elif isinstance(rel_val, str):
            rel_str = rel_val.lower()
        else:
            rel_str = ""

        if "alternate" not in rel_str:
            continue

        type_val = link.get("type")
        link_type = type_val.split(";", 1)[0].lower().strip() if isinstance(type_val, str) else ""

        href_val = link.get("href")
        href = href_val.strip() if isinstance(href_val, str) else ""

        if not href:
            continue

        if link_type in feed_types or "rss" in link_type or "atom" in link_type:
            full_url = _resolve_feed_url(base_url, href)
            if full_url and full_url not in feed_urls:
                feed_urls.append(full_url)

    return feed_urls

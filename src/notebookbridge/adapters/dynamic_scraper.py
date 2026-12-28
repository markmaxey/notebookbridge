"""Dynamic web scraper adapter using Playwright and ethical crawl policy."""

import contextlib
import hashlib
import ipaddress
import math
import threading
import time
from collections.abc import Callable
from types import TracebackType
from typing import Any, Self
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.extractors.html_cleaner import clean_html_to_markdown, discover_rss_feeds
from notebookbridge.services.browser_runtime import build_default_launch_args
from notebookbridge.services.policy import EthicalCrawlingPolicy

_ASCII_SPACE = 32
_ASCII_DEL = 127


class DynamicWebScraper:
    """Headless web scraper for dynamic pages with ethical crawl policy enforcement."""

    def __init__(
        self,
        policy: EthicalCrawlingPolicy | None = None,
        page_factory: Callable[[], Any] | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
        waiter: Callable[[float], Any] | None = None,
    ) -> None:
        self.policy = policy or EthicalCrawlingPolicy()
        self.page_factory = page_factory
        self._clock = clock
        self._waiter: Callable[[float], Any] = (
            waiter if waiter is not None else threading.Event().wait
        )
        self._last_request_by_domain: dict[str, float] = {}
        self._page: Any = None
        self._browser: Any = None
        self._playwright: Any = None

    def _apply_crawl_delay(self, url: str) -> None:
        domain = (urlsplit(url).hostname or "").lower().rstrip(".")
        raw_delay = self.policy.get_crawl_delay(url)
        delay = (
            float(raw_delay)
            if not isinstance(raw_delay, bool)
            and isinstance(raw_delay, int | float)
            and math.isfinite(raw_delay)
            and raw_delay > 0
            else 0.0
        )
        last_request = self._last_request_by_domain.get(domain)
        if last_request is not None and delay > 0:
            elapsed = self._clock() - last_request
            remaining = delay - elapsed
            if remaining > 0:
                self._waiter(remaining)
        self._last_request_by_domain[domain] = self._clock()

    def _validate_url(self, url: str) -> None:
        if (
            not isinstance(url, str)
            or not url
            or any(ord(ch) < _ASCII_SPACE or ord(ch) == _ASCII_DEL for ch in url)
        ):
            msg = f"URL is invalid or disallowed by policy: {url!r}"
            raise ValidationError(msg)
        try:
            parsed = urlsplit(url)
            host = (parsed.hostname or "").lower().rstrip(".")
        except ValueError as exc:
            msg = f"URL is invalid or disallowed by policy: {url!r}"
            raise ValidationError(msg) from exc
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.netloc
            or not host
            or host in ("localhost", "metadata.google.internal")
            or host.endswith(".localhost")
        ):
            msg = f"URL is invalid or disallowed by policy: {url!r}"
            raise ValidationError(msg)
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            ip = None
        if ip is not None and (
            ip.is_loopback
            or ip.is_link_local
            or ip.is_unspecified
            or ip.is_private
            or ip.is_multicast
            or ip.is_reserved
        ):
            msg = f"URL is invalid or disallowed by policy: {url!r}"
            raise ValidationError(msg)
        if not self.policy.can_fetch(url):
            msg = f"URL is invalid or disallowed by policy: {url!r}"
            raise ValidationError(msg)

    def _get_page(self) -> Any:  # noqa: ANN401
        if self._page is not None:
            return self._page

        if self.page_factory is not None:
            self._page = self.page_factory()
            return self._page

        try:
            # CLI/background-only: callers must dispatch off any active asyncio/Flet UI loop.
            self._playwright = sync_playwright().start()
            self._browser = self._playwright.chromium.launch(
                headless=True,
                args=build_default_launch_args(),
            )
            self._page = self._browser.new_page()
        except Exception:
            self.close()
            raise
        return self._page

    def close(self) -> None:
        """Close page, browser context, and stop Playwright process if active."""
        if self._page is not None:
            if hasattr(self._page, "close"):
                with contextlib.suppress(Exception):
                    self._page.close()
            self._page = None

        if self._browser is not None:
            if hasattr(self._browser, "close"):
                with contextlib.suppress(Exception):
                    self._browser.close()
            self._browser = None

        if self._playwright is not None:
            if hasattr(self._playwright, "stop"):
                with contextlib.suppress(Exception):
                    self._playwright.stop()
            self._playwright = None

    def __enter__(self) -> Self:
        """Enter context manager."""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        """Exit context manager and close resources."""
        self.close()

    def scrape_url(self, url: str) -> SourceDocument:
        """Scrape webpage content at target URL and return clean SourceDocument.

        Args:
            url: Target web page URL to crawl.

        Returns:
            SourceDocument entity containing extracted title and cleaned markdown content.

        Raises:
            ValidationError: If the URL is invalid, disallowed by policy, or page navigation fails.
        """
        self._validate_url(url)
        try:
            page: Any = self._get_page()

            if hasattr(page, "goto"):
                self._apply_crawl_delay(url)
                page.goto(url)

            raw_html = str(page.content()) if hasattr(page, "content") else ""
            raw_title = str(page.title()) if hasattr(page, "title") else ""
        except ValidationError:
            raise
        except Exception as exc:
            msg = f"Failed to scrape URL {url!r}: {exc}"
            raise ValidationError(msg) from exc

        cleaned_markdown = clean_html_to_markdown(raw_html, url=url)
        doc_id = hashlib.sha256(url.encode("utf-8")).hexdigest()[:12]
        doc_title = raw_title.strip() if raw_title and raw_title.strip() else url

        return SourceDocument(
            id=f"doc_{doc_id}",
            title=doc_title,
            content=cleaned_markdown,
            metadata=ContextMetadata(source_url=url, title=doc_title),
        )

    def discover_feeds(self, url: str) -> list[str]:
        """Discover RSS/Atom feed links present on the target page.

        Args:
            url: Target web page URL to inspect.

        Returns:
            List of absolute RSS/Atom feed URLs discovered on the page.

        Raises:
            ValidationError: If the URL is invalid, disallowed by policy, or page navigation fails.
        """
        self._validate_url(url)
        try:
            page: Any = self._get_page()

            if hasattr(page, "goto"):
                self._apply_crawl_delay(url)
                page.goto(url)

            raw_html = str(page.content()) if hasattr(page, "content") else ""
        except ValidationError:
            raise
        except Exception as exc:
            msg = f"Failed to discover feeds for URL {url!r}: {exc}"
            raise ValidationError(msg) from exc

        return discover_rss_feeds(raw_html, base_url=url)

"""Dynamic web scraper adapter using Playwright and ethical crawl policy."""

import hashlib
from collections.abc import Callable
from typing import Any
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

from notebooklm.domain.exceptions import ValidationError
from notebooklm.domain.models import ContextMetadata, SourceDocument
from notebooklm.extractors.html_cleaner import clean_html_to_markdown, discover_rss_feeds
from notebooklm.services.policy import EthicalCrawlingPolicy


class DynamicWebScraper:
    """Headless web scraper for dynamic pages with ethical crawl policy enforcement."""

    def __init__(
        self,
        policy: EthicalCrawlingPolicy | None = None,
        page_factory: Callable[[], Any] | None = None,
    ) -> None:
        self.policy = policy or EthicalCrawlingPolicy()
        self.page_factory = page_factory
        self._page: Any = None

    def _validate_url(self, url: str) -> None:
        parsed = urlparse(url)
        if (
            parsed.scheme not in ("http", "https")
            or not parsed.netloc
            or not self.policy.can_fetch(url)
        ):
            msg = f"URL is invalid or disallowed by policy: {url!r}"
            raise ValidationError(msg)

    def _get_page(self) -> Any:  # noqa: ANN401
        if self._page is not None:
            return self._page

        if self.page_factory is not None:
            self._page = self.page_factory()
            return self._page

        playwright = sync_playwright().start()
        browser = playwright.chromium.launch(headless=True)
        self._page = browser.new_page()
        return self._page

    def scrape_url(self, url: str) -> SourceDocument:
        """Scrape webpage content at target URL and return clean SourceDocument.

        Args:
            url: Target web page URL to crawl.

        Returns:
            SourceDocument entity containing extracted title and cleaned markdown content.

        Raises:
            ValidationError: If the URL is invalid or disallowed by policy.
        """
        self._validate_url(url)
        page: Any = self._get_page()

        if hasattr(page, "goto"):
            page.goto(url)

        raw_html = str(page.content()) if hasattr(page, "content") else ""
        raw_title = str(page.title()) if hasattr(page, "title") else ""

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
            ValidationError: If the URL is invalid or disallowed by policy.
        """
        self._validate_url(url)
        page: Any = self._get_page()

        if hasattr(page, "goto"):
            page.goto(url)

        raw_html = str(page.content()) if hasattr(page, "content") else ""
        return discover_rss_feeds(raw_html, base_url=url)

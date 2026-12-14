"""BDD step definitions for DynamicWebScraper feature."""

from typing import Any
from unittest.mock import MagicMock

from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.dynamic_scraper import DynamicWebScraper
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.services.policy import EthicalCrawlingPolicy

scenarios("../../features/sources_discovery/dynamic_scraper.feature")


@given(
    "a DynamicWebScraper configured with an EthicalCrawlingPolicy and mock page",
    target_fixture="context",
)
def given_scraper_with_mock_page() -> dict[str, Any]:
    mock_page = MagicMock()
    mock_page.goto.return_value = None
    mock_page.title.return_value = "Example Article Title"
    mock_page.content.return_value = (
        "<!DOCTYPE html><html>"
        "<head><title>Example Article Title</title>"
        '<link rel="alternate" type="application/rss+xml" href="/feed.xml"/></head>'
        "<body><main><h1>Example Article Title</h1>"
        "<p>This is the article body text that is cleaned and extracted.</p>"
        "</main></body></html>"
    )
    policy = EthicalCrawlingPolicy()
    scraper = DynamicWebScraper(policy=policy, page_factory=lambda: mock_page)
    return {"scraper": scraper, "mock_page": mock_page, "result": None, "error": None}


@given(
    "a DynamicWebScraper configured with an EthicalCrawlingPolicy",
    target_fixture="context",
)
def given_scraper_with_policy() -> dict[str, Any]:
    policy = EthicalCrawlingPolicy()
    scraper = DynamicWebScraper(policy=policy)
    return {"scraper": scraper, "result": None, "error": None}


@given(
    "a DynamicWebScraper configured with mock page and browser components",
    target_fixture="context",
)
def given_scraper_with_mock_browser_components() -> dict[str, Any]:
    mock_page = MagicMock()
    mock_browser = MagicMock()
    mock_pw = MagicMock()

    scraper = DynamicWebScraper(page_factory=lambda: mock_page)
    scraper._browser = mock_browser  # noqa: SLF001
    scraper._playwright = mock_pw  # noqa: SLF001

    return {
        "scraper": scraper,
        "mock_page": mock_page,
        "mock_browser": mock_browser,
        "mock_playwright": mock_pw,
    }


@given(
    "a DynamicWebScraper configured with a mock page that raises a timeout error on navigation",
    target_fixture="context",
)
def given_scraper_with_timeout_mock_page() -> dict[str, Any]:
    mock_page = MagicMock()
    mock_page.goto.side_effect = TimeoutError("Page navigation timed out after 30000ms")
    policy = EthicalCrawlingPolicy()
    scraper = DynamicWebScraper(policy=policy, page_factory=lambda: mock_page)
    return {"scraper": scraper, "mock_page": mock_page, "result": None, "error": None}


@when('scraping URL "https://example.com/posts/article-1"')
def when_scraping_url(context: dict[str, Any]) -> None:
    scraper: DynamicWebScraper = context["scraper"]
    context["result"] = scraper.scrape_url("https://example.com/posts/article-1")


@then("it should return a SourceDocument containing cleaned article text")
def then_check_source_document(context: dict[str, Any]) -> None:
    doc = context["result"]
    assert isinstance(doc, SourceDocument)
    assert doc.metadata.source_url == "https://example.com/posts/article-1"
    assert "article body text" in doc.content or "Example Article Title" in doc.content


@when('attempting to scrape invalid URL "ftp://invalid-url"')
def when_scraping_invalid_url(context: dict[str, Any]) -> None:
    scraper: DynamicWebScraper = context["scraper"]
    try:
        scraper.scrape_url("ftp://invalid-url")
    except ValidationError as exc:
        context["error"] = exc


@when('attempting to scrape URL "https://example.com/timeout-page"')
def when_scraping_timeout_url(context: dict[str, Any]) -> None:
    scraper: DynamicWebScraper = context["scraper"]
    try:
        scraper.scrape_url("https://example.com/timeout-page")
    except ValidationError as exc:
        context["error"] = exc


@then("a ValidationError should be raised")
def then_validation_error_raised(context: dict[str, Any]) -> None:
    error = context["error"]
    assert error is not None
    assert isinstance(error, ValidationError)


@when('discovering feeds for URL "https://example.com/posts/article-1"')
def when_discovering_feeds(context: dict[str, Any]) -> None:
    scraper: DynamicWebScraper = context["scraper"]
    context["result"] = scraper.discover_feeds("https://example.com/posts/article-1")


@then("it should return a list of discovered feed URLs")
def then_check_discovered_feeds(context: dict[str, Any]) -> None:
    feeds = context["result"]
    assert isinstance(feeds, list)
    assert "https://example.com/feed.xml" in feeds


@when("using the scraper within a context manager block")
def when_using_context_manager(context: dict[str, Any]) -> None:
    scraper: DynamicWebScraper = context["scraper"]
    with scraper as s:
        _ = s._get_page()  # noqa: SLF001


@then("the page, browser, and playwright resources should be closed")
def then_resources_closed(context: dict[str, Any]) -> None:
    mock_page: MagicMock = context["mock_page"]
    mock_browser: MagicMock = context["mock_browser"]
    mock_pw: MagicMock = context["mock_playwright"]

    mock_page.close.assert_called_once()
    mock_browser.close.assert_called_once()
    mock_pw.stop.assert_called_once()

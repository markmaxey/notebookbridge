"""Step definitions for Feature 39.2 Scenarios 2 & 3: URL CrawlReport & Nested Bookmarks."""

from __future__ import annotations

import threading
from typing import TYPE_CHECKING, Any

import httpx
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.cli import _load_selected_bookmarks
from notebookbridge.domain.exceptions import NetworkError, ValidationError
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.extractors.recursive_url_crawler import (
    CrawlErrorRecord,
    CrawlOutcome,
    RecursiveUrlCrawler,
)
from notebookbridge.gui.bookmark_wizard import (
    BookmarkSelectionItem,
    get_selected_bookmarks,
    load_bookmark_checklist,
    toggle_folder,
)
from notebookbridge.gui.state import FriendlyErrorTranslator
from notebookbridge.services.policy import EthicalCrawlingPolicy

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/sources_discovery/wizard_source_gathering_and_crawls.feature"


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE_FILE,
    "Run non-blocking background URL crawls with enforced robots policy and plain-English network error banners",  # noqa: E501
)
def test_background_url_crawl_report_and_errors() -> None:
    """Background URL crawls enforce robots policy and report structured network/policy errors."""


@scenario(
    FEATURE_FILE,
    "Import nested browser bookmarks unselected by default and crawl staged URLs at Depth 0",
)
def test_nested_bookmarks_unselected_and_depth0_crawl() -> None:
    """Nested bookmarks start unselected, toggle recursively, and crawl at Depth 0 by default."""


# ---------------------------------------------------------------------------
# Scenario 2: Background URL crawls with enforced robots policy & errors
# ---------------------------------------------------------------------------


@given("the user selects the URL panel without any robots.txt override toggle")
def given_url_panel_enforced_robots(context: dict[str, Any]) -> None:
    policy = EthicalCrawlingPolicy(default_delay_seconds=0.0, respect_robotstxt=True)
    assert policy.respect_robotstxt is True
    context["policy"] = policy


def _mock_httpx_get(url: str, **_kwargs: Any) -> httpx.Response:
    req = httpx.Request("GET", url)
    if "unreachable.invalid" in url:
        dns_msg = "Name or service not known"
        raise httpx.ConnectError(dns_msg, request=req)
    if "timeout.example.com" in url:
        timeout_msg = "timed out"
        raise httpx.ReadTimeout(timeout_msg, request=req)
    for code in (403, 404, 429, 500):
        if f"/{code}" in url:
            return httpx.Response(code, request=req, text=f"Error {code}")
    return httpx.Response(200, request=req, text="<html><title>OK</title></html>")


@when(
    "the user crawls an unreachable domain, HTTP 403/404/429/500 endpoint, or robots-disallowed URL in the background"  # noqa: E501
)
def when_crawl_failures_and_cancellation(
    context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    policy: EthicalCrawlingPolicy = context["policy"]
    monkeypatch.setattr(httpx, "get", _mock_httpx_get)

    crawler = RecursiveUrlCrawler(max_pages_per_domain=10, max_depth=0, policy=policy)

    # Unreachable DNS failure with raise_on_empty_failure=True -> NetworkError
    with pytest.raises(NetworkError) as dns_exc_info:
        crawler.crawl_with_report("https://unreachable.invalid/page", raise_on_empty_failure=True)
    context["dns_report"] = FriendlyErrorTranslator.translate(dns_exc_info.value)
    context["dns_outcome"] = crawler.crawl_with_report("https://unreachable.invalid/page")

    # HTTP 403/404/429/500 failures
    http_outcomes: dict[int, CrawlOutcome] = {}
    http_reports: dict[int, Any] = {}
    for code in (403, 404, 429, 500):
        http_outcomes[code] = crawler.crawl_with_report(f"https://example.com/{code}")
        with pytest.raises(NetworkError) as http_exc_info:
            crawler.crawl_with_report(f"https://example.com/{code}", raise_on_empty_failure=True)
        http_reports[code] = FriendlyErrorTranslator.translate(http_exc_info.value)
    context["http_outcomes"] = http_outcomes
    context["http_reports"] = http_reports

    # Robots-disallowed URL -> CrawlErrorRecord(reason="robots_disallowed") & ValidationError
    class _DisallowPolicy(EthicalCrawlingPolicy):
        def can_fetch(self, url: str, _user_agent: str | None = None) -> bool:
            return "blocked" not in url

    robots_crawler = RecursiveUrlCrawler(
        max_pages_per_domain=10,
        max_depth=0,
        policy=_DisallowPolicy(default_delay_seconds=0.0, respect_robotstxt=True),
    )
    robots_outcome = robots_crawler.crawl_with_report("https://example.com/blocked")
    context["robots_outcome"] = robots_outcome
    with pytest.raises(ValidationError) as robots_exc_info:
        robots_crawler.crawl_with_report(
            "https://example.com/blocked",
            raise_on_empty_failure=True,
        )
    context["robots_report"] = FriendlyErrorTranslator.translate(robots_exc_info.value)

    # Progress callback + Cancel event mid-crawl
    cancel_event = threading.Event()
    progress_events: list[tuple[int, str]] = []

    def _on_progress(count: int, url: str) -> None:
        progress_events.append((count, url))
        if count >= 1:
            cancel_event.set()

    def _multi_page_fetcher(url: str) -> SourceDocument:
        return SourceDocument(
            url=url,
            title=url,
            content=(
                '<html><body><a href="https://example.com/p2">P2</a>'
                '<a href="https://example.com/p3">P3</a></body></html>'
            ),
            metadata=ContextMetadata(source_url=url, title=url),
        )

    progress_crawler = RecursiveUrlCrawler(
        max_pages_per_domain=10,
        max_depth=1,
        fetcher=_multi_page_fetcher,
        policy=policy,
    )
    cancelled_outcome = progress_crawler.crawl_with_report(
        "https://example.com/p1",
        cancel_event=cancel_event,
        progress_callback=_on_progress,
    )
    context["progress_events"] = progress_events
    context["cancelled_outcome"] = cancelled_outcome


@then("the UI shows live fetched page progress and a Cancel button while in flight")
def then_progress_and_cancel_recorded(context: dict[str, Any]) -> None:
    progress_events: list[tuple[int, str]] = context["progress_events"]
    cancelled_outcome: CrawlOutcome = context["cancelled_outcome"]
    assert len(progress_events) >= 1
    assert progress_events[0] == (1, "https://example.com/p1")
    assert cancelled_outcome.cancelled is True
    assert len(cancelled_outcome.documents) == 1


@then(
    "failed crawls never display an OK banner and instead render a plain-English error with cause and next step"  # noqa: E501
)
def then_failed_crawls_structured_and_translated(context: dict[str, Any]) -> None:
    dns_outcome: CrawlOutcome = context["dns_outcome"]
    assert dns_outcome.documents == []
    assert dns_outcome.cancelled is False
    assert len(dns_outcome.failures) == 1
    assert isinstance(dns_outcome.failures[0], CrawlErrorRecord)
    assert dns_outcome.failures[0].reason == "dns"
    assert "[OK]" not in context["dns_report"].title
    assert context["dns_report"].user_guidance

    http_outcomes: dict[int, CrawlOutcome] = context["http_outcomes"]
    http_reports: dict[int, Any] = context["http_reports"]
    for code in (403, 404, 429, 500):
        outcome = http_outcomes[code]
        assert outcome.documents == []
        assert len(outcome.failures) == 1
        assert outcome.failures[0].reason == "http_status"
        assert outcome.failures[0].status_code == code
        assert "[OK]" not in http_reports[code].title
        assert http_reports[code].user_guidance

    robots_outcome: CrawlOutcome = context["robots_outcome"]
    assert robots_outcome.documents == []
    assert len(robots_outcome.failures) == 1
    assert robots_outcome.failures[0].reason == "robots_disallowed"
    assert "[OK]" not in context["robots_report"].title
    assert context["robots_report"].user_guidance


# ---------------------------------------------------------------------------
# Scenario 3: Nested unselected bookmarks & Depth-0 crawl
# ---------------------------------------------------------------------------


@given("a nested Netscape HTML or Chrome JSON bookmark export file")
def given_nested_bookmark_files(context: dict[str, Any], tmp_path: Path) -> None:
    html_content = """<!DOCTYPE NETSCAPE-Bookmark-file-1>
<DL><p>
    <DT><H3>Work</H3>
    <DL><p>
        <DT><A HREF="https://example.com/work-root">Work Root</A>
        <DT><H3>Engineering</H3>
        <DL><p>
            <DT><A HREF="https://example.com/eng-doc">Eng Doc</A>
            <DT><H3>AI</H3>
            <DL><p>
                <DT><A HREF="https://example.com/ai-paper">AI Paper</A>
            </DL><p>
        </DL><p>
    </DL><p>
    <DT><H3>Personal</H3>
    <DL><p>
        <DT><A HREF="https://example.com/personal">Personal</A>
    </DL><p>
</DL><p>
"""
    json_content = """{
  "roots": {
    "bookmark_bar": {
      "name": "Bookmarks Bar",
      "type": "folder",
      "children": [
        {
          "name": "Work",
          "type": "folder",
          "children": [
            {
              "name": "Engineering",
              "type": "folder",
              "children": [
                {"name": "AI Paper", "type": "url", "url": "https://example.com/ai-paper"}
              ]
            }
          ]
        },
        {"name": "Other", "type": "url", "url": "https://example.com/other"}
      ]
    }
  }
}"""
    html_file = tmp_path / "nested_bookmarks.html"
    html_file.write_text(html_content, encoding="utf-8")
    json_file = tmp_path / "nested_bookmarks.json"
    json_file.write_text(json_content, encoding="utf-8")
    context["html_file"] = html_file
    context["json_file"] = json_file


@when("the user imports bookmarks in the GUI and toggles a parent folder checkbox")
def when_import_nested_bookmarks_and_toggle_parent(context: dict[str, Any]) -> None:
    html_file: Path = context["html_file"]
    json_file: Path = context["json_file"]

    html_items = load_bookmark_checklist(html_file)
    json_items = load_bookmark_checklist(json_file)

    context["html_initial_selected"] = [i.selected for i in html_items]
    context["json_initial_selected"] = [i.selected for i in json_items]
    context["html_folders"] = [i.folder for i in html_items]
    context["json_folders"] = [i.folder for i in json_items]

    # Toggle parent folder "Work" -> recursively selects Work, Work/Engineering, Work/Engineering/AI
    toggle_folder(html_items, "Work")
    toggle_folder(json_items, "Bookmarks Bar/Work")

    context["html_items"] = html_items
    context["json_items"] = json_items
    context["cli_selected"] = _load_selected_bookmarks(html_file)


@then(
    "all bookmarks start unselected by default and recursive folder toggling updates child folders cleanly"  # noqa: E501
)
def then_bookmarks_unselected_and_recursive_toggle(context: dict[str, Any]) -> None:
    assert all(sel is False for sel in context["html_initial_selected"])
    assert all(sel is False for sel in context["json_initial_selected"])

    assert "Work/Engineering/AI" in context["html_folders"]
    assert "Bookmarks Bar/Work/Engineering" in context["json_folders"]

    html_items: list[BookmarkSelectionItem] = context["html_items"]
    selected_html = get_selected_bookmarks(html_items)
    assert {i.url for i in selected_html} == {
        "https://example.com/work-root",
        "https://example.com/eng-doc",
        "https://example.com/ai-paper",
    }
    personal = [i for i in html_items if i.folder == "Personal"]
    assert len(personal) == 1
    assert personal[0].selected is False

    json_items: list[BookmarkSelectionItem] = context["json_items"]
    selected_json = get_selected_bookmarks(json_items)
    assert [i.url for i in selected_json] == ["https://example.com/ai-paper"]

    # CLI parity: _load_selected_bookmarks passes default_selected=True
    cli_selected: list[BookmarkSelectionItem] = context["cli_selected"]
    assert len(cli_selected) == 4
    assert all(i.selected for i in cli_selected)


@then(
    "staging selected bookmarks crawls only those bookmarked URLs at Depth 0 unless link-following is enabled"  # noqa: E501
)
def then_staged_bookmarks_crawl_depth_zero(context: dict[str, Any]) -> None:
    html_items: list[BookmarkSelectionItem] = context["html_items"]
    urls = [i.url for i in get_selected_bookmarks(html_items)]

    pages = {
        "https://example.com/work-root": (
            '<html><body><a href="https://example.com/child-link">Child</a></body></html>'
        ),
        "https://example.com/eng-doc": "<html><body>Eng</body></html>",
        "https://example.com/ai-paper": "<html><body>AI</body></html>",
        "https://example.com/child-link": "<html><body>Should not crawl at depth 0</body></html>",
    }

    def _fetcher(url: str) -> SourceDocument | None:
        content = pages.get(url)
        if content is None:
            return None
        return SourceDocument(
            url=url,
            title=url,
            content=content,
            metadata=ContextMetadata(source_url=url, title=url),
        )

    policy = EthicalCrawlingPolicy(default_delay_seconds=0.0, respect_robotstxt=True)
    depth0_outcome = RecursiveUrlCrawler(
        max_pages_per_domain=10,
        max_depth=0,
        fetcher=_fetcher,
        policy=policy,
    ).crawl_with_report(urls)
    assert {doc.url for doc in depth0_outcome.documents} == set(urls)
    assert "https://example.com/child-link" not in {doc.url for doc in depth0_outcome.documents}

    depth1_outcome = RecursiveUrlCrawler(
        max_pages_per_domain=10,
        max_depth=1,
        fetcher=_fetcher,
        policy=policy,
    ).crawl_with_report(urls)
    assert "https://example.com/child-link" in {doc.url for doc in depth1_outcome.documents}

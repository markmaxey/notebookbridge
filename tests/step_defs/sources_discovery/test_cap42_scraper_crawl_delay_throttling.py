"""BDD step definitions for Cap 42.3 ethical crawl delay throttling and TD-013."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.dynamic_scraper import DynamicWebScraper
from notebookbridge.services.policy import EthicalCrawlingPolicy

_FEATURE = "../../features/sources_discovery/cap42_scraper_crawl_delay_throttling.feature"


class _FakeClock:
    """Deterministic monotonic clock for crawl delay throttling tests."""

    def __init__(self, start: float = 10.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(
    _FEATURE,
    "Wait the remaining crawl delay before consecutive navigations to the same domain",
)
def test_wait_remaining_crawl_delay_same_domain() -> None:
    """Verify remaining delay is waited between same-domain scrape_url calls."""


@scenario(
    _FEATURE,
    "Do not delay consecutive navigations across different domains",
)
def test_no_delay_across_different_domains() -> None:
    """Verify distinct domains do not wait on each other's crawl delay."""


@scenario(
    _FEATURE,
    "Enforce crawl delay throttling in discover_feeds before navigating",
)
def test_crawl_delay_in_discover_feeds() -> None:
    """Verify discover_feeds enforces per-domain crawl delay before page.goto."""


@scenario(
    _FEATURE,
    "Document EthicalCrawlingPolicy parser cache ownership",
)
def test_policy_parser_cache_documentation() -> None:
    """Verify EthicalCrawlingPolicy docstring and _parser_cache comment (TD-013)."""


@given(
    "a DynamicWebScraper configured with a crawl delay of 2.0 seconds "
    "and an injectable clock and waiter",
)
def given_scraper_with_clock_and_waiter(ctx: dict[str, Any]) -> None:
    clock = _FakeClock(start=100.0)
    waits: list[float] = []
    nav_events: list[tuple[str, str]] = []

    def _waiter(seconds: float) -> None:
        waits.append(seconds)
        nav_events.append(("wait", f"{seconds:.3f}"))
        clock.advance(seconds)

    mock_page = MagicMock()
    mock_page.goto.side_effect = lambda url: nav_events.append(("goto", url))
    mock_page.title.return_value = "Sample Page"
    mock_page.content.return_value = (
        "<html><head><title>Sample Page</title>"
        '<link rel="alternate" type="application/rss+xml" href="/rss.xml"/></head>'
        "<body><main><p>Full rendered page content preserved intact.</p></main></body></html>"
    )

    policy = EthicalCrawlingPolicy(default_delay_seconds=2.0)
    scraper = DynamicWebScraper(
        policy=policy,
        page_factory=lambda: mock_page,
        clock=clock,
        waiter=_waiter,
    )
    ctx["clock"] = clock
    ctx["waits"] = waits
    ctx["nav_events"] = nav_events
    ctx["scraper"] = scraper


@when("scrape_url is called twice for URLs on the same domain 0.5 seconds apart")
def when_scrape_same_domain_twice(ctx: dict[str, Any]) -> None:
    scraper: DynamicWebScraper = ctx["scraper"]
    clock: _FakeClock = ctx["clock"]

    doc1 = scraper.scrape_url("https://example.com/page-1")
    clock.advance(0.5)
    doc2 = scraper.scrape_url("https://example.com/page-2")
    assert "Full rendered page content preserved intact." in doc1.content
    assert "Full rendered page content preserved intact." in doc2.content


@then("the waiter is invoked for approximately 1.5 seconds before the second navigation")
def then_waiter_called_for_1_5_seconds(ctx: dict[str, Any]) -> None:
    waits: list[float] = ctx["waits"]
    nav_events: list[tuple[str, str]] = ctx["nav_events"]
    assert len(waits) == 1
    assert waits[0] == pytest.approx(1.5, abs=1e-6)
    assert nav_events[0][0] == "goto"
    assert nav_events[1][0] == "wait"
    assert nav_events[2] == ("goto", "https://example.com/page-2")


@when("scrape_url is called for two URLs on distinct domains back to back")
def when_scrape_distinct_domains(ctx: dict[str, Any]) -> None:
    scraper: DynamicWebScraper = ctx["scraper"]
    scraper.scrape_url("https://alpha.example.com/one")
    scraper.scrape_url("https://beta.example.com/two")


@then("the waiter is not invoked for the second navigation")
def then_waiter_not_invoked(ctx: dict[str, Any]) -> None:
    assert ctx["waits"] == []


@when("scrape_url is followed immediately by discover_feeds on the same domain")
def when_scrape_then_discover_feeds(ctx: dict[str, Any]) -> None:
    scraper: DynamicWebScraper = ctx["scraper"]
    scraper.scrape_url("https://example.com/article")
    feeds = scraper.discover_feeds("https://example.com/blog")
    ctx["feeds"] = feeds


@then("the waiter is invoked for the remaining delay before discover_feeds navigates")
def then_waiter_invoked_before_discover_feeds(ctx: dict[str, Any]) -> None:
    waits: list[float] = ctx["waits"]
    nav_events: list[tuple[str, str]] = ctx["nav_events"]
    assert len(waits) == 1
    assert waits[0] == pytest.approx(2.0, abs=1e-6)
    assert nav_events[0] == ("goto", "https://example.com/article")
    assert nav_events[1][0] == "wait"
    assert nav_events[2] == ("goto", "https://example.com/blog")
    assert "https://example.com/rss.xml" in ctx["feeds"]


@given("the EthicalCrawlingPolicy class docstring and _parser_cache field comment")
def given_policy_source(ctx: dict[str, Any]) -> None:
    policy_path = Path("src/notebookbridge/services/policy.py")
    source = policy_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    ctx["source"] = source
    ctx["tree"] = tree


@when("the policy module documentation is inspected")
def when_policy_doc_inspected(ctx: dict[str, Any]) -> None:
    tree: ast.Module = ctx["tree"]
    cls_doc = ""
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == "EthicalCrawlingPolicy":
            cls_doc = ast.get_docstring(node) or ""
            break
    ctx["class_doc"] = cls_doc
    cache_lines = [line for line in ctx["source"].splitlines() if "_parser_cache" in line]
    ctx["cache_lines"] = cache_lines


@then("it notes that robots.txt parser caching is populated downstream by web scrapers")
def then_doc_notes_parser_cache_ownership(ctx: dict[str, Any]) -> None:
    combined = f"{ctx['class_doc']}\n" + "\n".join(ctx["cache_lines"])
    lowered = combined.lower()
    assert "robots.txt" in lowered
    assert "downstream" in lowered
    assert "scraper" in lowered

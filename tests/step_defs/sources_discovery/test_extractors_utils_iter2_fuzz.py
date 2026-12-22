"""Step definitions for Iteration 2 extractor and utility fuzz regression tests."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.models import ContextMetadata
from notebookbridge.extractors.boilerplate_filter import BoilerplateFilter
from notebookbridge.extractors.recursive_url_crawler import (
    RecursiveUrlCrawler,
    canonicalize_url,
    extract_anchor_links,
)
from notebookbridge.extractors.tables import TableExtractor
from notebookbridge.utils.metadata import extract_file_metadata

FEATURE_FILE = "../../features/sources_discovery/extractors_utils_iter2_fuzz.feature"


@scenario(
    FEATURE_FILE,
    "BoilerplateFilter preserves legitimate content classes containing ad substring",
)
def test_boilerplate_filter_preserves_ad_substring_classes() -> None:
    """Scenario: BoilerplateFilter preserves legitimate content classes containing ad substring."""


@scenario(FEATURE_FILE, "BoilerplateFilter honors an explicitly empty noise_tags list")
def test_boilerplate_filter_empty_noise_tags() -> None:
    """Scenario: BoilerplateFilter honors an explicitly empty noise_tags list."""


@scenario(
    FEATURE_FILE,
    "TableExtractor isolates nested tables from the outer table structure",
)
def test_table_extractor_nested_tables() -> None:
    """Scenario: TableExtractor isolates nested tables from the outer table structure."""


@scenario(
    FEATURE_FILE,
    "canonicalize_url returns empty string for malformed base URL and invalid port",
)
def test_canonicalize_url_malformed_base_and_port() -> None:
    """Scenario: canonicalize_url returns empty string for malformed base URL and invalid port."""


@scenario(
    FEATURE_FILE,
    "extract_anchor_links ignores whitespace-prefixed fragment links",
)
def test_extract_anchor_links_whitespace_fragment() -> None:
    """Scenario: extract_anchor_links ignores whitespace-prefixed fragment links."""


@scenario(
    FEATURE_FILE,
    "RecursiveUrlCrawler deduplicates canonicalized seed URLs",
)
def test_crawler_deduplicates_canonicalized_seeds() -> None:
    """Scenario: RecursiveUrlCrawler deduplicates canonicalized seed URLs."""


@scenario(
    FEATURE_FILE,
    "extract_file_metadata handles out-of-range filesystem timestamps cleanly",
)
def test_extract_file_metadata_out_of_range_timestamps() -> None:
    """Scenario: extract_file_metadata handles out-of-range filesystem timestamps cleanly."""


@given(
    "HTML containing legitimate thread-content, read-more, and lead-paragraph divs "
    "alongside an ad-banner div",
    target_fixture="fuzz_html",
)
def given_ad_substring_html() -> str:
    return (
        "<html><body>"
        '<div class="thread-content"><p>Important thread</p></div>'
        '<div class="read-more"><p>Keep reading</p></div>'
        '<div class="lead-paragraph"><p>Lead summary</p></div>'
        '<div class="ad-banner"><p>Buy widgets now</p></div>'
        "</body></html>"
    )


@when("BoilerplateFilter cleans the fuzz HTML payload", target_fixture="cleaned_text")
def when_clean_fuzz_html(fuzz_html: str) -> str:
    return BoilerplateFilter().clean_html(fuzz_html)


@then("the legitimate article text should be preserved and ad-banner text should be removed")
def then_verify_ad_substring_preservation(cleaned_text: str) -> None:
    assert "Important thread" in cleaned_text
    assert "Keep reading" in cleaned_text
    assert "Lead summary" in cleaned_text
    assert "Buy widgets now" not in cleaned_text


@given("HTML containing a nav element and a paragraph", target_fixture="nav_html")
def given_nav_html() -> str:
    return "<html><body><nav>Menu Item</nav><p>Body Text</p></body></html>"


@when(
    "BoilerplateFilter cleans the HTML with noise_tags set to an empty list",
    target_fixture="cleaned_nav_text",
)
def when_clean_with_empty_noise_tags(nav_html: str) -> str:
    return BoilerplateFilter(noise_tags=[]).clean_html(nav_html)


@then("the nav element text should be preserved")
def then_verify_nav_preserved(cleaned_nav_text: str) -> None:
    assert "Menu Item" in cleaned_nav_text
    assert "Body Text" in cleaned_nav_text


@given(
    "HTML with an outer table containing a nested inner table",
    target_fixture="nested_table_html",
)
def given_nested_table_html() -> str:
    return (
        "<table>"
        "<tr><th>Outer1</th><th>Outer2</th></tr>"
        "<tr><td>A</td><td>"
        "<table><tr><th>Inner1</th></tr><tr><td>B</td></tr></table>"
        "</td></tr>"
        "</table>"
    )


@when("TableExtractor extracts HTML tables from the nested HTML", target_fixture="nested_tables")
def when_extract_nested_tables(nested_table_html: str) -> list[str]:
    return TableExtractor().extract_html_tables(nested_table_html)


@then(
    "the outer table should keep only its direct headers and rows "
    "and the inner table should be extracted separately"
)
def then_verify_nested_tables(nested_tables: list[str]) -> None:
    assert len(nested_tables) == 2
    outer_lines = nested_tables[0].splitlines()
    assert outer_lines[0] == "| Outer1 | Outer2 |"
    assert outer_lines[1] == "| --- | --- |"
    assert len(outer_lines) == 3
    assert nested_tables[1] == "| Inner1 |\n| --- |\n| B |"


@when("canonicalize_url is called with a malformed IPv6 base URL", target_fixture="bad_base_res")
def when_canonicalize_bad_base() -> str:
    return canonicalize_url("/ok", "http://[::1")


@then("it should return an empty string")
def then_empty_string(bad_base_res: str) -> None:
    assert bad_base_res == ""


@then("canonicalize_url with an out-of-range port should return an empty string")
def then_out_of_range_port_empty() -> None:
    assert canonicalize_url("https://example.com:99999/") == ""


@given(
    "HTML containing a whitespace-prefixed fragment link and a valid link",
    target_fixture="frag_html",
)
def given_frag_html() -> str:
    return (
        '<a href="  #section">Section</a>'
        '<a href="  JAVASCRIPT:alert(1)">Bad JS</a>'
        '<a href="/docs/guide">Guide</a>'
    )


@when(
    'extract_anchor_links runs with base URL "https://example.com/page"',
    target_fixture="extracted_links",
)
def when_extract_frag_links(frag_html: str) -> list[str]:
    return extract_anchor_links(frag_html, base_url="https://example.com/page")


@then("only the valid link should be returned without leaking the base URL")
def then_verify_only_valid_link(extracted_links: list[str]) -> None:
    assert extracted_links == ["https://example.com/docs/guide"]


@given("a crawler with duplicate canonicalized seed URLs", target_fixture="dup_seed_ctx")
def given_dup_seed_crawler() -> dict[str, Any]:
    calls: list[str] = []

    def fetcher(url: str) -> str:
        calls.append(url)
        return "<html><body>ok</body></html>"

    crawler = RecursiveUrlCrawler(max_pages_per_domain=5, max_depth=1, fetcher=fetcher)
    seeds = ["http://example.com/", "http://EXAMPLE.COM:80/#frag"]
    return {"crawler": crawler, "seeds": seeds, "calls": calls}


@when("both crawl and crawl_with_report run")
def when_run_both_crawl_methods(dup_seed_ctx: dict[str, Any]) -> None:
    crawler: RecursiveUrlCrawler = dup_seed_ctx["crawler"]
    seeds: list[str] = dup_seed_ctx["seeds"]
    calls: list[str] = dup_seed_ctx["calls"]

    calls.clear()
    dup_seed_ctx["crawl_docs"] = crawler.crawl(seeds)
    dup_seed_ctx["crawl_calls"] = list(calls)

    calls.clear()
    dup_seed_ctx["report_outcome"] = crawler.crawl_with_report(seeds)
    dup_seed_ctx["report_calls"] = list(calls)


@then("each method should fetch the seed URL exactly once and return one document")
def then_verify_deduplicated_seeds(dup_seed_ctx: dict[str, Any]) -> None:
    assert dup_seed_ctx["crawl_calls"] == ["http://example.com/"]
    assert len(dup_seed_ctx["crawl_docs"]) == 1
    assert dup_seed_ctx["report_calls"] == ["http://example.com/"]
    assert len(dup_seed_ctx["report_outcome"].documents) == 1


@given(
    "a file path whose stat returns an out-of-range year timestamp",
    target_fixture="bad_ts_path",
)
def given_bad_ts_path() -> str:
    return "archive/corrupt.txt"


@when(
    "extract_file_metadata inspects the path with out-of-range timestamps",
    target_fixture="bad_ts_meta",
)
def when_extract_bad_ts_meta(bad_ts_path: str) -> ContextMetadata:
    fake_stat = SimpleNamespace(st_size=42, st_ctime=253402300800.0, st_mtime=-62135596801.0)
    with patch.object(Path, "stat", return_value=fake_stat):
        return extract_file_metadata(bad_ts_path)


@then("it should return ContextMetadata with preserved file_size and empty date strings")
def then_verify_bad_ts_meta(bad_ts_meta: ContextMetadata) -> None:
    assert bad_ts_meta.file_size == 42
    assert bad_ts_meta.creation_date == ""
    assert bad_ts_meta.modification_date == ""
    assert bad_ts_meta.filename == "corrupt.txt"

"""Step definitions for Iteration 9 extractor and utility boundary fuzzing BDD tests."""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import Any
from unittest.mock import patch

from pytest_bdd import given, scenario, then, when

from notebookbridge.extractors.boilerplate_filter import BoilerplateFilter
from notebookbridge.extractors.html_cleaner import clean_html_to_markdown, discover_rss_feeds
from notebookbridge.extractors.recursive_url_crawler import (
    _extract_title,
    _validate_crawl_url,
    canonicalize_url,
)
from notebookbridge.utils.cloud_placeholders import hydrate_cloud_placeholder_result
from notebookbridge.utils.diagnostics import DiagnosticExporter, sanitize_pii
from notebookbridge.utils.metadata import extract_file_metadata

FEATURE = "../../features/sources_discovery/iter9_extractors_utils_fuzz.feature"


@scenario(FEATURE, "RSS feed discovery accepts MIME types with charset parameters")
def test_rss_feed_discovery_charset_params() -> None:
    pass


@scenario(FEATURE, "HTML cleaner handles malformed URLs null bytes and nested unsafe tags")
def test_html_cleaner_malformed_and_nested_unsafe() -> None:
    pass


@scenario(FEATURE, "Boilerplate filter safely handles nested noise classes and tags")
def test_boilerplate_filter_nested_noise() -> None:
    pass


@scenario(FEATURE, "Crawler SSRF guard blocks non-canonical IPv4 literals")
def test_crawler_ssrf_blocks_noncanonical_ipv4() -> None:
    pass


@scenario(FEATURE, "Crawler SSRF guard allows public non-private IPv4 and domain URLs")
def test_crawler_ssrf_allows_public_urls() -> None:
    pass


@scenario(FEATURE, "Crawler canonicalization normalizes dot segments and strips unsafe schemes")
def test_crawler_canonicalize_dot_segments_and_schemes() -> None:
    pass


@scenario(FEATURE, "Crawler title extraction parses title tags with attributes")
def test_crawler_extract_title_with_attributes() -> None:
    pass


@scenario(FEATURE, "Cloud placeholder precheck handles PermissionError from is_file")
def test_cloud_placeholder_precheck_permission_error() -> None:
    pass


@scenario(
    FEATURE,
    "Diagnostics sanitizer redacts Basic authorization headers alongside Bearer tokens",
)
def test_diagnostics_redacts_basic_and_bearer_auth() -> None:
    pass


@scenario(FEATURE, "DiagnosticExporter handles a directory or unreadable log path gracefully")
def test_diagnostics_export_handles_directory_log_path() -> None:
    pass


@scenario(FEATURE, "File metadata extraction handles empty paths without statting cwd")
def test_metadata_empty_paths_no_cwd_stat() -> None:
    pass


@scenario(
    FEATURE,
    "File metadata extraction handles embedded null bytes without raising ValueError",
)
def test_metadata_embedded_null_byte() -> None:
    pass


# --- RSS feed discovery ---


@given(
    "raw HTML containing alternate feed links with charset parameters",
    target_fixture="ctx",
)
def given_rss_html_with_charset() -> dict[str, Any]:
    html = (
        "<html><head>"
        '<link rel="alternate" type="application/feed+json; charset=utf-8" href="/feed.json">'
        '<link rel="alternate" type="text/xml; charset=utf-8" href="/feed.xml">'
        "</head></html>"
    )
    return {"html": html}


@when('RSS feeds are discovered against "https://example.com"')
def when_discover_rss(ctx: dict[str, Any]) -> None:
    ctx["feeds"] = discover_rss_feeds(ctx["html"], base_url="https://example.com")


@then(
    'the discovered feeds include "https://example.com/feed.json" '
    'and "https://example.com/feed.xml"'
)
def then_feeds_include_expected(ctx: dict[str, Any]) -> None:
    assert "https://example.com/feed.json" in ctx["feeds"]
    assert "https://example.com/feed.xml" in ctx["feeds"]


# --- HTML cleaner ---


@given(
    "malformed HTML payloads with null bytes and nested script tags",
    target_fixture="ctx",
)
def given_malformed_html_payloads() -> dict[str, Any]:
    return {
        "cases": [
            ("<html>\x00<p>safe text</p></html>", ""),
            ("<p>ok</p>", "http://[::1"),
            ("<script><script>secret_js()</script></script><p>visible</p>", ""),
        ]
    }


@when("each payload is cleaned to markdown")
def when_clean_each_payload(ctx: dict[str, Any]) -> None:
    ctx["outputs"] = [clean_html_to_markdown(html, url=url) for html, url in ctx["cases"]]


@then("no exceptions are raised and script text is absent")
def then_no_script_text(ctx: dict[str, Any]) -> None:
    assert len(ctx["outputs"]) == 3
    for out in ctx["outputs"]:
        assert "secret_js" not in out


# --- Boilerplate filter ---


@given(
    "HTML with nested cookie banners and nested nav script tags",
    target_fixture="ctx",
)
def given_nested_noise_html() -> dict[str, Any]:
    html = (
        '<div class="cookie-banner"><div class="popup">dismiss</div></div>'
        "<nav><script>bad()</script><nav>links</nav></nav>"
        "<p>Important content</p>"
    )
    return {"html": html}


@when("the boilerplate filter cleans the HTML")
def when_boilerplate_cleans(ctx: dict[str, Any]) -> None:
    ctx["cleaned"] = BoilerplateFilter().clean_html(ctx["html"])


@then("the main paragraph text is preserved without errors")
def then_main_text_preserved(ctx: dict[str, Any]) -> None:
    assert "Important content" in ctx["cleaned"]
    assert "dismiss" not in ctx["cleaned"]
    assert "bad()" not in ctx["cleaned"]


# --- Crawler SSRF guard ---


@given(
    "crawl target URLs using decimal hex octal and shortened IPv4 forms",
    target_fixture="ctx",
)
def given_noncanonical_ssrf_urls() -> dict[str, Any]:
    return {
        "urls": [
            "http://2130706433/",
            "http://0x7f000001/",
            "http://0177.0.0.1/",
            "http://127.1/",
            "http://0/",
            "http://2852039166/",
            "http://0xa9fea9fe/",
            "http://[fe80::1%25eth0]/",
            "http://[::1%25lo]/",
        ]
    }


@when("each URL is validated by the crawl SSRF guard")
def when_validate_ssrf_urls(ctx: dict[str, Any]) -> None:
    ctx["results"] = {url: _validate_crawl_url(url) for url in ctx["urls"]}


@then("every non-canonical private or loopback URL is rejected")
def then_all_noncanonical_rejected(ctx: dict[str, Any]) -> None:
    for url, err in ctx["results"].items():
        assert err is not None, f"Expected SSRF rejection for {url}"


@given(
    "public crawl target URLs including a dotted public IPv4 address",
    target_fixture="ctx",
)
def given_public_urls() -> dict[str, Any]:
    return {
        "urls": [
            "https://example.com/docs",
            "http://93.184.216.34/",
            "http://1572395042/",
        ]
    }


@then("every public URL is allowed")
def then_all_public_allowed(ctx: dict[str, Any]) -> None:
    for url, err in ctx["results"].items():
        assert err is None, f"Expected public URL {url} to be allowed, got {err}"


# --- Canonicalization ---


@given(
    "URLs with dot segments duplicate slashes fragments and unsafe schemes",
    target_fixture="ctx",
)
def given_canonicalize_urls() -> dict[str, Any]:
    return {
        "dot": canonicalize_url("http://example.com/a/./b/../c#frag"),
        "deep": canonicalize_url("http://example.com/a/../../b/"),
        "dup": canonicalize_url("http://example.com//docs//page"),
        "unsafe": [
            canonicalize_url("javascript:alert(1)"),
            canonicalize_url("data:text/html,hi"),
            canonicalize_url("file:///etc/passwd"),
        ],
    }


@when("each URL is canonicalized")
def when_canonicalize_noop(ctx: dict[str, Any]) -> None:
    _ = ctx


@then("dot segments are collapsed and unsafe schemes return empty strings")
def then_canonicalize_assertions(ctx: dict[str, Any]) -> None:
    assert ctx["dot"] == "http://example.com/a/c"
    assert ctx["deep"] == "http://example.com/b"
    assert ctx["dup"] == "http://example.com/docs/page"
    assert all(item == "" for item in ctx["unsafe"])


# --- Title extraction ---


@given(
    "HTML containing a title element with a lang attribute",
    target_fixture="ctx",
)
def given_attributed_title_html() -> dict[str, Any]:
    return {"html": '<html><head><title lang="en">Attributed Title</title></head></html>'}


@when("the document title is extracted")
def when_extract_title(ctx: dict[str, Any]) -> None:
    ctx["title"] = _extract_title(ctx["html"], default="fallback")


@then('the extracted title is "Attributed Title"')
def then_title_matches(ctx: dict[str, Any]) -> None:
    assert ctx["title"] == "Attributed Title"


# --- Cloud placeholders ---


@given(
    "a file path whose is_file check raises PermissionError",
    target_fixture="ctx",
)
def given_permission_error_path(tmp_path: Path) -> dict[str, Any]:
    return {"path": tmp_path / "locked.pdf"}


@when("hydrate_cloud_placeholder_result is called")
def when_hydrate_permission_error(ctx: dict[str, Any]) -> None:
    target: Path = ctx["path"]
    with patch.object(Path, "is_file", side_effect=PermissionError("denied")):
        ctx["result"] = hydrate_cloud_placeholder_result(target)


@then('it returns a non-hydrated result with status "error"')
def then_non_hydrated_error_status(ctx: dict[str, Any]) -> None:
    result = ctx["result"]
    assert not result.hydrated
    assert result.status == "error"
    assert isinstance(result.error, PermissionError)


# --- Diagnostics ---


@given(
    "a log line containing both Basic and Bearer authorization headers",
    target_fixture="ctx",
)
def given_auth_headers_log() -> dict[str, Any]:
    return {"line": "Authorization: Basic dXNlcjpwYXNz | Authorization: Bearer tok_12345"}


@when("sanitize_pii scrubs the log line")
def when_sanitize_pii(ctx: dict[str, Any]) -> None:
    ctx["sanitized"] = sanitize_pii(ctx["line"])


@then("neither credential value remains in the sanitized output")
def then_auth_headers_redacted(ctx: dict[str, Any]) -> None:
    assert "dXNlcjpwYXNz" not in ctx["sanitized"]
    assert "tok_12345" not in ctx["sanitized"]
    assert ctx["sanitized"].count("[REDACTED_TOKEN]") == 2


@given(
    "a directory path passed as the diagnostic log file",
    target_fixture="ctx",
)
def given_dir_as_log_file(tmp_path: Path) -> dict[str, Any]:
    log_dir = tmp_path / "not_a_file"
    log_dir.mkdir()
    return {"log_dir": log_dir, "zip_path": tmp_path / "diag.zip"}


@when("export_bundle creates the diagnostic archive")
def when_export_bundle_dir(ctx: dict[str, Any]) -> None:
    ctx["out"] = DiagnosticExporter().export_bundle(
        ctx["zip_path"],
        log_file_path=ctx["log_dir"],
    )


@then("the archive succeeds and contains the fallback errors.log entry")
def then_archive_contains_fallback(ctx: dict[str, Any]) -> None:
    with zipfile.ZipFile(ctx["out"], "r") as zf:
        content = zf.read("errors.log").decode("utf-8")
    assert "No error log file recorded." in content


# --- Metadata ---


@given(
    "an empty string and a whitespace-only string as file paths",
    target_fixture="ctx",
)
def given_empty_paths() -> dict[str, Any]:
    return {"paths": ["", "   "]}


@when("extract_file_metadata is called on each")
def when_extract_metadata_each(ctx: dict[str, Any]) -> None:
    ctx["metas"] = [extract_file_metadata(p) for p in ctx["paths"]]


@then("file_size is 0 timestamps are empty and resource_location is empty")
def then_empty_metadata_fallback(ctx: dict[str, Any]) -> None:
    for meta in ctx["metas"]:
        assert meta.file_size == 0
        assert meta.creation_date == ""
        assert meta.modification_date == ""
        assert meta.resource_location == ""


@given(
    "a file path containing an embedded null byte",
    target_fixture="ctx",
)
def given_null_byte_path() -> dict[str, Any]:
    return {"path": "bad\x00file.txt"}


@when("extract_file_metadata is called")
def when_extract_metadata_single(ctx: dict[str, Any]) -> None:
    ctx["meta"] = extract_file_metadata(ctx["path"])


@then("it returns fallback metadata with file_size 0 and no exception is raised")
def then_null_byte_fallback(ctx: dict[str, Any]) -> None:
    assert ctx["meta"].file_size == 0
    assert ctx["meta"].creation_date == ""
    assert ctx["meta"].modification_date == ""

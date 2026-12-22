"""Step definitions for Iteration 10 diagnostics and extractor bug-fix BDD tests."""

from __future__ import annotations

import json
import zipfile
from typing import TYPE_CHECKING, Any, Self
from unittest.mock import patch

import pytest
from pytest_bdd import given, scenario, then, when

if TYPE_CHECKING:
    from pathlib import Path

from notebookbridge.extractors.media import (
    _MAX_CAPTION_RESPONSE_BYTES,
    ItemSelectionFilter,
    MediaTranscriptExtractor,
    parse_selection_indices,
)
from notebookbridge.extractors.recursive_url_crawler import RecursiveUrlCrawler
from notebookbridge.utils.diagnostics import DiagnosticExporter

FEATURE = "../../features/sources_discovery/iter10_diagnostics_and_extractors.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(FEATURE, "DiagnosticExporter tails oversized log files without reading whole file")
def test_diagnostic_exporter_tails_oversized_log() -> None:
    pass


@scenario(FEATURE, "DiagnosticExporter strips UTF-8 BOM on small logs and handles invalid bytes")
def test_diagnostic_exporter_bom_and_invalid_bytes() -> None:
    pass


@scenario(FEATURE, "DiagnosticExporter handles empty log files cleanly")
def test_diagnostic_exporter_empty_log() -> None:
    pass


@scenario(FEATURE, "RecursiveUrlCrawler skips non-text Content-Type responses without reading text")
def test_crawler_skips_binary_content_type() -> None:
    pass


@scenario(FEATURE, "RecursiveUrlCrawler accepts textual and missing Content-Type headers")
def test_crawler_accepts_text_and_missing_content_type() -> None:
    pass


@scenario(FEATURE, "MediaTranscriptExtractor bounds urllib response read size")
def test_media_fetch_url_text_bounded_read() -> None:
    pass


@scenario(FEATURE, "parse_selection_indices accepts spaces around range hyphens")
def test_parse_selection_indices_spaced_hyphen() -> None:
    pass


@scenario(FEATURE, "Podcast JSON transcript containing arrow marker parses as JSON")
def test_podcast_json_transcript_with_arrow() -> None:
    pass


@scenario(FEATURE, "Media expand helpers do not mutate caller ItemSelectionFilter")
def test_expand_helpers_do_not_mutate_filter() -> None:
    pass


@given("a log file larger than MAX_LOG_BYTES with numbered lines")
def given_oversized_log(ctx: dict[str, Any], tmp_path: Path) -> None:
    log_path = tmp_path / "huge.log"
    exporter = DiagnosticExporter()
    line_template = "line-{idx:06d} " + ("x" * 900) + "\n"
    line_count = (exporter.MAX_LOG_BYTES // len(line_template)) + 300
    with log_path.open("w", encoding="utf-8") as fh:
        for idx in range(line_count):
            fh.write(line_template.format(idx=idx))
    assert log_path.stat().st_size > exporter.MAX_LOG_BYTES
    ctx["log_path"] = log_path
    ctx["zip_path"] = tmp_path / "bundle.zip"
    ctx["last_idx"] = line_count - 1
    ctx["exporter"] = exporter


@given("a small log file starting with a UTF-8 BOM and containing invalid bytes")
def given_bom_invalid_log(ctx: dict[str, Any], tmp_path: Path) -> None:
    log_path = tmp_path / "bom.log"
    log_path.write_bytes(b"\xef\xbb\xbfhello \xff\xfe world\nsecond line\n")
    ctx["log_path"] = log_path
    ctx["zip_path"] = tmp_path / "bom_bundle.zip"
    ctx["exporter"] = DiagnosticExporter()


@given("an empty log file")
def given_empty_log(ctx: dict[str, Any], tmp_path: Path) -> None:
    log_path = tmp_path / "empty.log"
    log_path.write_bytes(b"")
    ctx["log_path"] = log_path
    ctx["zip_path"] = tmp_path / "empty_bundle.zip"
    ctx["exporter"] = DiagnosticExporter()


@when("DiagnosticExporter exports the diagnostic bundle")
def when_export_bundle(ctx: dict[str, Any]) -> None:
    exporter: DiagnosticExporter = ctx["exporter"]
    out = exporter.export_bundle(ctx["zip_path"], log_file_path=ctx["log_path"])
    with zipfile.ZipFile(out, "r") as zf:
        ctx["errors_log_bytes"] = zf.read("errors.log")
        ctx["errors_log_text"] = ctx["errors_log_bytes"].decode("utf-8")


@then("errors.log contains only the trailing lines within MAX_LOG_LINES and MAX_LOG_BYTES")
def then_errors_log_bounded(ctx: dict[str, Any]) -> None:
    exporter: DiagnosticExporter = ctx["exporter"]
    raw_bytes: bytes = ctx["errors_log_bytes"]
    text: str = ctx["errors_log_text"]
    lines = text.splitlines()
    assert len(raw_bytes) <= exporter.MAX_LOG_BYTES
    assert len(lines) <= exporter.MAX_LOG_LINES
    assert f"line-{ctx['last_idx']:06d}" in text
    assert "line-000000" not in text


@then("the partial first line from byte truncation is dropped")
def then_partial_first_line_dropped(ctx: dict[str, Any]) -> None:
    first_line = ctx["errors_log_text"].splitlines()[0]
    assert first_line.startswith("line-")


@then("errors.log does not begin with a UTF-8 BOM")
def then_no_bom(ctx: dict[str, Any]) -> None:
    assert not ctx["errors_log_bytes"].startswith(b"\xef\xbb\xbf")
    assert not ctx["errors_log_text"].startswith("\ufeff")
    assert ctx["errors_log_text"].startswith("hello ")


@then("invalid bytes are replaced cleanly without raising")
def then_invalid_bytes_replaced(ctx: dict[str, Any]) -> None:
    assert "\ufffd" in ctx["errors_log_text"]
    assert "second line" in ctx["errors_log_text"]


@then("errors.log is empty inside the bundle")
def then_errors_log_empty(ctx: dict[str, Any]) -> None:
    assert ctx["errors_log_bytes"] == b""


class _FakeResponse:
    def __init__(self, status_code: int, headers: dict[str, str], body: str = "") -> None:
        self.status_code = status_code
        self.headers = headers
        self._body = body
        self.text_accessed = False

    @property
    def text(self) -> str:
        self.text_accessed = True
        return self._body


@given("a crawler receiving HTTP 200 with a binary Content-Type header")
def given_crawler_binary_ct(ctx: dict[str, Any]) -> None:
    ctx["crawler"] = RecursiveUrlCrawler()
    ctx["binary_types"] = ["application/pdf", "application/octet-stream", "image/png"]


@when("the crawler fetches the URL with _default_fetch_with_error")
def when_crawler_fetches_binary(ctx: dict[str, Any]) -> None:
    crawler: RecursiveUrlCrawler = ctx["crawler"]
    results = []
    for ctype in ctx["binary_types"]:
        resp = _FakeResponse(200, {"content-type": ctype}, body="binary")
        with patch("notebookbridge.extractors.recursive_url_crawler.httpx.get", return_value=resp):
            doc, err = crawler._default_fetch_with_error("https://example.com/file")  # noqa: SLF001
        results.append((ctype, doc, err, resp.text_accessed))
    ctx["binary_results"] = results


@then("no document is returned and a transport CrawlErrorRecord is recorded")
def then_binary_skipped_with_error(ctx: dict[str, Any]) -> None:
    for ctype, doc, err, _ in ctx["binary_results"]:
        assert doc is None, f"Expected None doc for {ctype}"
        assert err is not None, f"Expected error for {ctype}"
        assert err.reason == "transport"
        assert ctype in err.message


@then("response.text is never accessed")
def then_response_text_not_accessed(ctx: dict[str, Any]) -> None:
    for ctype, _, _, accessed in ctx["binary_results"]:
        assert accessed is False, f"response.text should not be accessed for {ctype}"


@given("a crawler receiving HTTP 200 with allowed text or missing Content-Type headers")
def given_crawler_allowed_ct(ctx: dict[str, Any]) -> None:
    ctx["crawler"] = RecursiveUrlCrawler()
    ctx["allowed_headers"] = [
        {},
        {"content-type": "text/html; charset=utf-8"},
        {"content-type": "application/xhtml+xml"},
        {"content-type": "text/plain"},
        {"content-type": "application/json; charset=utf-8"},
        {"content-type": "application/xml"},
        {"content-type": "application/atom+xml"},
    ]


@when("the crawler fetches each URL with _default_fetch_with_error")
def when_crawler_fetches_allowed(ctx: dict[str, Any]) -> None:
    crawler: RecursiveUrlCrawler = ctx["crawler"]
    results = []
    for hdrs in ctx["allowed_headers"]:
        resp = _FakeResponse(200, hdrs, body="<html><title>OK</title><body>hi</body></html>")
        with patch("notebookbridge.extractors.recursive_url_crawler.httpx.get", return_value=resp):
            doc, err = crawler._default_fetch_with_error("https://example.com/page")  # noqa: SLF001
        results.append((hdrs, doc, err))
    ctx["allowed_results"] = results


@then("every allowed Content-Type returns a SourceDocument without error")
def then_allowed_ct_succeeds(ctx: dict[str, Any]) -> None:
    for hdrs, doc, err in ctx["allowed_results"]:
        assert err is None, f"Unexpected error for {hdrs}: {err}"
        assert doc is not None, f"Expected SourceDocument for {hdrs}"


class _FakeUrlopenResp:
    def __init__(self) -> None:
        self.read_arg: int | None = None

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *args: object) -> None:
        pass

    def read(self, size: int = -1) -> bytes:
        self.read_arg = size
        return b"caption-body"


@given("a urllib response returning more bytes than the caption cap")
def given_fake_urlopen(ctx: dict[str, Any]) -> None:
    ctx["fake_resp"] = _FakeUrlopenResp()


@when("_fetch_url_text fetches the caption URL")
def when_fetch_url_text(ctx: dict[str, Any]) -> None:
    with patch(
        "notebookbridge.extractors.media.urllib.request.urlopen",
        return_value=ctx["fake_resp"],
    ):
        ctx["fetched_text"] = MediaTranscriptExtractor._fetch_url_text(  # noqa: SLF001
            "https://example.com/captions.vtt",
            fetcher=None,
        )


@then("response.read is called with _MAX_CAPTION_RESPONSE_BYTES")
def then_read_bounded(ctx: dict[str, Any]) -> None:
    assert ctx["fake_resp"].read_arg == _MAX_CAPTION_RESPONSE_BYTES
    assert ctx["fetched_text"] == "caption-body"


@when('parse_selection_indices parses "1 - 3, 5" for 6 items')
def when_parse_spaced_range(ctx: dict[str, Any]) -> None:
    ctx["indices"] = parse_selection_indices("1 - 3, 5", 6)


@then("it returns zero-based indices 0, 1, 2, 4")
def then_spaced_range_indices(ctx: dict[str, Any]) -> None:
    assert ctx["indices"] == [0, 1, 2, 4]


@given('a JSON podcast transcript containing "-->" in a segment body without MIME type')
def given_json_transcript_with_arrow(ctx: dict[str, Any]) -> None:
    ctx["json_payload"] = json.dumps(
        {
            "segments": [
                {"speaker": "Host", "body": "Transition A --> B"},
            ]
        }
    )


@when("_parse_podcast_transcript_payload parses the payload")
def when_parse_podcast_payload(ctx: dict[str, Any]) -> None:
    extractor = MediaTranscriptExtractor()
    ctx["parsed_transcript"] = extractor._parse_podcast_transcript_payload(  # noqa: SLF001
        ctx["json_payload"],
        mime_type="",
    )


@then("the extracted transcript contains the speaker and segment text")
def then_json_transcript_parsed(ctx: dict[str, Any]) -> None:
    assert ctx["parsed_transcript"] == "Host: Transition A --> B"


@given("an ItemSelectionFilter with max_items set to None")
def given_shared_filter(ctx: dict[str, Any]) -> None:
    ctx["shared_filter"] = ItemSelectionFilter(max_items=None)


@when(
    "expand_youtube_playlist, expand_apple_podcast_show, and expand_vimeo_showcase"
    " run with max_episodes"
)
def when_expand_helpers_run(ctx: dict[str, Any]) -> None:
    extractor = MediaTranscriptExtractor()
    flt: ItemSelectionFilter = ctx["shared_filter"]
    ctx["yt"] = extractor.expand_youtube_playlist(
        "https://www.youtube.com/playlist?list=PL123",
        max_episodes=1,
        selection_filter=flt,
    )
    ctx["apple"] = extractor.expand_apple_podcast_show(
        "https://podcasts.apple.com/us/podcast/demo/id123",
        max_episodes=2,
        selection_filter=flt,
    )
    ctx["vimeo"] = extractor.expand_vimeo_showcase(
        "https://vimeo.com/showcase/12345",
        max_episodes=1,
        selection_filter=flt,
    )


@then("the caller ItemSelectionFilter still has max_items equal to None")
def then_filter_unmutated(ctx: dict[str, Any]) -> None:
    assert ctx["shared_filter"].max_items is None


@then("each expand call respects its own max_episodes limit")
def then_expand_limits_respected(ctx: dict[str, Any]) -> None:
    assert len(ctx["yt"]) == 1
    assert len(ctx["apple"]) == 2
    assert len(ctx["vimeo"]) == 1

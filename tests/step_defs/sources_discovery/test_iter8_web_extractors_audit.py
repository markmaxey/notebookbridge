"""Step definitions for Iteration 8 web routers, dashboard, and extractors audit."""

from __future__ import annotations

import io
import json
import math
from typing import Any
from unittest.mock import patch

import openpyxl
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import DocumentCorruptedError
from notebookbridge.extractors.media import (
    ItemSelectionFilter,
    MediaTranscriptExtractor,
    parse_selection_indices,
)
from notebookbridge.extractors.parsers import (
    DocxParser,
    PDFParser,
    PptxParser,
    XlsxParser,
)
from notebookbridge.extractors.tables import MarkdownTableConverter
from notebookbridge.gui.web_dashboard import (
    EventEmitRequest,
    WebDashboard,
    _sanitize_validation_errors,
)
from notebookbridge.services.event_hub import EventHub
from notebookbridge.services.metrics_service import SystemMetricsCollector

FEATURE_FILE = "../../features/sources_discovery/iter8_web_extractors_audit.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Shared scenario state dictionary."""
    return {}


@scenario(FEATURE_FILE, "Metrics REST endpoint sanitizes non-finite float values")
def test_metrics_rest_sanitizes_non_finite() -> None:
    pass


@scenario(FEATURE_FILE, "Metrics WebSocket sanitizes non-finite float values")
def test_metrics_ws_sanitizes_non_finite() -> None:
    pass


@scenario(FEATURE_FILE, "Status WebSocket unsubscribes on disconnect")
def test_status_ws_unsubscribes_on_disconnect() -> None:
    pass


@scenario(FEATURE_FILE, "EventEmitRequest rejects non-finite floats nested inside tuples")
def test_event_emit_rejects_tuple_nan() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Validation error handler safely serializes bytes and set inputs as HTTP 422",
)
def test_validation_error_sanitizes_bytes_and_sets() -> None:
    pass


@scenario(FEATURE_FILE, "RemoteIngestRequest rejects non-positive max_words")
def test_remote_ingest_rejects_non_positive_max_words() -> None:
    pass


@scenario(FEATURE_FILE, "Dashboard HTML guards metrics rendering and WebSocket JSON parsing")
def test_dashboard_html_guards_js() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "MarkdownTableConverter handles empty rows, pipes, newlines, and nested tables",
)
def test_markdown_table_nested_and_special_chars() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Binary stream helper raises DocumentCorruptedError for non-latin-1 strings",
)
def test_binary_stream_unicode_string_error() -> None:
    pass


@scenario(FEATURE_FILE, "XlsxParser closes loaded workbooks after parsing")
def test_xlsx_parser_closes_workbooks() -> None:
    pass


@scenario(FEATURE_FILE, "parse_selection_indices clamps huge ranges without hanging")
def test_parse_selection_indices_clamps_huge_range() -> None:
    pass


@scenario(FEATURE_FILE, "ItemSelectionFilter wraps malformed ISO date_after errors consistently")
def test_item_selection_filter_malformed_iso_date() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Timedtext XML parser ignores NaN duration without poisoning paragraph breaks",
)
def test_timedtext_xml_nan_duration() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Apple podcast helpers handle malformed bracketed IPv6 URLs gracefully",
)
def test_apple_podcast_malformed_ipv6_url() -> None:
    pass


# --- Metrics REST & WS ---


@given("a SystemMetricsCollector reporting NaN CPU and Infinity RAM")
def given_metrics_nan_inf(ctx: dict[str, Any]) -> None:
    collector = SystemMetricsCollector()
    collector.set_cpu_percent(float("nan"))
    collector.set_ram_usage_mb(float("inf"))
    ctx["dashboard"] = WebDashboard(metrics_collector=collector)


@when("a client requests GET /api/v1/metrics")
def when_get_metrics(ctx: dict[str, Any]) -> None:
    client = TestClient(ctx["dashboard"].app)
    ctx["response"] = client.get("/api/v1/metrics")


@then("the response status is 200 and non-finite metrics are sanitized to 0.0")
def then_metrics_rest_sanitized(ctx: dict[str, Any]) -> None:
    resp = ctx["response"]
    assert resp.status_code == 200
    body = resp.json()
    assert body["cpu_percent"] == 0.0
    assert body["ram_usage_mb"] == 0.0
    assert math.isfinite(body["cpu_percent"])
    assert math.isfinite(body["ram_usage_mb"])


@given("a SystemMetricsCollector reporting -Infinity CPU and NaN RAM")
def given_metrics_neg_inf_nan(ctx: dict[str, Any]) -> None:
    collector = SystemMetricsCollector()
    collector.set_cpu_percent(float("-inf"))
    collector.set_ram_usage_mb(float("nan"))
    ctx["dashboard"] = WebDashboard(metrics_collector=collector)


@when("a client connects to /ws/metrics and receives one frame")
def when_ws_metrics_one_frame(ctx: dict[str, Any]) -> None:
    client = TestClient(ctx["dashboard"].app)
    with client.websocket_connect("/ws/metrics") as ws:
        ctx["frame"] = ws.receive_json()


@then("the WebSocket frame contains finite zero values for CPU and RAM")
def then_metrics_ws_sanitized(ctx: dict[str, Any]) -> None:
    frame = ctx["frame"]
    assert frame["cpu_percent"] == 0.0
    assert frame["ram_usage_mb"] == 0.0


# --- Status WebSocket ---


@given("a WebDashboard app with an EventHub")
def given_dashboard_with_hub(ctx: dict[str, Any]) -> None:
    hub = EventHub()
    ctx["hub"] = hub
    ctx["dashboard"] = WebDashboard(event_hub=hub)


@when("a client connects to /ws/status receives an event and disconnects")
def when_ws_status_connect_receive_disconnect(ctx: dict[str, Any]) -> None:
    hub: EventHub = ctx["hub"]
    client = TestClient(ctx["dashboard"].app)
    with client.websocket_connect("/ws/status") as ws:
        assert hub.subscriber_count == 1
        hub.publish_event_sync("ping", {"ok": True})
        ctx["ws_event"] = ws.receive_json()


@then("the EventHub subscriber count returns to 0")
def then_hub_subscriber_count_zero(ctx: dict[str, Any]) -> None:
    assert ctx["ws_event"]["event_type"] == "ping"
    assert ctx["hub"].subscriber_count == 0


# --- WebDashboard validation & HTML ---


@given("an EventEmitRequest payload containing a NaN float inside a tuple")
def given_tuple_nan_payload(ctx: dict[str, Any]) -> None:
    ctx["payload"] = {"nested": (1.0, float("nan"))}


@when("EventEmitRequest validation runs")
def when_validate_event_emit(ctx: dict[str, Any]) -> None:
    try:
        EventEmitRequest(event_type="test", payload=ctx["payload"])
        ctx["error"] = None
    except (ValidationError, ValueError) as exc:
        ctx["error"] = exc


@then("validation raises a ValueError about non-finite floats")
def then_tuple_nan_rejected(ctx: dict[str, Any]) -> None:
    assert ctx["error"] is not None
    assert "non-finite" in str(ctx["error"]).lower()


@given("a validation error payload containing bytes, sets, and non-finite floats")
def given_dirty_validation_errors(ctx: dict[str, Any]) -> None:
    ctx["dirty_errors"] = [
        {
            "loc": ("body",),
            "msg": "invalid",
            "input": b"\xff\xfe",
            "extra_set": {"a"},
            "extra_fset": frozenset({"b"}),
            "bad_float": float("nan"),
        }
    ]


@when("_sanitize_validation_errors processes the payload")
def when_sanitize_errors(ctx: dict[str, Any]) -> None:
    ctx["sanitized"] = _sanitize_validation_errors(ctx["dirty_errors"])


@then("the resulting payload is strictly JSON-serializable")
def then_errors_json_serializable(ctx: dict[str, Any]) -> None:
    encoded = json.dumps(ctx["sanitized"], allow_nan=False)
    decoded = json.loads(encoded)
    assert decoded[0]["bad_float"] == "nan"
    assert isinstance(decoded[0]["input"], str)
    assert decoded[0]["extra_set"] == ["a"]
    assert decoded[0]["extra_fset"] == ["b"]


@given("a WebDashboard FastAPI test client")
def given_dashboard_client(ctx: dict[str, Any]) -> None:
    ctx["client"] = TestClient(WebDashboard().app)


@when("a client posts /api/v1/jobs/ingest with max_words 0 and -10")
def when_post_invalid_max_words(ctx: dict[str, Any]) -> None:
    client: TestClient = ctx["client"]
    ctx["resp_zero"] = client.post(
        "/api/v1/jobs/ingest",
        json={"target_backend": "local_rag", "max_words": 0},
    )
    ctx["resp_neg"] = client.post(
        "/api/v1/jobs/ingest",
        json={"target_backend": "local_rag", "max_words": -10},
    )


@then("both requests return HTTP 422")
def then_both_422(ctx: dict[str, Any]) -> None:
    assert ctx["resp_zero"].status_code == 422
    assert ctx["resp_neg"].status_code == 422


@when("a client fetches the root dashboard HTML")
def when_fetch_root_html(ctx: dict[str, Any]) -> None:
    ctx["html_resp"] = ctx["client"].get("/")


@then("the HTML uses Number.isFinite for metrics and try/catch around JSON.parse")
def then_html_has_guards(ctx: dict[str, Any]) -> None:
    resp = ctx["html_resp"]
    assert resp.status_code == 200
    body = resp.text
    assert "Number.isFinite(m.cpu_percent)" in body
    assert "Number.isFinite(m.ram_usage_mb)" in body
    assert "ignore malformed status frame" in body
    assert "ignore malformed metrics frame" in body


# --- MarkdownTableConverter ---


@given("HTML containing a table with a nested table, pipe characters, and multiline cells")
def given_nested_html_table(ctx: dict[str, Any]) -> None:
    ctx["html"] = (
        "<table>"
        "<thead><tr><th>Col A|B</th><th>Col 2</th></tr></thead>"
        "<tbody><tr><td>line1\nline2</td>"
        "<td><table><tr><th>In</th></tr><tr><td>Val</td></tr></table></td></tr></tbody>"
        "</table>"
    )


@when("MarkdownTableConverter extracts tables from the HTML")
def when_extract_html_tables(ctx: dict[str, Any]) -> None:
    ctx["tables"] = MarkdownTableConverter.extract_html_tables(ctx["html"])


@then("outer and nested tables are extracted cleanly without leaking nested rows")
def then_tables_clean(ctx: dict[str, Any]) -> None:
    tables: list[str] = ctx["tables"]
    assert len(tables) == 2
    assert r"Col A\|B" in tables[0]
    assert "line1 line2" in tables[0]
    assert "| In |" in tables[1]
    assert "| Val |" in tables[1]


# --- Parsers ---


@given("a document parser receiving a string with non-latin-1 Unicode characters")
def given_unicode_string_source(ctx: dict[str, Any]) -> None:
    ctx["unicode_source"] = "raw content with unicode \u4e2d\u6587 \U0001f680"
    ctx["parsers"] = [DocxParser(), PptxParser(), XlsxParser(), PDFParser()]


@when("the parser attempts to parse the string directly")
def when_parse_unicode_string(ctx: dict[str, Any]) -> None:
    errors: list[Exception] = []
    for parser in ctx["parsers"]:
        try:
            parser.parse(ctx["unicode_source"])
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
    ctx["parser_errors"] = errors


@then("it raises DocumentCorruptedError instead of UnicodeEncodeError")
def then_document_corrupted_error(ctx: dict[str, Any]) -> None:
    errors: list[Exception] = ctx["parser_errors"]
    assert len(errors) == 4
    assert all(isinstance(e, DocumentCorruptedError) for e in errors)


@given("a valid minimal XLSX workbook in bytes")
def given_minimal_xlsx_bytes(ctx: dict[str, Any]) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Sheet1"
    ws.append(["Name", "Value"])
    ws.append(["alpha", 42])
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    ctx["xlsx_bytes"] = buf.getvalue()


@when("XlsxParser parses the workbook")
def when_xlsx_parser_runs(ctx: dict[str, Any]) -> None:
    closed_count = 0
    real_load = openpyxl.load_workbook

    def _tracking_load(*args: Any, **kwargs: Any) -> openpyxl.Workbook:
        nonlocal closed_count
        wb = real_load(*args, **kwargs)
        orig_close = wb.close

        def _tracked_close() -> None:
            nonlocal closed_count
            closed_count += 1
            orig_close()

        wb.close = _tracked_close  # type: ignore[method-assign]
        return wb

    with patch("notebookbridge.extractors.parsers.openpyxl.load_workbook", _tracking_load):
        ctx["doc"] = XlsxParser().parse(ctx["xlsx_bytes"])
    ctx["closed_count"] = closed_count


@then("both data-only and formula workbooks are closed")
def then_workbooks_closed(ctx: dict[str, Any]) -> None:
    assert "alpha" in ctx["doc"].content
    assert ctx["closed_count"] == 2


# --- Media Extractor ---


@given('a selection string "1-999999999" and max_count 5')
def given_huge_selection_range(ctx: dict[str, Any]) -> None:
    ctx["user_input"] = "1-999999999"
    ctx["max_count"] = 5


@when("parse_selection_indices runs")
def when_parse_selection_indices(ctx: dict[str, Any]) -> None:
    ctx["indices"] = parse_selection_indices(ctx["user_input"], ctx["max_count"])


@then("it returns [0, 1, 2, 3, 4] immediately")
def then_indices_clamped(ctx: dict[str, Any]) -> None:
    assert ctx["indices"] == [0, 1, 2, 3, 4]


@given('an ItemSelectionFilter with date_after "2025-13-45T99:00:00"')
def given_malformed_iso_date(ctx: dict[str, Any]) -> None:
    ctx["filter"] = ItemSelectionFilter(date_after="2025-13-45T99:00:00")


@when("get_parsed_date_after is called")
def when_get_parsed_date_after(ctx: dict[str, Any]) -> None:
    try:
        ctx["filter"].get_parsed_date_after()
        ctx["date_error"] = None
    except ValueError as exc:
        ctx["date_error"] = exc


@then("it raises ValueError with the expected format hint")
def then_date_error_has_hint(ctx: dict[str, Any]) -> None:
    assert ctx["date_error"] is not None
    assert "Invalid date_after format" in str(ctx["date_error"])


@given('YouTube timedtext XML where a cue has dur="nan" followed by a gap cue')
def given_timedtext_nan_dur(ctx: dict[str, Any]) -> None:
    ctx["xml"] = (
        "<transcript>"
        '<text start="0.0" dur="nan">First cue</text>'
        '<text start="10.0" dur="1.0">Second cue</text>'
        "</transcript>"
    )


@when("_parse_timedtext_xml parses the XML")
def when_parse_timedtext_xml(ctx: dict[str, Any]) -> None:
    ctx["parsed_xml"] = MediaTranscriptExtractor._parse_timedtext_xml(  # noqa: SLF001
        ctx["xml"],
        include_timestamps=True,
    )


@then("parsing succeeds without crashing or emitting NaN")
def then_timedtext_xml_safe(ctx: dict[str, Any]) -> None:
    out: str = ctx["parsed_xml"]
    assert "First cue" in out
    assert "Second cue" in out
    assert "nan" not in out.lower()


@given('a malformed URL "http://[invalid"')
def given_malformed_ipv6_url(ctx: dict[str, Any]) -> None:
    ctx["bad_url"] = "http://[invalid"


@when("extract_apple_podcast and expand_apple_podcast_show are called")
def when_apple_podcast_called(ctx: dict[str, Any]) -> None:
    ext = MediaTranscriptExtractor()
    ctx["apple_ep"] = ext.extract_apple_podcast(ctx["bad_url"])
    ctx["apple_show"] = ext.expand_apple_podcast_show(ctx["bad_url"])


@then("both return fallback metadata without raising ValueError")
def then_apple_podcast_fallback(ctx: dict[str, Any]) -> None:
    assert ctx["apple_ep"]["title"] == "Episode Title"
    assert len(ctx["apple_show"]) == 3

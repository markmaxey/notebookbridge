"""Step definitions for hostile_inputs_url_temporal_crlf_matrix.feature."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.dynamic_scraper import DynamicWebScraper
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.extractors.media import MediaTranscriptExtractor
from notebookbridge.gui.web_dashboard import WebDashboard
from notebookbridge.services.bundle_optimizer import BundleOptimizer
from notebookbridge.services.notebook_compaction import SingleNotebookCompactionEngine
from notebookbridge.services.redundancy_pruning import RedundancyPruningService
from notebookbridge.services.source_library import (
    SourceFilterCriteria,
    SourceLibraryEntry,
    SourceLibraryService,
    _parse_iso_datetime,
)

_FEATURE = "../../features/processing_targets/hostile_inputs_url_temporal_crlf_matrix.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Shared mutable context for each BDD scenario."""
    return {}


def _make_entry(
    source_id: str,
    title: str,
    original_ts: str,
    processed_ts: str = "2026-01-15T12:00:00Z",
) -> SourceLibraryEntry:
    return SourceLibraryEntry(
        source_id=source_id,
        title=title,
        path=Path(f"{source_id}.md"),
        content_hash="0" * 64,
        logical_hash="1" * 64,
        original_timestamp=original_ts,
        processed_timestamp=processed_ts,
        original_source_location="https://example.com",
        original_content_type="article",
        author="tester",
        tags=(),
        linked_notebooks=("test-nb",),
        word_count=10,
    )


# ---------------------------------------------------------------------------
# Scenario 1: YouTube spoofed URLs
# ---------------------------------------------------------------------------


@scenario(
    _FEATURE,
    "YouTube extractor rejects spoofed subdomains, prefixes, query redirects, userinfo, and "
    "IPv6 hosts",
)
def test_youtube_rejects_spoofed_urls() -> None:
    """Verify spoofed YouTube URLs return None."""


@given(
    "a list of spoofed YouTube URLs using subdomains, prefixes, redirects, userinfo, and "
    "IPv6 literals"
)
def given_spoofed_youtube_urls(ctx: dict[str, Any]) -> None:
    ctx["urls"] = [
        "https://youtube.com.evil.example/watch?v=abcDEF12345",
        "https://evil-youtube.com/watch?v=abcDEF12345",
        "https://example.com/?next=https://youtu.be/abcDEF12345",
        "https://youtube.com@evil.example/watch?v=abcDEF12345",
        "https://[::1]/watch?v=abcDEF12345",
    ]


@when("MediaTranscriptExtractor extracts YouTube IDs from the spoofed URLs")
def when_extract_spoofed_youtube_ids(ctx: dict[str, Any]) -> None:
    ctx["results"] = {u: MediaTranscriptExtractor.extract_youtube_id(u) for u in ctx["urls"]}


@then("every spoofed URL should return None")
def then_all_spoofed_return_none(ctx: dict[str, Any]) -> None:
    for url, vid in ctx["results"].items():
        assert vid is None, f"Expected None for spoofed URL {url!r}, got {vid!r}"


# ---------------------------------------------------------------------------
# Scenario 2: YouTube uppercase valid URLs
# ---------------------------------------------------------------------------


@scenario(
    _FEATURE,
    "YouTube extractor accepts uppercase scheme and host on valid URLs",
)
def test_youtube_accepts_uppercase_valid_urls() -> None:
    """Verify uppercase scheme/host valid YouTube URLs extract the ID."""


@given("valid YouTube URLs with uppercase schemes and hostnames")
def given_uppercase_youtube_urls(ctx: dict[str, Any]) -> None:
    ctx["urls"] = [
        "HTTPS://WWW.YOUTUBE.COM/watch?v=abcDEF12345",
        "HTTPS://YOUTU.BE/abcDEF12345",
        "HTTP://M.YOUTUBE.COM/embed/abcDEF12345",
    ]


@when("MediaTranscriptExtractor extracts YouTube IDs from the valid uppercase URLs")
def when_extract_uppercase_youtube_ids(ctx: dict[str, Any]) -> None:
    ctx["results"] = {u: MediaTranscriptExtractor.extract_youtube_id(u) for u in ctx["urls"]}


@then("every valid uppercase URL should return the expected video ID")
def then_uppercase_return_expected_id(ctx: dict[str, Any]) -> None:
    for url, vid in ctx["results"].items():
        assert vid == "abcDEF12345", f"Expected 'abcDEF12345' for {url!r}, got {vid!r}"


# ---------------------------------------------------------------------------
# Scenario 3: YouTube embedded spoofed IDs in secondary query params
# ---------------------------------------------------------------------------


@scenario(
    _FEATURE,
    "YouTube extractor ignores embedded spoofed IDs inside query parameters on valid hosts",
)
def test_youtube_ignores_embedded_spoofed_ids() -> None:
    """Verify valid YouTube URLs do not extract decoy IDs from query params."""


@given("valid YouTube URLs carrying embedded spoofed IDs in secondary query parameters")
def given_valid_youtube_with_decoy_params(ctx: dict[str, Any]) -> None:
    ctx["urls"] = [
        "https://www.youtube.com/watch?next=/embed/EVIL1234567&v=abcDEF12345",
        "https://youtu.be/abcDEF12345?next=https://evil.example/watch?v=EVIL1234567",
    ]


@when("MediaTranscriptExtractor extracts YouTube IDs from those URLs")
def when_extract_decoy_param_youtube_ids(ctx: dict[str, Any]) -> None:
    ctx["results"] = {u: MediaTranscriptExtractor.extract_youtube_id(u) for u in ctx["urls"]}


@then("every extracted ID should match the real video ID rather than the spoofed ID")
def then_extracted_id_is_real(ctx: dict[str, Any]) -> None:
    for url, vid in ctx["results"].items():
        assert vid == "abcDEF12345", f"Expected 'abcDEF12345' for {url!r}, got {vid!r}"


# ---------------------------------------------------------------------------
# Scenario 4: Vimeo spoofed hosts vs uppercase valid
# ---------------------------------------------------------------------------


@scenario(
    _FEATURE,
    "Vimeo extractor rejects spoofed hosts and accepts uppercase valid Vimeo URLs",
)
def test_vimeo_rejects_spoofed_and_accepts_uppercase() -> None:
    """Verify Vimeo host validation rejects spoofed URLs and accepts uppercase hosts."""


@given("a Vimeo caption map with a real transcript and spoofed plus uppercase Vimeo URLs")
def given_vimeo_spoofed_and_valid(ctx: dict[str, Any]) -> None:
    ctx["vtt_map"] = {
        "123456": "WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nReal Vimeo transcript",
    }
    ctx["spoofed_urls"] = [
        "https://vimeo.com.evil.example/123456",
        "https://evil-vimeo.com/123456",
        "https://example.com/?next=https://vimeo.com/123456",
        "https://vimeo.com@evil.example/123456",
    ]
    ctx["valid_urls"] = [
        "HTTPS://VIMEO.COM/123456",
        "https://player.vimeo.com/video/123456",
    ]


@when("MediaTranscriptExtractor extracts Vimeo captions for each URL")
def when_extract_vimeo_captions(ctx: dict[str, Any]) -> None:
    extractor = MediaTranscriptExtractor()
    ctx["spoofed_results"] = {
        u: extractor.extract_vimeo_captions(u, vtt_data=ctx["vtt_map"]) for u in ctx["spoofed_urls"]
    }
    ctx["valid_results"] = {
        u: extractor.extract_vimeo_captions(u, vtt_data=ctx["vtt_map"]) for u in ctx["valid_urls"]
    }


@then("spoofed Vimeo URLs should not return the real transcript")
def then_spoofed_vimeo_blocked(ctx: dict[str, Any]) -> None:
    for url, text in ctx["spoofed_results"].items():
        assert "Real Vimeo transcript" not in text, (
            f"Spoofed Vimeo URL {url!r} leaked transcript: {text!r}"
        )


@then("uppercase valid Vimeo URLs should return the real transcript")
def then_valid_vimeo_accepted(ctx: dict[str, Any]) -> None:
    for url, text in ctx["valid_results"].items():
        assert "Real Vimeo transcript" in text, (
            f"Valid Vimeo URL {url!r} failed to extract transcript: {text!r}"
        )


# ---------------------------------------------------------------------------
# Scenario 5: DynamicWebScraper URL validation
# ---------------------------------------------------------------------------


@scenario(
    _FEATURE,
    "DynamicWebScraper URL validation rejects non-HTTP schemes and empty hosts",
)
def test_dynamic_scraper_rejects_hostile_urls() -> None:
    """Verify DynamicWebScraper rejects non-HTTP schemes and missing hosts."""


@given("hostile URLs with javascript, file, and missing-host patterns")
def given_hostile_scraper_urls(ctx: dict[str, Any]) -> None:
    ctx["urls"] = [
        "javascript:alert(1)",
        "file:///etc/passwd",
        "https:///nohost",
        "",
        "   ",
    ]


@when("DynamicWebScraper validates each URL")
def when_dynamic_scraper_validates(ctx: dict[str, Any]) -> None:
    scraper = DynamicWebScraper()
    outcomes: dict[str, str] = {}
    for url in ctx["urls"]:
        try:
            scraper._validate_url(url)  # noqa: SLF001
            outcomes[url] = "accepted"
        except ValidationError:
            outcomes[url] = "rejected"
    ctx["outcomes"] = outcomes


@then("every hostile URL should raise ValidationError")
def then_all_hostile_scraper_urls_rejected(ctx: dict[str, Any]) -> None:
    for url, status in ctx["outcomes"].items():
        assert status == "rejected", f"Expected ValidationError for {url!r}, got {status}"


# ---------------------------------------------------------------------------
# Scenario 6: EventEmitRequest hostile JSON shapes & scalars
# ---------------------------------------------------------------------------


@scenario(
    _FEATURE,
    "EventEmitRequest rejects non-object JSON roots, wrong payload types, and blank event types",
)
def test_web_dashboard_rejects_hostile_json_shapes() -> None:
    """Verify /api/v1/events/emit rejects non-object roots, bad types, and blank event_type."""


@given("a WebDashboard test client")
def given_web_dashboard_client(ctx: dict[str, Any]) -> None:
    dashboard = WebDashboard()
    ctx["client"] = TestClient(dashboard.app)


@when("hostile scalar and non-object JSON payloads are posted to the events emit endpoint")
def when_post_hostile_json_shapes(ctx: dict[str, Any]) -> None:
    client: TestClient = ctx["client"]
    raw_bodies = [
        "[]",
        "null",
        "true",
        "false",
        '""',
        '"   "',
        '{"event_type": "", "payload": {}}',
        '{"event_type": "   ", "payload": {}}',
        '{"event_type": "ok", "payload": []}',
        '{"event_type": "ok", "payload": null}',
        '{"event_type": "ok", "payload": true}',
    ]
    ctx["responses"] = [
        (
            body,
            client.post(
                "/api/v1/events/emit",
                content=body,
                headers={"Content-Type": "application/json"},
            ).status_code,
        )
        for body in raw_bodies
    ]


@then("every invalid payload should return HTTP 422")
def then_all_invalid_return_422(ctx: dict[str, Any]) -> None:
    for body, status_code in ctx["responses"]:
        assert status_code == 422, f"Expected 422 for {body!r}, got {status_code}"


# ---------------------------------------------------------------------------
# Scenario 7: NaN / Infinity JSON scalars
# ---------------------------------------------------------------------------


@scenario(
    _FEATURE,
    "EventEmitRequest rejects NaN and Infinity JSON scalars without returning HTTP 500",
)
def test_web_dashboard_handles_nan_infinity() -> None:
    """Verify NaN/Infinity/-Infinity do not cause HTTP 500."""


@when(
    "raw JSON payloads containing NaN, Infinity, or -Infinity are posted to the events emit "
    "endpoint"
)
def when_post_nan_infinity(ctx: dict[str, Any]) -> None:
    client: TestClient = ctx["client"]
    raw_bodies = [
        '{"event_type": "metric", "payload": {"x": NaN}}',
        '{"event_type": "metric", "payload": {"x": Infinity}}',
        '{"event_type": "metric", "payload": {"x": -Infinity}}',
    ]
    statuses: list[tuple[str, int]] = []
    for body in raw_bodies:
        resp = client.post(
            "/api/v1/events/emit",
            content=body,
            headers={"Content-Type": "application/json"},
        )
        statuses.append((body, resp.status_code))
    ctx["nan_statuses"] = statuses


@then("no request should return HTTP 500")
def then_no_nan_500(ctx: dict[str, Any]) -> None:
    for body, status_code in ctx["nan_statuses"]:
        assert status_code in (400, 422), (
            f"Expected 400 or 422 for non-compliant JSON {body!r}, got {status_code}"
        )


# ---------------------------------------------------------------------------
# Scenario 8: Deeply nested dicts & unicode control chars
# ---------------------------------------------------------------------------


@scenario(
    _FEATURE,
    "EventEmitRequest handles deeply nested dicts and unicode control characters safely",
)
def test_web_dashboard_handles_nested_and_unicode_controls() -> None:
    """Verify deeply nested dicts and Unicode control chars do not crash emit_event."""


@when(
    "a deeply nested dict payload and unicode control character payloads are posted to the "
    "events emit endpoint"
)
def when_post_nested_and_controls(ctx: dict[str, Any]) -> None:
    client: TestClient = ctx["client"]
    nested: dict[str, Any] = {"leaf": "ok"}
    for idx in range(50):
        nested = {f"k{idx}": nested}

    cases = [
        ("nested_50", {"event_type": "deep", "payload": nested}),
        (
            "ctrl_in_payload",
            {"event_type": "ctrl", "payload": {"text": "a\u200bb\ufeffc\u202ed"}},
        ),
        (
            "ctrl_in_event_type",
            {"event_type": "\u200b\ufeff\u202e", "payload": {}},
        ),
    ]
    ctx["ctrl_results"] = [
        (name, client.post("/api/v1/events/emit", json=body).status_code) for name, body in cases
    ]


@then("the endpoint should handle them without HTTP 500 errors")
def then_nested_and_controls_no_500(ctx: dict[str, Any]) -> None:
    for name, status_code in ctx["ctrl_results"]:
        assert status_code != 500, f"Case {name!r} returned HTTP 500"


# ---------------------------------------------------------------------------
# Scenario 9: RedundancyPruningService single-doc mixed line endings & BOM
# ---------------------------------------------------------------------------


@scenario(
    _FEATURE,
    "RedundancyPruningService deduplicate_paragraphs normalizes mixed line endings and BOM",
)
def test_redundancy_pruning_normalizes_mixed_line_endings() -> None:
    """Verify single-doc deduplicate_paragraphs handles CRLF, bare CR, U+2028/U+2029, and BOM."""


@given(
    "a document containing CRLF, bare CR, Unicode line separators, and a leading BOM "
    "duplicate paragraph"
)
def given_mixed_crlf_doc(ctx: dict[str, Any]) -> None:
    content = (
        "\ufeffAlpha beta gamma delta epsilon.\r\n\r\n"
        "Alpha beta gamma delta epsilon.\r\r"
        "Line one here\rLine two here\u2028Line three here\u2029\u2029"
        "Final distinct paragraph here."
    )
    ctx["doc"] = SourceDocument(id="d1", title="Mixed", content=content)


@when("RedundancyPruningService deduplicates paragraphs within the document")
def when_dedup_single_doc(ctx: dict[str, Any]) -> None:
    svc = RedundancyPruningService()
    ctx["result_doc"] = svc.deduplicate_paragraphs(ctx["doc"])


@then(
    "duplicate paragraphs should be collapsed and no CR or Unicode line separator or BOM "
    "should remain"
)
def then_single_doc_normalized(ctx: dict[str, Any]) -> None:
    out = ctx["result_doc"].content
    assert out.count("Alpha beta gamma delta epsilon") == 1, f"Duplicate remained: {out!r}"
    assert "\r" not in out, f"CR remained: {out!r}"
    assert "\u2028" not in out, f"U+2028 remained: {out!r}"
    assert "\u2029" not in out, f"U+2029 remained: {out!r}"
    assert "\ufeff" not in out, f"BOM remained: {out!r}"


# ---------------------------------------------------------------------------
# Scenario 10: RedundancyPruningService cross-doc mixed line endings & BOM
# ---------------------------------------------------------------------------


@scenario(
    _FEATURE,
    "RedundancyPruningService deduplicate_paragraphs_across_documents normalizes mixed line "
    "endings and BOM",
)
def test_redundancy_pruning_across_docs_normalizes_line_endings() -> None:
    """Verify cross-doc deduplicate_paragraphs normalizes CRLF, bare CR, and BOM."""


@given("two documents sharing a paragraph with differing CRLF, bare CR, and leading BOM prefixes")
def given_two_mixed_docs(ctx: dict[str, Any]) -> None:
    ctx["docs"] = [
        SourceDocument(
            id="d1",
            title="Doc 1",
            content=(
                "\ufeffShared paragraph across two docs.\r\n\r\nUnique first line.\rSecond line."
            ),
        ),
        SourceDocument(
            id="d2",
            title="Doc 2",
            content="Shared paragraph across two docs.\r\rUnique second document body.",
        ),
    ]


@when("RedundancyPruningService deduplicates paragraphs across both documents")
def when_dedup_across_docs(ctx: dict[str, Any]) -> None:
    svc = RedundancyPruningService()
    ctx["result_docs"] = svc.deduplicate_paragraphs_across_documents(ctx["docs"])


@then(
    "the duplicate paragraph should be removed from the second document and no CR or BOM "
    "should remain"
)
def then_across_docs_normalized(ctx: dict[str, Any]) -> None:
    d1, d2 = ctx["result_docs"]
    assert "Shared paragraph across two docs" in d1.content
    assert "Shared paragraph across two docs" not in d2.content
    for d in (d1, d2):
        assert "\r" not in d.content, f"CR remained in {d.id}: {d.content!r}"
        assert "\ufeff" not in d.content, f"BOM remained in {d.id}: {d.content!r}"


# ---------------------------------------------------------------------------
# Scenario 11: BundleOptimizer mixed CRLF / bare CR / Unicode line separators
# ---------------------------------------------------------------------------


@scenario(
    _FEATURE,
    "BundleOptimizer normalizes mixed CRLF and bare CR line endings in consolidated bundles",
)
def test_bundle_optimizer_normalizes_line_endings() -> None:
    """Verify BundleOptimizer normalizes CRLF, bare CR, U+2028, and U+2029."""


@given("source documents containing CRLF, bare CR, and Unicode line separators")
def given_bundle_mixed_docs(ctx: dict[str, Any]) -> None:
    ctx["docs"] = [
        SourceDocument(
            id="b1",
            title="First\r\nTitle",
            content="\ufeffLine A\r\nLine B\rLine C\u2028Line D\u2029Line E",
        )
    ]


@when("BundleOptimizer creates consolidated bundles")
def when_bundle_optimizer_runs(ctx: dict[str, Any]) -> None:
    optimizer = BundleOptimizer()
    ctx["bundles"] = optimizer.create_optimal_bundles(ctx["docs"])


@then("no bundle content should contain CR or Unicode line separator characters")
def then_bundles_normalized(ctx: dict[str, Any]) -> None:
    assert len(ctx["bundles"]) == 1
    out = ctx["bundles"][0].content
    assert "\r" not in out, f"CR remained in bundle: {out!r}"
    assert "\u2028" not in out, f"U+2028 remained in bundle: {out!r}"
    assert "\u2029" not in out, f"U+2029 remained in bundle: {out!r}"
    assert "\ufeff" not in out, f"BOM remained in bundle: {out!r}"


# ---------------------------------------------------------------------------
# Scenario 12: SingleNotebookCompactionEngine strip_boilerplate mixed endings & BOM
# ---------------------------------------------------------------------------


@scenario(
    _FEATURE,
    "SingleNotebookCompactionEngine strip_boilerplate normalizes mixed line endings and "
    "BOM-prefixed boilerplate",
)
def test_compaction_strip_boilerplate_normalizes_line_endings_and_bom() -> None:
    """Verify strip_boilerplate handles CRLF, bare CR, U+2028/U+2029, and BOM boilerplate."""


@given(
    "raw text containing CRLF, bare CR, Unicode line separators, and BOM-prefixed boilerplate lines"
)
def given_compaction_raw_text(ctx: dict[str, Any]) -> None:
    ctx["raw"] = (
        "\ufeffCookie policy\r\n"
        "Substantive article line one.\r"
        "Substantive article line two.\u2028"
        "Privacy policy\u2029"
        "Substantive article line three."
    )


@when("SingleNotebookCompactionEngine strips boilerplate from the text")
def when_strip_boilerplate(ctx: dict[str, Any]) -> None:
    engine = SingleNotebookCompactionEngine()
    ctx["cleaned"] = engine.strip_boilerplate(ctx["raw"])


@then(
    "the cleaned output should exclude the boilerplate and contain no CR or Unicode line "
    "separator or BOM"
)
def then_cleaned_output_normalized(ctx: dict[str, Any]) -> None:
    out = ctx["cleaned"]
    assert "Cookie policy" not in out, f"BOM boilerplate leaked: {out!r}"
    assert "Privacy policy" not in out, f"Boilerplate leaked: {out!r}"
    assert "Substantive article line one." in out
    assert "\r" not in out, f"CR remained: {out!r}"
    assert "\u2028" not in out, f"U+2028 remained: {out!r}"
    assert "\u2029" not in out, f"U+2029 remained: {out!r}"
    assert "\ufeff" not in out, f"BOM remained: {out!r}"


# ---------------------------------------------------------------------------
# Scenario 13: Source library date-only vs datetime boundaries
# ---------------------------------------------------------------------------


@scenario(
    _FEATURE,
    "Source library date range validation compares date-only and datetime boundaries accurately",
)
def test_source_library_date_vs_datetime_boundaries() -> None:
    """Verify date-only vs datetime boundaries behave consistently."""


@given("date-only and datetime filter boundary pairs for the source library")
def given_date_boundary_pairs(ctx: dict[str, Any]) -> None:
    ctx["entries"] = [
        _make_entry("s1", "Midnight", "2026-01-10T00:00:00"),
        _make_entry("s2", "Date Only", "2026-01-10"),
        _make_entry("s3", "Late Night", "2026-01-10T23:59:59"),
    ]
    ctx["valid_criteria"] = [
        SourceFilterCriteria(original_start="2026-01-10", original_end="2026-01-10T00:00:00"),
        SourceFilterCriteria(original_start="2026-01-10T00:00:01", original_end="2026-01-10"),
    ]
    ctx["invalid_criteria"] = SourceFilterCriteria(
        original_start="2026-01-11",
        original_end="2026-01-10T23:59:59",
    )


@when("SourceLibraryService validates and filters against those boundaries")
def when_source_library_validates_boundaries(ctx: dict[str, Any]) -> None:
    svc = SourceLibraryService()
    ctx["valid_results"] = [svc.filter_and_sort(ctx["entries"], c) for c in ctx["valid_criteria"]]
    try:
        svc.filter_and_sort(ctx["entries"], ctx["invalid_criteria"])
        ctx["invalid_raised"] = False
    except ValidationError:
        ctx["invalid_raised"] = True


@then(
    "same-day boundaries should pass and strictly inverted boundaries should raise ValidationError"
)
def then_boundaries_accurate(ctx: dict[str, Any]) -> None:
    midnight_only = ctx["valid_results"][0]
    assert {e.source_id for e in midnight_only} == {"s1", "s2"}
    after_midnight = ctx["valid_results"][1]
    assert {e.source_id for e in after_midnight} == {"s3"}
    assert ctx["invalid_raised"] is True


# ---------------------------------------------------------------------------
# Scenario 14: Opposite UTC offsets & DST transitions
# ---------------------------------------------------------------------------


@scenario(
    _FEATURE,
    "Source library handles opposite UTC offsets and DST transitions when filtering and sorting",
)
def test_source_library_utc_offsets_and_dst() -> None:
    """Verify opposite UTC offsets and DST transitions compare and sort by true instant."""


@given("source library entries with opposite UTC offsets and DST transition timestamps")
def given_offset_and_dst_entries(ctx: dict[str, Any]) -> None:
    ctx["entries"] = [
        # 2026-01-10T02:00:00+05:00 == 2026-01-09T21:00:00Z (EARLIER!)
        _make_entry("plus5", "Plus Five", "2026-01-10T02:00:00+05:00"),
        # 2026-01-09T22:00:00Z (LATER!)
        _make_entry("utc22", "UTC 22", "2026-01-09T22:00:00Z"),
        # DST spring-forward: 01:30-05:00 == 06:30Z, 03:30-04:00 == 07:30Z
        _make_entry("dst_before", "DST Before", "2026-03-08T01:30:00-05:00"),
        _make_entry("dst_after", "DST After", "2026-03-08T03:30:00-04:00"),
    ]


@when("SourceLibraryService filters and sorts those entries by original_timestamp")
def when_filter_and_sort_offsets(ctx: dict[str, Any]) -> None:
    svc = SourceLibraryService()
    ctx["filtered_offset"] = svc.filter_and_sort(
        ctx["entries"],
        SourceFilterCriteria(
            original_start="2026-01-10T02:00:00+05:00",
            original_end="2026-01-09T22:00:00Z",
            sort_by="original_timestamp",
            descending=True,
        ),
    )
    ctx["filtered_dst"] = svc.filter_and_sort(
        ctx["entries"],
        SourceFilterCriteria(
            original_start="2026-03-08T06:00:00Z",
            original_end="2026-03-08T08:00:00Z",
            sort_by="original_timestamp",
            descending=False,
        ),
    )


@then("filtering and descending sort order should reflect true UTC instants")
def then_utc_instants_respected(ctx: dict[str, Any]) -> None:
    offset_ids = [e.source_id for e in ctx["filtered_offset"]]
    assert offset_ids == ["utc22", "plus5"], (
        f"Expected ['utc22', 'plus5'] by true UTC instant descending, got {offset_ids}"
    )
    dst_ids = [e.source_id for e in ctx["filtered_dst"]]
    assert dst_ids == ["dst_before", "dst_after"], f"Expected DST order, got {dst_ids}"


# ---------------------------------------------------------------------------
# Scenario 15: Leap-day valid vs invalid
# ---------------------------------------------------------------------------


@scenario(
    _FEATURE,
    "Source library temporal parser accepts valid leap-day and rejects invalid leap-day safely",
)
def test_source_library_leap_day_matrix() -> None:
    """Verify valid 2024-02-29 parses cleanly while invalid 2026-02-29 returns None safely."""


@given("valid leap-day 2024-02-29 and invalid leap-day 2026-02-29 strings")
def given_leap_day_strings(ctx: dict[str, Any]) -> None:
    ctx["valid_leap"] = "2024-02-29"
    ctx["invalid_leap"] = "2026-02-29"


@when("the source library parses and filters against leap-day boundaries")
def when_parse_and_filter_leap_days(ctx: dict[str, Any]) -> None:
    ctx["parsed_valid"] = _parse_iso_datetime(ctx["valid_leap"])
    ctx["parsed_invalid"] = _parse_iso_datetime(ctx["invalid_leap"])
    svc = SourceLibraryService()
    entries = [
        _make_entry("leap24", "Leap 2024", "2024-02-29"),
        _make_entry("bad26", "Bad 2026", "2026-02-29"),
    ]
    ctx["leap_matches"] = svc.filter_and_sort(
        entries,
        SourceFilterCriteria(original_start="2024-02-28", original_end="2024-03-01"),
    )
    ctx["bad_filter_matches"] = svc.filter_and_sort(
        entries,
        SourceFilterCriteria(original_start="2026-02-28", original_end="2026-02-29"),
    )


@then("2024-02-29 should parse and match while 2026-02-29 should fail parsing without crashing")
def then_leap_days_handled(ctx: dict[str, Any]) -> None:
    parsed_valid = ctx["parsed_valid"]
    assert isinstance(parsed_valid, datetime)
    assert (parsed_valid.year, parsed_valid.month, parsed_valid.day) == (2024, 2, 29)
    assert ctx["parsed_invalid"] is None
    assert [e.source_id for e in ctx["leap_matches"]] == ["leap24"]
    assert isinstance(ctx["bad_filter_matches"], list)
    assert UTC is not None

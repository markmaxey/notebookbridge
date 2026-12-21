"""BDD step definitions for CAP-40 to CAP-42 low-coverage adapter and service fault edge cases."""

from __future__ import annotations

import imaplib
import json
import urllib.error
from datetime import UTC, datetime
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import httpx
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.gmail_scraper import (
    GmailAttachmentScraper,
    GmailAuthenticationError,
    GmailConnectionError,
)
from notebookbridge.extractors.media import (
    ItemSelectionFilter,
    MediaTranscriptExtractor,
    parse_selection_indices,
    prompt_item_selection,
)
from notebookbridge.services.ast_security_service import ASTSecurityService
from notebookbridge.services.media_discovery import MediaDiscoveryService

if TYPE_CHECKING:
    from pathlib import Path

FEATURE = "../../features/sources_discovery/cap40_42_low_coverage_faults.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


# ---------------------------------------------------------------------------
# MediaDiscoveryService scenarios
# ---------------------------------------------------------------------------


@scenario(FEATURE, "Media discovery ignores blank queries and non-positive limits")
def test_media_discovery_blank_and_non_positive() -> None:
    pass


@scenario(FEATURE, "YouTube search falls back to anchor extraction on corrupt ytInitialData JSON")
def test_youtube_corrupt_yt_initial_data_fallback() -> None:
    pass


@scenario(
    FEATURE,
    "YouTube renderer parsing skips missing videoId and tolerates malformed nested metadata",
)
def test_youtube_renderer_malformed_nested() -> None:
    pass


@scenario(
    FEATURE,
    "Vimeo search tolerates corrupt JSON, invalid JSON-LD, and extracts fallback anchor links",
)
def test_vimeo_malformed_payloads() -> None:
    pass


@scenario(FEATURE, "iTunes podcast search skips corrupt JSON and malformed result entries")
def test_itunes_malformed_json() -> None:
    pass


@scenario(
    FEATURE,
    "Podcast RSS expansion handles empty XML, malformed XML, missing channel, and sparse items",
)
def test_rss_malformed_and_sparse() -> None:
    pass


@scenario(
    FEATURE,
    "Media discovery isolates HTTP, OS timeout, and ValueError failures across platforms",
)
def test_media_discovery_error_isolation() -> None:
    pass


@scenario(
    FEATURE,
    "Expand playlist or feed handles blank URL, non-positive cap, inline XML, "
    "and collection routing",
)
def test_expand_playlist_or_feed_routing() -> None:
    pass


# ---------------------------------------------------------------------------
# GmailAttachmentScraper scenarios
# ---------------------------------------------------------------------------


@scenario(FEATURE, "Gmail scraper wraps IMAP and socket failures into domain exceptions")
def test_gmail_connect_domain_exceptions() -> None:
    pass


@scenario(FEATURE, "Gmail scraper disconnect suppresses client errors and clears client handle")
def test_gmail_disconnect_suppresses_errors() -> None:
    pass


@scenario(FEATURE, "Gmail scraper select_folder auto-connects and retries unquoted folder name")
def test_gmail_select_folder_retry() -> None:
    pass


@scenario(
    FEATURE,
    "Gmail scraper fetch_attachments skips malformed fetch tuples and respects limit",
)
def test_gmail_fetch_attachments_malformed_and_limit() -> None:
    pass


@scenario(
    FEATURE,
    "Gmail scraper parse_raw_email handles headerless MIME and HTML-only include_body false",
)
def test_gmail_parse_headerless_and_html_only() -> None:
    pass


@scenario(FEATURE, "Gmail scraper parse_raw_email survives unknown charset declarations")
def test_gmail_parse_unknown_charset() -> None:
    pass


@scenario(
    FEATURE,
    "Gmail scraper parse_raw_email handles capitalized Attachment disposition and bad UTF-8 bytes",
)
def test_gmail_parse_capitalized_attachment_and_bad_utf8() -> None:
    pass


# ---------------------------------------------------------------------------
# MediaTranscriptExtractor scenarios
# ---------------------------------------------------------------------------


@scenario(
    FEATURE,
    "YouTube ID extraction validates short URLs and parses mobile and youtu.be variants",
)
def test_youtube_id_validation() -> None:
    pass


@scenario(
    FEATURE,
    "YouTube transcript extraction handles escaped captionTracks, ASR warnings, "
    "corrupt XML, and errors",
)
def test_youtube_transcript_faults() -> None:
    pass


@scenario(
    FEATURE,
    "Podcast RSS extraction handles corrupt XML, failing transcript links, and inline transcripts",
)
def test_podcast_rss_faults() -> None:
    pass


@scenario(
    FEATURE,
    "Caption payload parser tolerates corrupt JSON, invalid cue timestamps, and non-dict segments",
)
def test_caption_payload_faults() -> None:
    pass


@scenario(
    FEATURE,
    "ItemSelectionFilter date_after parser handles valid formats and rejects malformed values",
)
def test_item_selection_filter_date_after() -> None:
    pass


@scenario(
    FEATURE,
    "Media filter_items tolerates malformed pub_date strings including T-containing "
    "and invalid calendar dates",
)
def test_filter_items_malformed_pub_date() -> None:
    pass


@scenario(FEATURE, "Media filter_items with title_pattern tolerates None or missing titles")
def test_filter_items_none_title() -> None:
    pass


@scenario(
    FEATURE,
    "Interactive selection parsing handles out-of-range inputs, EOFError, and empty selections",
)
def test_interactive_selection_faults() -> None:
    pass


@scenario(
    FEATURE,
    "Vimeo caption and showcase extractors handle missing keys and default placeholders",
)
def test_vimeo_extractors_fallbacks() -> None:
    pass


# ---------------------------------------------------------------------------
# ASTSecurityService scenarios
# ---------------------------------------------------------------------------


@scenario(FEATURE, "ASTSecurityService handles blank code and syntax errors cleanly")
def test_ast_blank_and_syntax_error() -> None:
    pass


@scenario(FEATURE, "ASTSecurityService respects blanket and rule-specific nosec suppressions")
def test_ast_nosec_suppressions() -> None:
    pass


@scenario(
    FEATURE,
    "ASTSecurityService detects security findings and ignores safe or incomplete call shapes",
)
def test_ast_findings_and_safe_shapes() -> None:
    pass


@scenario(FEATURE, "ASTSecurityService handles nonexistent file paths safely")
def test_ast_nonexistent_file() -> None:
    pass


@scenario(
    FEATURE,
    "ASTSecurityService run_remediation handles long code strings and null bytes safely",
)
def test_ast_run_remediation_long_and_null() -> None:
    pass


@scenario(
    FEATURE,
    "ASTSecurityService run_remediation supports directory and dict targets with auto_fix",
)
def test_ast_run_remediation_dir_and_dict() -> None:
    pass


# ===========================================================================
# Step definitions: MediaDiscoveryService
# ===========================================================================


@given("a MediaDiscoveryService with a recording fetcher")
def given_media_service_recording(ctx: dict[str, Any]) -> None:
    calls: list[str] = []

    def recorder(url: str) -> str:
        calls.append(url)
        return ""

    ctx["service"] = MediaDiscoveryService()
    ctx["calls"] = calls
    ctx["fetcher"] = recorder


@when("searching public media with blank query or non-positive max_results")
def when_search_blank_or_zero(ctx: dict[str, Any]) -> None:
    svc: MediaDiscoveryService = ctx["service"]
    fetcher = ctx["fetcher"]
    ctx["results"] = [
        svc.search_public_media("   ", fetcher=fetcher),
        svc.search_public_media("python", max_results=0, fetcher=fetcher),
        svc.search_public_media("python", max_results=-5, fetcher=fetcher),
    ]


@then("no HTTP fetch is attempted and an empty list is returned")
def then_no_fetch_empty(ctx: dict[str, Any]) -> None:
    assert ctx["calls"] == []
    assert all(res == [] for res in ctx["results"])


@given(
    "a MediaDiscoveryService with a fetcher returning corrupt ytInitialData and valid watch links"
)
def given_yt_corrupt_html(ctx: dict[str, Any]) -> None:
    html = (
        "<script>var ytInitialData = {invalid json;</script>"
        '<a href="/watch?v=abc12345678">First Video</a>'
        '<a href="/watch?v=abc12345678">Duplicate Video</a>'
        '<a href="/about">Unrelated Link</a>'
        '<a href="https://youtu.be/xyz98765432"></a>'
    )
    ctx["service"] = MediaDiscoveryService()
    ctx["fetcher"] = lambda _url: html


@when('searching public media on "youtube" for "python"')
def when_search_youtube(ctx: dict[str, Any]) -> None:
    ctx["items"] = ctx["service"].search_public_media(
        "python", platform="youtube", fetcher=ctx["fetcher"]
    )


@then("valid YouTube video items are extracted via anchor fallback")
def then_yt_anchor_fallback(ctx: dict[str, Any]) -> None:
    items = ctx["items"]
    assert len(items) == 2
    assert items[0].item_id == "abc12345678"
    assert items[0].title == "First Video"
    assert items[1].item_id == "xyz98765432"
    assert items[1].title == "YouTube Video xyz98765432"


@given("a MediaDiscoveryService with ytInitialData containing malformed and valid videoRenderers")
def given_yt_malformed_renderers(ctx: dict[str, Any]) -> None:
    payload = {
        "contents": [
            {"videoRenderer": {"videoId": "", "title": {"simpleText": "No ID"}}},
            {
                "videoRenderer": {
                    "videoId": "valid123456",
                    "title": {"runs": [{"text": "Run "}, {"text": "Title"}]},
                    "lengthText": "not-a-dict",
                    "detailedMetadataSnippets": [{"snippetText": {"simpleText": "Snippet desc"}}],
                    "thumbnail": {"thumbnails": [{"url": "https://img.example/1.jpg"}]},
                }
            },
            {
                "videoRenderer": {
                    "videoId": "valid123456",
                    "title": {"simpleText": "Duplicate ID"},
                }
            },
        ]
    }
    html = f"<script>var ytInitialData = {json.dumps(payload)};</script>"
    ctx["service"] = MediaDiscoveryService()
    ctx["fetcher"] = lambda _url: html


@when('searching public media on "youtube" for "ml"')
def when_search_youtube_ml(ctx: dict[str, Any]) -> None:
    ctx["items"] = ctx["service"].search_public_media(
        "ml", platform="youtube", fetcher=ctx["fetcher"]
    )


@then("only the valid videoRenderer is returned with fallback metadata")
def then_only_valid_yt_renderer(ctx: dict[str, Any]) -> None:
    items = ctx["items"]
    assert len(items) == 1
    assert items[0].item_id == "valid123456"
    assert items[0].title == "Run Title"
    assert items[0].duration_label == ""
    assert items[0].description == "Snippet desc"
    assert items[0].thumbnail_url == "https://img.example/1.jpg"


@given(
    "a MediaDiscoveryService with malformed Vimeo JSON and HTML containing "
    "broken JSON-LD plus valid links"
)
def given_vimeo_malformed(ctx: dict[str, Any]) -> None:
    ctx["service"] = MediaDiscoveryService()
    ctx["payloads"] = [
        "{not valid json",
        '{"data": ["not-a-dict", {"name": "No URL or ID"}]}',
        (
            '<script type="application/ld+json">{broken json</script>'
            '<script type="application/ld+json"></script>'
            '<a href="https://vimeo.com/123456">Design Talk</a>'
            '<a href="https://vimeo.com/123456">Duplicate Talk</a>'
            '<a href="https://vimeo.com/channels/staff">Channel</a>'
        ),
        (
            '<script type="application/ld+json">'
            '[{"url": "https://vimeo.com/999888", "name": "LD Video", "uploadDate": "2026-01-01"}]'
            "</script>"
        ),
    ]


@when('searching public media on "vimeo" for "design"')
def when_search_vimeo(ctx: dict[str, Any]) -> None:
    svc: MediaDiscoveryService = ctx["service"]
    ctx["vimeo_results"] = [
        svc.search_public_media("design", platform="vimeo", fetcher=lambda _u, p=p: p)
        for p in ctx["payloads"]
    ]


@then("valid Vimeo items are recovered without raising exceptions")
def then_vimeo_recovered(ctx: dict[str, Any]) -> None:
    res = ctx["vimeo_results"]
    assert res[0] == []
    assert res[1] == []
    assert len(res[2]) == 1
    assert res[2][0].item_id == "123456"
    assert res[2][0].title == "Design Talk"
    assert len(res[3]) == 1
    assert res[3][0].item_id == "999888"
    assert res[3][0].title == "LD Video"


@given("a MediaDiscoveryService with corrupt and partially malformed iTunes podcast JSON payloads")
def given_itunes_malformed(ctx: dict[str, Any]) -> None:
    ctx["service"] = MediaDiscoveryService()
    ctx["payloads"] = [
        "{corrupt",
        '["list-root"]',
        '{"results": "not-a-list"}',
        json.dumps(
            {
                "results": [
                    "not-a-dict",
                    {"collectionName": "Missing URL"},
                    {
                        "feedUrl": "https://feeds.example/hist.xml",
                        "collectionId": 42,
                        "collectionName": "History Cast",
                        "trackCount": "ten",
                        "primaryGenreName": "History",
                    },
                ]
            }
        ),
    ]


@when('searching public media on "podcast" for "history"')
def when_search_podcast(ctx: dict[str, Any]) -> None:
    svc: MediaDiscoveryService = ctx["service"]
    ctx["pod_results"] = [
        svc.search_public_media("history", platform="podcast", fetcher=lambda _u, p=p: p)
        for p in ctx["payloads"]
    ]


@then("only well-formed podcast feed entries are returned")
def then_only_valid_podcast(ctx: dict[str, Any]) -> None:
    res = ctx["pod_results"]
    assert res[0] == []
    assert res[1] == []
    assert res[2] == []
    assert len(res[3]) == 1
    assert res[3][0].item_id == "42"
    assert res[3][0].title == "History Cast"
    assert res[3][0].duration_label == ""


@given("a MediaDiscoveryService receiving empty, malformed, channelless, and sparse RSS XML feeds")
def given_rss_edge_payloads(ctx: dict[str, Any]) -> None:
    ctx["service"] = MediaDiscoveryService()
    ctx["feeds"] = [
        "   ",
        "<rss><broken>",
        "<rss><item><description>&lt;p&gt;Loose item&lt;/p&gt;</description></item></rss>",
        (
            '<rss><channel><item><enclosure url="https://cdn.example/ep1.mp3" />'
            "</item></channel></rss>"
        ),
    ]


@when("expanding playlist or feed URLs across those RSS payloads")
def when_expand_rss_payloads(ctx: dict[str, Any]) -> None:
    svc: MediaDiscoveryService = ctx["service"]
    ctx["rss_results"] = [
        svc.expand_playlist_or_feed("https://example.com/feed.xml", fetcher=lambda _u, f=f: f)
        for f in ctx["feeds"]
    ]


@then("empty or safely defaulted podcast items are returned without crashing")
def then_rss_safely_defaulted(ctx: dict[str, Any]) -> None:
    res = ctx["rss_results"]
    assert res[0] == []
    assert res[1] == []
    assert len(res[2]) == 1
    assert res[2][0].title == "Episode 1"
    assert res[2][0].item_id == "ep_1"
    assert res[2][0].description == "Loose item"
    assert len(res[3]) == 1
    assert res[3][0].enclosure_url == "https://cdn.example/ep1.mp3"
    assert res[3][0].url == "https://cdn.example/ep1.mp3"


@given(
    "a MediaDiscoveryService whose fetcher fails for YouTube and Vimeo but succeeds for podcasts"
)
def given_partial_failure_fetcher(ctx: dict[str, Any]) -> None:
    def flaky(url: str) -> str:
        if "youtube.com" in url:
            msg = "timeout"
            raise httpx.ConnectTimeout(msg)
        if "vimeo.com" in url:
            msg = "socket timeout"
            raise TimeoutError(msg)
        return json.dumps(
            {
                "results": [
                    {
                        "feedUrl": "https://feeds.example/ai.xml",
                        "trackId": 99,
                        "trackName": "AI Weekly",
                        "trackCount": 12,
                    }
                ]
            }
        )

    ctx["service"] = MediaDiscoveryService()
    ctx["fetcher"] = flaky


@when('searching public media on "all" for "ai"')
def when_search_all_ai(ctx: dict[str, Any]) -> None:
    ctx["items"] = ctx["service"].search_public_media(
        "ai", platform="all", max_results=5, fetcher=ctx["fetcher"]
    )


@then("podcast results are still returned despite errors on other platforms")
def then_podcast_results_isolated(ctx: dict[str, Any]) -> None:
    items = ctx["items"]
    assert len(items) == 1
    assert items[0].source_type == "podcast"
    assert items[0].title == "AI Weekly"
    assert items[0].duration_label == "12 eps"


@given("a MediaDiscoveryService with collection fixtures for YouTube, Vimeo, and inline RSS XML")
def given_collection_fixtures(ctx: dict[str, Any]) -> None:
    ctx["service"] = MediaDiscoveryService()
    yt_data = {
        "contents": [
            {"playlistVideoRenderer": {"videoId": "plvid000001", "title": {"simpleText": "P1"}}},
            {"playlistVideoRenderer": {"videoId": "plvid000002", "title": {"simpleText": "P2"}}},
        ]
    }
    ctx["yt_html"] = f"<script>var ytInitialData = {json.dumps(yt_data)};</script>"
    ctx["vimeo_json"] = json.dumps(
        {
            "clips": [
                {"id": "111", "title": "V1"},
                {"id": "222", "title": "V2"},
            ]
        }
    )
    ctx["inline_rss"] = (
        "<rss><channel>"
        "<item><title>Ep 1</title><guid>g1</guid></item>"
        "<item><title>Ep 2</title><guid>g2</guid></item>"
        "</channel></rss>"
    )


@when("expanding blank, capped, inline XML, YouTube playlist, and Vimeo showcase inputs")
def when_expand_routing_inputs(ctx: dict[str, Any]) -> None:
    svc: MediaDiscoveryService = ctx["service"]
    ctx["blank"] = svc.expand_playlist_or_feed("   ")
    ctx["capped"] = svc.expand_playlist_or_feed(ctx["inline_rss"], max_items=0)
    ctx["inline"] = svc.expand_playlist_or_feed(ctx["inline_rss"], max_items=1)
    ctx["yt_pl"] = svc.expand_playlist_or_feed(
        "https://www.youtube.com/playlist?list=PL123",
        max_items=1,
        fetcher=lambda _u: ctx["yt_html"],
    )
    ctx["vm_sc"] = svc.expand_playlist_or_feed(
        "https://vimeo.com/showcase/456",
        max_items=2,
        fetcher=lambda _u: ctx["vimeo_json"],
    )
    ctx["yt_err"] = svc.expand_playlist_or_feed(
        "https://www.youtube.com/playlist?list=PL123",
        fetcher=lambda _u: (_ for _ in ()).throw(ValueError("bad html")),
    )
    ctx["vm_err"] = svc.expand_playlist_or_feed(
        "https://vimeo.com/showcase/456",
        fetcher=lambda _u: (_ for _ in ()).throw(OSError("network down")),
    )


@then("each input routes correctly and honors max_items truncation")
def then_expand_routing_verified(ctx: dict[str, Any]) -> None:
    assert ctx["blank"] == []
    assert ctx["capped"] == []
    assert len(ctx["inline"]) == 1
    assert ctx["inline"][0].item_id == "g1"
    assert len(ctx["yt_pl"]) == 1
    assert ctx["yt_pl"][0].item_id == "plvid000001"
    assert len(ctx["vm_sc"]) == 2
    assert ctx["vm_sc"][0].url == "https://vimeo.com/111"
    assert ctx["yt_err"] == []
    assert ctx["vm_err"] == []


# ===========================================================================
# Step definitions: GmailAttachmentScraper
# ===========================================================================


@given("GmailAttachmentScraper instances configured with failing IMAP connect and login clients")
def given_failing_gmail_scrapers(ctx: dict[str, Any]) -> None:
    auth_client = MagicMock()
    auth_client.login.side_effect = imaplib.IMAP4.error("bad credentials")
    os_login_client = MagicMock()
    os_login_client.login.side_effect = OSError("reset by peer")
    ctx["auth_scraper"] = GmailAttachmentScraper("u", "p", client=auth_client)
    ctx["os_login_scraper"] = GmailAttachmentScraper("u", "p", client=os_login_client)
    ctx["socket_scraper"] = GmailAttachmentScraper("u", "p")


@when("connecting to each failing IMAP configuration")
def when_connecting_failing_gmail(ctx: dict[str, Any]) -> None:
    errors: dict[str, Exception] = {}
    with patch("imaplib.IMAP4_SSL", side_effect=OSError("refused")):
        try:
            ctx["socket_scraper"].connect()
        except Exception as exc:  # noqa: BLE001
            errors["socket"] = exc
    try:
        ctx["auth_scraper"].connect()
    except Exception as exc:  # noqa: BLE001
        errors["auth"] = exc
    try:
        ctx["os_login_scraper"].connect()
    except Exception as exc:  # noqa: BLE001
        errors["os_login"] = exc
    ctx["errors"] = errors


@then("GmailConnectionError and GmailAuthenticationError are raised appropriately")
def then_gmail_domain_errors(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["errors"]["socket"], GmailConnectionError)
    assert isinstance(ctx["errors"]["auth"], GmailAuthenticationError)
    assert isinstance(ctx["errors"]["os_login"], GmailConnectionError)


@given("a GmailAttachmentScraper whose IMAP client raises on close and logout")
def given_gmail_failing_disconnect(ctx: dict[str, Any]) -> None:
    client = MagicMock()
    client.close.side_effect = RuntimeError("already closed")
    client.logout.side_effect = OSError("broken pipe")
    ctx["scraper"] = GmailAttachmentScraper("u", "p", client=client)


@when("disconnecting from the server")
def when_disconnecting_gmail(ctx: dict[str, Any]) -> None:
    ctx["scraper"].disconnect()


@then("no exception escapes and the internal client reference is cleared")
def then_gmail_disconnected_cleanly(ctx: dict[str, Any]) -> None:
    assert ctx["scraper"]._client is None  # noqa: SLF001


@given("a GmailAttachmentScraper that rejects quoted folder names but accepts unquoted names")
def given_gmail_unquoted_retry(ctx: dict[str, Any]) -> None:
    client = MagicMock()

    def select_impl(name: str) -> tuple[str, list[bytes]]:
        if name == "Archive":
            return ("OK", [b"1"])
        return ("NO", [b"not found"])

    client.select.side_effect = select_impl
    ctx["client"] = client
    ctx["scraper"] = GmailAttachmentScraper("u", "p")


@when("selecting a folder and also selecting a nonexistent folder")
def when_select_folder_retry(ctx: dict[str, Any]) -> None:
    with patch("imaplib.IMAP4_SSL", return_value=ctx["client"]):
        ctx["ok"] = ctx["scraper"].select_folder("Archive")
        ctx["missing"] = ctx["scraper"].select_folder("Missing")


@then("the retry succeeds for the valid folder and returns False for the invalid folder")
def then_select_folder_retry_verified(ctx: dict[str, Any]) -> None:
    assert ctx["ok"] is True
    assert ctx["missing"] is False


@given("a GmailAttachmentScraper with failing, empty, malformed, and valid IMAP fetch responses")
def given_gmail_fetch_edge_cases(ctx: dict[str, Any]) -> None:
    msg = MIMEText("Valid body", "plain")
    msg["From"] = "a@example.com"
    msg["Subject"] = "Valid"
    raw = msg.as_bytes()

    client = MagicMock()
    client.select.return_value = ("OK", [b"3"])
    client.search.return_value = ("OK", [b"1 2 3 4"])

    def fetch_impl(msg_id: str, _spec: str) -> tuple[str, list[Any]]:
        if msg_id == "1":
            return ("NO", [])
        if msg_id == "2":
            return ("OK", [("only-one",), b"not-a-tuple"])
        return ("OK", [(b"3 (RFC822)", raw)])

    client.fetch.side_effect = fetch_impl
    ctx["scraper"] = GmailAttachmentScraper("u", "p", client=client)
    ctx["client"] = client


@when("fetching attachments with a message limit")
def when_fetch_with_limit(ctx: dict[str, Any]) -> None:
    ctx["docs"] = ctx["scraper"].fetch_attachments(limit=3)
    ctx["client"].search.return_value = ("NO", [])
    ctx["empty_search"] = ctx["scraper"].fetch_attachments()
    ctx["client"].select.return_value = ("NO", [])
    ctx["failed_select"] = ctx["scraper"].fetch_attachments()


@then("only valid messages up to the limit are parsed and returned")
def then_fetch_limit_verified(ctx: dict[str, Any]) -> None:
    assert len(ctx["docs"]) == 1
    assert ctx["docs"][0].metadata.subject == "Valid"
    assert ctx["empty_search"] == []
    assert ctx["failed_select"] == []


@given("raw MIME emails containing no headers and an HTML-only body with an attachment")
def given_headerless_and_html_mime(ctx: dict[str, Any]) -> None:
    ctx["headerless"] = b"\r\n\r\nJust body text"
    msg = MIMEMultipart()
    msg["From"] = "bot@example.com"
    msg.attach(
        MIMEText(
            "<html><body><article><p>Hello <b>World</b>, this is the quarterly update email body "
            "with enough prose content to be extracted cleanly as markdown.</p></article>"
            "</body></html>",
            "html",
        )
    )
    att = MIMEApplication(b"%PDF-1.4", _subtype="pdf")
    att.add_header("Content-Disposition", "attachment", filename="note.pdf")
    msg.attach(att)
    ctx["html_msg"] = msg.as_string()
    ctx["scraper"] = GmailAttachmentScraper("u", "p")


@when("parsing those raw emails with default and include_body false options")
def when_parse_headerless_and_html(ctx: dict[str, Any]) -> None:
    ctx["headerless_docs"] = ctx["scraper"].parse_raw_email(ctx["headerless"])
    ctx["html_docs_no_body"] = ctx["scraper"].parse_raw_email(
        ctx["html_msg"], message_id="m42", include_body=False
    )
    ctx["html_docs_with_body"] = ctx["scraper"].parse_raw_email(ctx["html_msg"], message_id="m42")


@then("safe default metadata is populated and body is omitted when requested")
def then_headerless_and_html_verified(ctx: dict[str, Any]) -> None:
    assert len(ctx["headerless_docs"]) == 1
    assert ctx["headerless_docs"][0].id == "gmail_msg_body"
    assert len(ctx["html_docs_no_body"]) == 1
    assert ctx["html_docs_no_body"][0].metadata.is_attachment is True
    assert ctx["html_docs_no_body"][0].metadata.filename == "note.pdf"
    assert len(ctx["html_docs_with_body"]) == 2
    assert "Hello" in ctx["html_docs_with_body"][0].content


@given("a raw multipart email with unknown charset names in text/plain and text/html parts")
def given_unknown_charset_mime(ctx: dict[str, Any]) -> None:
    raw = (
        "From: sender@example.com\r\n"
        "Subject: Weird Charset\r\n"
        "MIME-Version: 1.0\r\n"
        'Content-Type: multipart/alternative; boundary="bnd"\r\n\r\n'
        "--bnd\r\n"
        'Content-Type: text/plain; charset="x-bogus-nonexistent"\r\n\r\n'
        "Hello from bogus charset\r\n"
        "--bnd\r\n"
        'Content-Type: text/html; charset="x-also-bogus"\r\n\r\n'
        "<p>Hello HTML</p>\r\n"
        "--bnd--\r\n"
    )
    ctx["raw"] = raw
    ctx["scraper"] = GmailAttachmentScraper("u", "p")


@when("parsing the raw email")
def when_parsing_raw_email(ctx: dict[str, Any]) -> None:
    ctx["docs"] = ctx["scraper"].parse_raw_email(ctx["raw"], message_id="cs1")


@then("no LookupError is raised and decoded text documents are returned")
def then_unknown_charset_handled(ctx: dict[str, Any]) -> None:
    assert len(ctx["docs"]) == 1
    assert "Hello from bogus charset" in ctx["docs"][0].content


@given("a raw email with uppercase Attachment disposition and invalid UTF-8 text attachment bytes")
def given_capitalized_att_bad_utf8(ctx: dict[str, Any]) -> None:
    raw = (
        b"From: sender@example.com\r\n"
        b"Subject: Uppercase Disp\r\n"
        b"MIME-Version: 1.0\r\n"
        b'Content-Type: multipart/mixed; boundary="b1"\r\n\r\n'
        b"--b1\r\n"
        b"Content-Type: text/plain\r\n\r\n"
        b"Body text\r\n"
        b"--b1\r\n"
        b"Content-Type: text/plain\r\n"
        b'Content-Disposition: Attachment; filename="notes.txt"\r\n'
        b"Content-Transfer-Encoding: base64\r\n\r\n"
        b"//8=\r\n"
        b"--b1--\r\n"
    )
    ctx["raw"] = raw
    ctx["scraper"] = GmailAttachmentScraper("u", "p")


@then("the attachment document is captured with replacement characters")
def then_uppercase_att_captured(ctx: dict[str, Any]) -> None:
    docs = ctx["docs"]
    assert len(docs) == 2
    assert docs[1].metadata.is_attachment is True
    assert docs[1].metadata.filename == "notes.txt"
    assert "\ufffd" in docs[1].content


# ===========================================================================
# Step definitions: MediaTranscriptExtractor
# ===========================================================================


@given("a MediaTranscriptExtractor instance")
def given_media_extractor(ctx: dict[str, Any]) -> None:
    ctx["extractor"] = MediaTranscriptExtractor()


@when("extracting YouTube IDs from valid and invalid URL formats")
def when_extract_youtube_ids(ctx: dict[str, Any]) -> None:
    ext: MediaTranscriptExtractor = ctx["extractor"]
    ctx["ids"] = {
        "mobile": ext.extract_youtube_id("https://m.youtube.com/watch?v=abcDEF12345"),
        "short": ext.extract_youtube_id("https://youtu.be/xyz98765432"),
        "too_short": ext.extract_youtube_id("https://youtu.be/short"),
        "non_yt": ext.extract_youtube_id("https://example.com/watch?v=abcDEF12345"),
    }


@then("only valid 11-character IDs are returned")
def then_valid_yt_ids(ctx: dict[str, Any]) -> None:
    assert ctx["ids"]["mobile"] == "abcDEF12345"
    assert ctx["ids"]["short"] == "xyz98765432"
    assert ctx["ids"]["too_short"] is None
    assert ctx["ids"]["non_yt"] is None


@given("a MediaTranscriptExtractor with mocked YouTube HTML and caption payloads")
def given_yt_mocked_payloads(ctx: dict[str, Any]) -> None:
    ctx["extractor"] = MediaTranscriptExtractor()
    ctx["escaped_html"] = (
        '\\"captionTracks\\":[{\\"baseUrl\\":\\"https://cap.example/asr?a=1&amp;b=2\\",'
        '\\"languageCode\\":\\"en\\",\\"kind\\":\\"asr\\"}]'
    )
    ctx["xml_ok"] = (
        '<transcript><text start="bad" dur="1">Hello world</text>'
        '<text start="5.0" dur="2.0">Host: Welcome</text></transcript>'
    )


@when("extracting transcripts for invalid URL, escaped ASR tracks, corrupt XML, and fetcher errors")
def when_extract_yt_faults(ctx: dict[str, Any]) -> None:
    ext: MediaTranscriptExtractor = ctx["extractor"]
    ctx["invalid"] = ext.extract_youtube_transcript_with_metadata("https://example.com/no-id")

    def asr_fetcher(url: str) -> str:
        if "watch?v=" in url:
            return ctx["escaped_html"]
        return ctx["xml_ok"]

    ctx["asr"] = ext.extract_youtube_transcript_with_metadata(
        "https://www.youtube.com/watch?v=abc12345678",
        fetcher=asr_fetcher,
        include_timestamps=True,
    )
    ctx["corrupt_xml"] = ext.extract_youtube_transcript_with_metadata(
        "https://www.youtube.com/watch?v=abc12345678",
        fetcher=lambda u: ctx["escaped_html"] if "watch?v=" in u else "<broken",
    )
    ctx["net_err"] = ext.extract_youtube_transcript_with_metadata(
        "https://www.youtube.com/watch?v=abc12345678",
        fetcher=lambda _u: (_ for _ in ()).throw(urllib.error.URLError("down")),
    )


@then("provenance metadata, fidelity warnings, and fallback messages are returned strictly")
def then_yt_faults_verified(ctx: dict[str, Any]) -> None:
    assert ctx["invalid"]["transcription_tier"] == "unavailable"
    assert ctx["asr"]["auto_generated_captions"] is True
    assert ctx["asr"]["fidelity_warnings"]
    assert "Hello world" in ctx["asr"]["transcript"]
    assert "[00:05] Host: Welcome" in ctx["asr"]["transcript"]
    assert ctx["corrupt_xml"]["transcription_tier"] == "unavailable"
    assert ctx["net_err"]["transcription_tier"] == "unavailable"


@given(
    "a MediaTranscriptExtractor with RSS feeds containing corrupt XML, "
    "inline transcripts, and broken transcript links"
)
def given_rss_fault_feeds(ctx: dict[str, Any]) -> None:
    ctx["extractor"] = MediaTranscriptExtractor()
    ctx["corrupt"] = "<rss><unclosed"
    ctx["inline_and_broken"] = (
        '<rss xmlns:podcast="https://podcastindex.org/namespace/1.0"><channel>'
        "<item><title>Inline</title>"
        '<podcast:transcript type="text/plain">'
        "Inline line one.\n\nInline line two."
        "</podcast:transcript>"
        "<description>Fallback notes</description></item>"
        "<item><title>Broken Link</title>"
        '<podcast:transcript url="https://cap.example/fail.vtt" type="text/vtt" />'
        "<description><![CDATA[<p>Show notes line<br/>after break</p>]]></description></item>"
        "<item><title>Unfetched Link</title>"
        '<podcast:transcript url="https://cap.example/unfetched.vtt" type="text/vtt" />'
        "<description>Notes only</description></item>"
        "</channel></rss>"
    )


@when("extracting podcast RSS transcripts")
def when_extract_podcast_rss_faults(ctx: dict[str, Any]) -> None:
    ext: MediaTranscriptExtractor = ctx["extractor"]
    ctx["empty_res"] = ext.extract_podcast_rss_transcript("")
    ctx["corrupt_res"] = ext.extract_podcast_rss_transcript(ctx["corrupt"])
    ctx["with_fetcher"] = ext.extract_podcast_rss_transcript(
        ctx["inline_and_broken"],
        fetcher=lambda _u: (_ for _ in ()).throw(RuntimeError("boom")),
    )
    ctx["without_fetcher"] = ext.extract_podcast_rss_transcript(ctx["inline_and_broken"])


@then("inline transcripts parse cleanly and failed links fall back to show notes with warnings")
def then_podcast_rss_faults_verified(ctx: dict[str, Any]) -> None:
    assert ctx["empty_res"] == []
    assert ctx["corrupt_res"] == []
    assert ctx["with_fetcher"][0]["transcript_source"] == "podcast_transcript"
    assert "Inline line one." in ctx["with_fetcher"][0]["transcript"]
    assert ctx["with_fetcher"][1]["transcript_source"] == "show_notes"
    assert "could not be fetched" in ctx["with_fetcher"][1]["fidelity_warnings"][0]
    assert "was not fetched" in ctx["without_fetcher"][2]["fidelity_warnings"][0]


@when("parsing corrupt JSON, invalid VTT/SRT timestamps, and malformed segment lists")
def when_parse_caption_payload_faults(ctx: dict[str, Any]) -> None:
    ext: MediaTranscriptExtractor = ctx["extractor"]
    ctx["bad_json"] = ext._parse_podcast_json_transcript("{not json")  # noqa: SLF001
    ctx["non_list"] = ext._parse_podcast_json_transcript('{"segments": "nope"}')  # noqa: SLF001
    ctx["mixed_segs"] = ext._parse_podcast_json_transcript(  # noqa: SLF001
        json.dumps(
            {
                "segments": [
                    "not-a-dict",
                    {"body": ""},
                    {"speaker": "Alice", "text": "Hi there", "startTime": 65},
                ]
            }
        ),
        include_timestamps=True,
    )
    ctx["bad_ts_vtt"] = ext._parse_caption_payload(  # noqa: SLF001
        "WEBVTT\n\nXX:YY --> ZZ:WW\n<v Bob>Hello world</v>\n",
        include_timestamps=True,
    )
    ctx["plain_fallback"] = ext._parse_caption_payload("Just plain caption text")  # noqa: SLF001
    ctx["empty"] = ext._parse_caption_payload("   ")  # noqa: SLF001


@then("empty or clean transcript text is returned without raising exceptions")
def then_caption_payload_faults_verified(ctx: dict[str, Any]) -> None:
    assert ctx["bad_json"] == ""
    assert ctx["non_list"] == ""
    assert ctx["mixed_segs"] == "[01:05] Alice: Hi there"
    assert ctx["bad_ts_vtt"] == "Bob: Hello world"
    assert ctx["plain_fallback"] == "Just plain caption text"
    assert ctx["empty"] == ""


@given("ItemSelectionFilter instances with blank, ISO, YYYY-MM-DD, and invalid date_after values")
def given_date_after_filters(ctx: dict[str, Any]) -> None:
    ctx["filters"] = {
        "blank": ItemSelectionFilter(date_after="   "),
        "dt": ItemSelectionFilter(date_after=datetime(2026, 1, 1, tzinfo=UTC)),
        "iso": ItemSelectionFilter(date_after="2026-02-01T12:00:00+00:00"),
        "ymd": ItemSelectionFilter(date_after="2026-03-01"),
        "bad": ItemSelectionFilter(date_after="not-a-date"),
    }


@when("parsing date_after on each filter")
def when_parse_date_after(ctx: dict[str, Any]) -> None:
    f = ctx["filters"]
    ctx["parsed"] = {k: f[k].get_parsed_date_after() for k in ("blank", "dt", "iso", "ymd")}
    try:
        f["bad"].get_parsed_date_after()
        ctx["bad_exc"] = None
    except ValueError as exc:
        ctx["bad_exc"] = exc


@then("valid dates parse cleanly and invalid formats raise ValueError")
def then_date_after_verified(ctx: dict[str, Any]) -> None:
    assert ctx["parsed"]["blank"] is None
    assert ctx["parsed"]["dt"].year == 2026
    assert ctx["parsed"]["iso"].month == 2
    assert ctx["parsed"]["ymd"].month == 3
    assert isinstance(ctx["bad_exc"], ValueError)


@given("a MediaTranscriptExtractor with episodes having invalid pub_date values")
def given_malformed_pub_dates(ctx: dict[str, Any]) -> None:
    ctx["extractor"] = MediaTranscriptExtractor()
    ctx["items"] = [
        {"title": "Ep T", "pub_date": "Today"},
        {"title": "Ep Invalid Cal", "pub_date": "2025-13-99"},
        {"title": "Ep Bad Iso", "pub_date": "2025-01-01Tnotvalid"},
        {"title": "Ep Old", "pub_date": "2020-01-01"},
        {"title": "Ep New", "pub_date": "2026-06-01"},
    ]


@when("filtering items by date_after")
def when_filter_by_date_after(ctx: dict[str, Any]) -> None:
    ext: MediaTranscriptExtractor = ctx["extractor"]
    ctx["filtered"] = ext.filter_items(
        ctx["items"],
        ItemSelectionFilter(date_after="2026-01-01"),
    )


@then("no ValueError is raised and items with unparseable dates are preserved")
def then_malformed_pub_dates_preserved(ctx: dict[str, Any]) -> None:
    titles = [item["title"] for item in ctx["filtered"]]
    assert titles == ["Ep T", "Ep Invalid Cal", "Ep Bad Iso", "Ep New"]


@given("a MediaTranscriptExtractor with episodes having None, missing, and matching titles")
def given_none_titles(ctx: dict[str, Any]) -> None:
    ctx["extractor"] = MediaTranscriptExtractor()
    ctx["items"] = [
        {"title": None},
        {},
        {"title": "Deep Dive into Python"},
    ]


@when("filtering items by title_pattern")
def when_filter_by_title_pattern(ctx: dict[str, Any]) -> None:
    ext: MediaTranscriptExtractor = ctx["extractor"]
    ctx["filtered"] = ext.filter_items(
        ctx["items"],
        ItemSelectionFilter(title_pattern="python"),
    )


@then("no TypeError is raised and only matching items are returned")
def then_none_title_filtered(ctx: dict[str, Any]) -> None:
    assert len(ctx["filtered"]) == 1
    assert ctx["filtered"][0]["title"] == "Deep Dive into Python"


@given("a MediaTranscriptExtractor item list for interactive selection")
def given_interactive_items(ctx: dict[str, Any]) -> None:
    ctx["items"] = [
        {"title": "One", "pub_date": "2026-01-01"},
        {"title": "Two"},
        {"title": "Three"},
    ]


@when("running parse_selection_indices and prompt_item_selection with malformed input and EOFError")
def when_interactive_selection_faults(ctx: dict[str, Any]) -> None:
    ctx["parsed_bad"] = parse_selection_indices("abc, 99, 1-2, x-y", 3)
    ctx["parsed_all"] = parse_selection_indices("", 3)
    ctx["eof_res"] = prompt_item_selection(
        ctx["items"],
        interactive=True,
        input_func=lambda _p: (_ for _ in ()).throw(EOFError("eof")),
        output_func=lambda _m: None,
    )
    ctx["empty_choice_res"] = prompt_item_selection(
        ctx["items"],
        interactive=True,
        input_func=lambda _p: "99",
        output_func=lambda _m: None,
    )
    ctx["non_interactive"] = prompt_item_selection(ctx["items"], interactive=False)


@then("valid indices are selected and errors or empty choices fall back safely to all items")
def then_interactive_selection_verified(ctx: dict[str, Any]) -> None:
    assert ctx["parsed_bad"] == [0, 1]
    assert ctx["parsed_all"] == [0, 1, 2]
    assert len(ctx["eof_res"]) == 3
    assert len(ctx["empty_choice_res"]) == 3
    assert len(ctx["non_interactive"]) == 3


@when("extracting Vimeo captions and showcases with missing keys and default maps")
def when_vimeo_missing_keys(ctx: dict[str, Any]) -> None:
    ext: MediaTranscriptExtractor = ctx["extractor"]
    ctx["missing_dict"] = ext.extract_vimeo_captions(
        "https://vimeo.com/77777", vtt_data={"88888": "WEBVTT\n\nHi"}
    )
    ctx["missing_none"] = ext.extract_vimeo_captions("https://vimeo.com/77777")
    ctx["showcase_default"] = ext.extract_vimeo_showcase("https://vimeo.com/showcase/555")


@then("clear unavailable messages and showcase placeholders are returned")
def then_vimeo_fallbacks_verified(ctx: dict[str, Any]) -> None:
    assert "unavailable" in ctx["missing_dict"]
    assert "77777" in ctx["missing_none"]
    assert set(ctx["showcase_default"].keys()) == {"video_1_555", "video_2_555"}


# ===========================================================================
# Step definitions: ASTSecurityService
# ===========================================================================


@given("an ASTSecurityService instance")
def given_ast_service(ctx: dict[str, Any]) -> None:
    ctx["service"] = ASTSecurityService()


@when("analyzing blank code and syntactically invalid Python code")
def when_ast_blank_and_syntax(ctx: dict[str, Any]) -> None:
    svc: ASTSecurityService = ctx["service"]
    ctx["blank_rep"] = svc.analyze_code("   \n\t  ")
    ctx["syntax_rep"] = svc.analyze_code("def broken(:\n")


@then("blank code yields zero findings and invalid syntax yields a SYNTAX_ERROR finding")
def then_ast_blank_and_syntax_verified(ctx: dict[str, Any]) -> None:
    assert ctx["blank_rep"].total_count == 0
    assert ctx["syntax_rep"].total_count == 1
    assert ctx["syntax_rep"].findings[0].rule_id == "SYNTAX_ERROR"
    assert ctx["syntax_rep"].has_high_severity is True


@when("analyzing code with blanket, S-prefixed, B-prefixed, and non-matching nosec comments")
def when_ast_nosec(ctx: dict[str, Any]) -> None:
    code = (
        "eval('1')  # nosec\n"
        "eval('2')  # nosec S307\n"
        "eval('3')  # nosec B307\n"
        "eval('4')  # nosec S108\n"
    )
    ctx["report"] = ctx["service"].analyze_code(code)


@then("only matching findings are suppressed")
def then_ast_nosec_verified(ctx: dict[str, Any]) -> None:
    assert ctx["report"].total_count == 1
    assert ctx["report"].findings[0].line_number == 4


@when("analyzing vulnerable calls alongside incomplete chmod and non-truthy subprocess calls")
def when_ast_mixed_calls(ctx: dict[str, Any]) -> None:
    code = (
        "import os, subprocess, tempfile\n"
        "exec('x = 1')\n"
        "tempfile.mktemp()\n"
        "os.system('ls')\n"
        "subprocess.run(['ls'], shell=False)\n"
        "subprocess.run(['ls'], shell=True)\n"
        "subprocess.run(['ls'], shell=flag)\n"
        "os.chmod('a')\n"
        "os.chmod('a', 0o777)\n"
        "p = '/var/tmp/data.txt'\n"
    )
    ctx["report"] = ctx["service"].analyze_code(code)


@then("only true security findings are reported")
def then_ast_mixed_calls_verified(ctx: dict[str, Any]) -> None:
    rep = ctx["report"]
    assert rep.total_count == 6
    assert rep.high_severity_count == 5


@when("calling analyze_file and auto_fix_file on a missing file path")
def when_ast_missing_file(ctx: dict[str, Any], tmp_path: Path) -> None:
    missing = tmp_path / "does_not_exist.py"
    ctx["an_rep"] = ctx["service"].analyze_file(missing)
    ctx["fix_rep"] = ctx["service"].auto_fix_file(missing)


@then("empty reports are returned without raising FileNotFoundError")
def then_ast_missing_file_verified(ctx: dict[str, Any]) -> None:
    assert ctx["an_rep"].total_count == 0
    assert ctx["fix_rep"].total_count == 0


@when(
    "calling run_remediation with a code string longer than 255 characters "
    "and a string containing null bytes"
)
def when_ast_run_remediation_long_and_null(ctx: dict[str, Any]) -> None:
    svc: ASTSecurityService = ctx["service"]
    long_code = "x = 1\n" * 60 + "eval('1 + 1')\n"
    ctx["long_rep"] = svc.run_remediation(long_code)
    ctx["null_rep"] = svc.run_remediation("a = 1\x00b = 2")


@then("no OSError or ValueError escapes and findings are returned accurately")
def then_ast_long_and_null_verified(ctx: dict[str, Any]) -> None:
    assert ctx["long_rep"].total_count == 1
    assert ctx["long_rep"].findings[0].rule_id == "S307"
    assert ctx["null_rep"].total_count == 1
    assert ctx["null_rep"].findings[0].rule_id == "SYNTAX_ERROR"


@given("an ASTSecurityService instance with a temporary directory and an in-memory code dict")
def given_ast_dir_and_dict(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["service"] = ASTSecurityService()
    vuln_file = tmp_path / "sample.py"
    vuln_file.write_text("import os\nos.chmod('f', 0o777)\n", encoding="utf-8")
    ctx["dir_path"] = tmp_path
    ctx["code_dict"] = {"mem.py": "import subprocess\nsubprocess.run(['echo'], shell=True)\n"}


@when("running remediation in analyze and auto_fix modes")
def when_ast_run_dir_and_dict(ctx: dict[str, Any]) -> None:
    svc: ASTSecurityService = ctx["service"]
    ctx["dict_an"] = svc.run_remediation(ctx["code_dict"], auto_fix=False)
    ctx["dict_fix"] = svc.run_remediation(ctx["code_dict"], auto_fix=True)
    ctx["dir_an"] = svc.run_remediation(ctx["dir_path"], auto_fix=False)
    ctx["dir_fix"] = svc.run_remediation(ctx["dir_path"], auto_fix=True)


@then("remediable findings are detected and repaired across both target types")
def then_ast_dir_and_dict_verified(ctx: dict[str, Any]) -> None:
    assert ctx["dict_an"].total_count == 1
    assert ctx["dict_fix"].repaired_count == 1
    assert "shell=False" in ctx["code_dict"]["mem.py"]
    assert ctx["dir_an"].total_count == 1
    assert ctx["dir_fix"].repaired_count == 1
    assert "0o700" in (ctx["dir_path"] / "sample.py").read_text(encoding="utf-8")

"""BDD step definitions for Iteration 11 media, web clipper, OCR, and PDF fixes."""

import http.client
import io
import json
import logging
from collections.abc import Generator
from typing import Any

import pytest
from PIL import Image
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.ocr_engine import ImagePreprocessingOptions, OCREngineAdapter
from notebookbridge.adapters.web_clipper import WebClipperEndpoint
from notebookbridge.extractors.media import ItemSelectionFilter, MediaTranscriptExtractor
from notebookbridge.extractors.parsers import _decode_pdf_value

FEATURE = "../../features/sources_discovery/iter11_media_webclipper_extractors.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@pytest.fixture
def clipper_cleanup() -> Generator[list[WebClipperEndpoint], None, None]:
    endpoints: list[WebClipperEndpoint] = []
    try:
        yield endpoints
    finally:
        for ep in endpoints:
            ep.stop()


@scenario(FEATURE, "WebClipper rejects untrusted Origin and opaque null Origin on POST")
def test_webclipper_rejects_untrusted_origin() -> None:
    pass


@scenario(
    FEATURE,
    "WebClipper rejects cross-site Sec-Fetch-Site on POST unless from extension",
)
def test_webclipper_sec_fetch_site() -> None:
    pass


@scenario(FEATURE, "WebClipper rejects untrusted or malformed Host headers on GET and POST")
def test_webclipper_rejects_untrusted_host() -> None:
    pass


@scenario(
    FEATURE,
    "WebClipper allows omitted Origin and loopback or extension origins on POST",
)
def test_webclipper_allows_trusted_origins() -> None:
    pass


@scenario(
    FEATURE,
    "MediaTranscriptExtractor parses escaped captionTracks with nested quotes and backslashes",
)
def test_caption_tracks_nested_escapes() -> None:
    pass


@scenario(FEATURE, "MediaTranscriptExtractor raises ValueError on malformed title_pattern regex")
def test_filter_items_invalid_regex() -> None:
    pass


@scenario(
    FEATURE,
    "OCREngineAdapter warns and returns valid PNG when deskew option is enabled",
)
def test_ocr_deskew_warning_noop() -> None:
    pass


@scenario(FEATURE, "PDF value decoder handles UTF-16BE and UTF-16LE BOM byte strings")
def test_decode_pdf_value_utf16_bom() -> None:
    pass


def _raw_http_request(
    port: int,
    method: str,
    path: str,
    headers: dict[str, str],
    body: bytes = b"",
) -> tuple[int, dict[str, Any]]:
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        for key, value in headers.items():
            conn.putheader(key, value)
        if body:
            conn.putheader("Content-Length", str(len(body)))
        conn.endheaders(body or None)
        resp = conn.getresponse()
        raw = resp.read()
        return resp.status, json.loads(raw.decode("utf-8"))
    finally:
        conn.close()


@given("a running WebClipperEndpoint without authentication")
def given_running_clipper(
    ctx: dict[str, Any],
    clipper_cleanup: list[WebClipperEndpoint],
) -> None:
    ep = WebClipperEndpoint(host="127.0.0.1", port=0)
    ep.start()
    clipper_cleanup.append(ep)
    ctx["port"] = ep.port


@when("POST requests are sent to /api/clip with untrusted or null Origin headers")
def when_post_untrusted_origins(ctx: dict[str, Any]) -> None:
    port = ctx["port"]
    payload = json.dumps({"url": "https://example.com/a", "content": "<p>hi</p>"}).encode("utf-8")
    origins = [
        "https://evil.example",
        "http://attacker.com:8080",
        "null",
        "https://localhost.evil.example",
        "ftp://localhost",
    ]
    ctx["statuses"] = [
        _raw_http_request(
            port,
            "POST",
            "/api/clip",
            {"Host": f"127.0.0.1:{port}", "Origin": origin, "Content-Type": "application/json"},
            payload,
        )[0]
        for origin in origins
    ]


@then("each rejected response has HTTP status 403")
def then_all_403(ctx: dict[str, Any]) -> None:
    assert ctx["statuses"]
    assert all(status == 403 for status in ctx["statuses"])


@when("POST requests are sent to /api/clip with Sec-Fetch-Site cross-site")
def when_post_sec_fetch_site(ctx: dict[str, Any]) -> None:
    port = ctx["port"]
    payload = json.dumps({"url": "https://example.com/b", "content": "<p>hi</p>"}).encode("utf-8")
    ctx["browser_cross_site"] = _raw_http_request(
        port,
        "POST",
        "/api/clip",
        {
            "Host": f"127.0.0.1:{port}",
            "Sec-Fetch-Site": "cross-site",
            "Content-Type": "application/json",
        },
        payload,
    )[0]
    ctx["extension_cross_site"] = _raw_http_request(
        port,
        "POST",
        "/api/clip",
        {
            "Host": f"127.0.0.1:{port}",
            "Origin": "chrome-extension://abcdef123456",
            "Sec-Fetch-Site": "cross-site",
            "Content-Type": "application/json",
        },
        payload,
    )[0]


@then("a browser cross-site POST is rejected with 403 and an extension POST succeeds")
def then_sec_fetch_site_result(ctx: dict[str, Any]) -> None:
    assert ctx["browser_cross_site"] == 403
    assert ctx["extension_cross_site"] == 200


@when("GET /api/health and POST /api/clip are sent with untrusted or malformed Host headers")
def when_untrusted_hosts(ctx: dict[str, Any]) -> None:
    port = ctx["port"]
    payload = json.dumps({"url": "https://example.com/c", "content": "<p>hi</p>"}).encode("utf-8")
    bad_hosts = ["evil.example", "evil.example:8765", "127.0.0.1@evil.example", "localhost/bad"]
    statuses: list[int] = []
    for bad_host in bad_hosts:
        statuses.append(_raw_http_request(port, "GET", "/api/health", {"Host": bad_host})[0])
        statuses.append(
            _raw_http_request(
                port,
                "POST",
                "/api/clip",
                {"Host": bad_host, "Content-Type": "application/json"},
                payload,
            )[0]
        )
    ctx["statuses"] = statuses


@when("valid POST requests are sent with no Origin, loopback Origin, and extension Origin")
def when_trusted_origins(ctx: dict[str, Any]) -> None:
    port = ctx["port"]
    payload = json.dumps({"url": "https://example.com/d", "content": "<p>ok</p>"}).encode("utf-8")
    header_sets = [
        {"Host": f"127.0.0.1:{port}", "Content-Type": "application/json"},
        {
            "Host": f"localhost:{port}",
            "Origin": f"http://localhost:{port}",
            "Content-Type": "application/json",
        },
        {
            "Host": f"[::1]:{port}",
            "Origin": "http://[::1]:9000",
            "Content-Type": "application/json",
        },
        {
            "Host": f"127.0.0.1:{port}",
            "Origin": "moz-extension://ext-uuid-123",
            "Content-Type": "application/json",
        },
    ]
    ctx["allowed_responses"] = [
        _raw_http_request(port, "POST", "/api/clip", hdrs, payload) for hdrs in header_sets
    ]


@then("each allowed response has HTTP status 200 and status success")
def then_all_200_success(ctx: dict[str, Any]) -> None:
    responses = ctx["allowed_responses"]
    assert len(responses) == 4
    for status, data in responses:
        assert status == 200
        assert data["status"] == "success"


@given("escaped YouTube watch HTML containing nested quotes, backslashes, and brackets")
def given_escaped_caption_html(ctx: dict[str, Any]) -> None:
    inner = json.dumps(
        [
            {
                "baseUrl": "https://cap.example/asr?a=1&b=2",
                "languageCode": "en",
                "name": 'Quote "hi" [v1] \\end\\',
            }
        ]
    )
    # Encode the inner JSON array as a JSON string literal (outer escaped layer),
    # then append unrelated trailing HTML with broken JSON/quotes.
    escaped_array = json.dumps(inner)[1:-1]
    ctx["escaped_html"] = (
        f'<script>var d = "{{\\"captionTracks\\":{escaped_array}}}";</script>'
        '<div>"trailing\\broken\\quotes"</div>'
    )


@when("extracting caption tracks via MediaTranscriptExtractor")
def when_extract_caption_tracks(ctx: dict[str, Any]) -> None:
    ctx["tracks"] = MediaTranscriptExtractor._extract_caption_tracks(  # noqa: SLF001
        ctx["escaped_html"]
    )


@then("the decoded track baseUrl and name match the exact expected values")
def then_verify_decoded_tracks(ctx: dict[str, Any]) -> None:
    tracks = ctx["tracks"]
    assert len(tracks) == 1
    assert tracks[0]["baseUrl"] == "https://cap.example/asr?a=1&b=2"
    assert tracks[0]["name"] == 'Quote "hi" [v1] \\end\\'


@given("a MediaTranscriptExtractor and sample media items")
def given_media_items(ctx: dict[str, Any]) -> None:
    ctx["extractor"] = MediaTranscriptExtractor()
    ctx["items"] = [{"title": "Episode 1"}, {"title": "Episode 2"}]


@when("filtering items with an unclosed regex title_pattern")
def when_filter_invalid_regex(ctx: dict[str, Any]) -> None:
    ext: MediaTranscriptExtractor = ctx["extractor"]
    flt = ItemSelectionFilter(title_pattern="[unclosed")
    with pytest.raises(ValueError, match="title_pattern") as exc_info:
        ext.filter_items(ctx["items"], flt)
    ctx["error"] = exc_info.value


@then("filter_items raises ValueError mentioning title_pattern")
def then_verify_filter_value_error(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], ValueError)
    assert "title_pattern" in str(ctx["error"])


@given("an OCREngineAdapter and sample RGB PNG bytes")
def given_ocr_and_png(ctx: dict[str, Any]) -> None:
    img = Image.new("RGB", (32, 16), color=(255, 255, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    ctx["adapter"] = OCREngineAdapter()
    ctx["png_bytes"] = buf.getvalue()


@when("preprocess_image is called with deskew enabled")
def when_preprocess_deskew(ctx: dict[str, Any], caplog: pytest.LogCaptureFixture) -> None:
    adapter: OCREngineAdapter = ctx["adapter"]
    opts = ImagePreprocessingOptions(grayscale=True, binarize=True, deskew=True)
    with caplog.at_level(logging.WARNING, logger="notebookbridge.adapters.ocr_engine"):
        ctx["out_bytes"] = adapter.preprocess_image(ctx["png_bytes"], options=opts)
    ctx["warnings"] = [rec.getMessage() for rec in caplog.records]


@then("a warning is logged about deskew being unsupported and valid PNG bytes are returned")
def then_verify_deskew_warning(ctx: dict[str, Any]) -> None:
    assert any("deskew" in msg and "unsupported" in msg for msg in ctx["warnings"])
    with Image.open(io.BytesIO(ctx["out_bytes"])) as img:
        assert img.format == "PNG"


@given("UTF-16BE, UTF-16LE, and UTF-8 PDF metadata byte strings")
def given_pdf_byte_strings(ctx: dict[str, Any]) -> None:
    ctx["inputs"] = {
        "be": b"\xfe\xff" + "Chapter 1 \u2014 Intro".encode("utf-16-be"),
        "le": b"\xff\xfe" + "Chapter 2 \u2014 Body".encode("utf-16-le"),
        "utf8": b"Appendix A",
    }


@when("decoding them with _decode_pdf_value")
def when_decode_pdf_values(ctx: dict[str, Any]) -> None:
    ctx["decoded"] = {k: _decode_pdf_value(v) for k, v in ctx["inputs"].items()}


@then("all three decode cleanly without replacement characters")
def then_verify_pdf_decoded(ctx: dict[str, Any]) -> None:
    decoded = ctx["decoded"]
    assert decoded["be"] == "Chapter 1 \u2014 Intro"
    assert decoded["le"] == "Chapter 2 \u2014 Body"
    assert decoded["utf8"] == "Appendix A"
    assert all("\ufffd" not in val for val in decoded.values())

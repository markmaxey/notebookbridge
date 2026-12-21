"""pytest-bdd step definitions for Adapter Iteration 2 resilience hardening."""

from __future__ import annotations

import imaplib
import io
import socket
import tempfile
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.imap_adapter import (
    IMAPAuthenticationError,
    IMAPEmailAdapter,
)
from notebookbridge.adapters.ocr_engine import (
    ImagePreprocessingOptions,
    OCREngineAdapter,
    OCRExtractionError,
)
from notebookbridge.adapters.os_scheduler import OSSchedulerAdapter, ScheduleFrequency
from notebookbridge.adapters.tray_scheduler import TrayScheduler, TraySchedulerStatus
from notebookbridge.adapters.web_clipper import MAX_CLIP_PAYLOAD_BYTES, WebClipperEndpoint
from notebookbridge.adapters.webhook_relay import (
    WebhookEndpoint,
    WebhookEvent,
    WebhookRelayHub,
    verify_signature,
)

FEATURE = "../../features/sources_discovery/adapters_iter2_resilience.feature"
TEST_AUTH_TOKEN = "iter2-token-value"  # pragma: allowlist secret  # noqa: S105
TEST_RELAY_SECRET = "iter2-relay-secret"  # pragma: allowlist secret  # noqa: S105


def _send_raw_http_post(port: int, headers: dict[str, str], body: bytes) -> int:
    header_lines = ["POST /api/clip HTTP/1.1", f"Host: 127.0.0.1:{port}", "Connection: close"]
    for key, value in headers.items():
        header_lines.append(f"{key}: {value}")
    raw_req = ("\r\n".join(header_lines) + "\r\n\r\n").encode("latin-1") + body
    with socket.create_connection(("127.0.0.1", port), timeout=3.0) as sock:
        sock.sendall(raw_req)
        response = b""
        while chunk := sock.recv(4096):
            response += chunk
    status_line = response.split(b"\r\n", 1)[0].decode("latin-1", errors="replace")
    return int(status_line.split()[1])


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    with Image.new("RGB", (8, 8), color=(255, 255, 255)) as img:
        img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@pytest.fixture
def _clipper_cleanup():
    endpoints: list[WebClipperEndpoint] = []
    yield endpoints
    for ep in endpoints:
        if ep.is_running():
            ep.stop()


# --- Scenarios ---


@scenario(FEATURE, "IMAP adapter decodes MIME parts with unknown charset without crashing")
def test_imap_unknown_charset() -> None:
    pass


@scenario(FEATURE, "IMAP adapter passes timeout and closes socket when login fails")
def test_imap_timeout_and_cleanup() -> None:
    pass


@scenario(FEATURE, "IMAP adapter rejects control characters and escapes quotes in search criteria")
def test_imap_search_sanitization() -> None:
    pass


@scenario(FEATURE, "IMAP adapter decodes non-UTF-8 message IDs safely during fetch")
def test_imap_non_utf8_message_id() -> None:
    pass


@scenario(FEATURE, "OCR engine raises OCRExtractionError on corrupt image even with preprocessing")
def test_ocr_corrupt_image_with_preprocessing() -> None:
    pass


@scenario(FEATURE, "OCR engine normalizes string paths when creating a SourceDocument")
def test_ocr_string_path_source_document() -> None:
    pass


@scenario(
    FEATURE,
    "Web clipper rejects malformed, negative, and oversized Content-Length headers",
)
def test_web_clipper_bad_content_length() -> None:
    pass


@scenario(
    FEATURE,
    "Web clipper rejects invalid UTF-8 and non-object JSON payloads with HTTP 400",
)
def test_web_clipper_bad_body() -> None:
    pass


@scenario(FEATURE, "Webhook relay handles non-JSON-serializable payloads without crashing")
def test_webhook_non_serializable_payload() -> None:
    pass


@scenario(FEATURE, "Webhook relay verify_signature returns False for non-dict inputs")
def test_webhook_verify_signature_non_dict() -> None:
    pass


@scenario(
    FEATURE,
    "Tray scheduler clears thread handle safely on repeated stop and recovers after errors",
)
def test_tray_scheduler_stop_and_recovery() -> None:
    pass


@scenario(FEATURE, "OS scheduler escapes unescaped percent signs in Linux crontab commands")
def test_os_scheduler_crontab_percent_escape() -> None:
    pass


@scenario(
    FEATURE,
    "OS scheduler writes macOS launchd plist atomically without leaving temp files on error",
)
def test_os_scheduler_macos_atomic_plist() -> None:
    pass


# --- IMAP steps ---


@given("a raw MIME email containing text and HTML parts with unknown charset")
def given_mime_unknown_charset(ctx: dict[str, Any]) -> None:
    ctx["raw_mime"] = (
        b"From: sender@example.com\r\n"
        b"Subject: Charset Test\r\n"
        b"MIME-Version: 1.0\r\n"
        b'Content-Type: multipart/alternative; boundary="b1"\r\n'
        b"\r\n"
        b"--b1\r\n"
        b"Content-Type: text/plain; charset=bogus-enc-99\r\n"
        b"\r\n"
        b"hello \xff world\r\n"
        b"--b1\r\n"
        b"Content-Type: text/html; charset=bogus-enc-99\r\n"
        b"\r\n"
        b"<p>html \xff body</p>\r\n"
        b"--b1--\r\n"
    )
    ctx["adapter"] = IMAPEmailAdapter(
        username="u@example.com",
        password="pw",  # pragma: allowlist secret  # noqa: S106
    )


@when("the IMAP adapter parses the raw MIME payload")
def when_imap_parses_mime(ctx: dict[str, Any]) -> None:
    ctx["summary"] = ctx["adapter"].parse_raw_mime(ctx["raw_mime"])


@then("the parsed email body contains replacement text without raising LookupError")
def then_imap_replacement_text(ctx: dict[str, Any]) -> None:
    summary = ctx["summary"]
    assert "hello" in summary.body_text
    assert "\ufffd" in summary.body_text
    assert "<p>html" in summary.body_html
    assert "\ufffd" in summary.body_html


@given("an IMAP adapter configured with a 12 second timeout and a failing login client")
def given_imap_timeout_client(ctx: dict[str, Any]) -> None:
    fake_client = MagicMock()
    fake_client.login.side_effect = imaplib.IMAP4.error("bad creds")
    ctx["fake_client"] = fake_client
    ctx["adapter"] = IMAPEmailAdapter(
        username="u@example.com",
        password="wrong",  # pragma: allowlist secret  # noqa: S106
        timeout=12.0,
    )


@when("the IMAP adapter attempts to connect")
def when_imap_connects(ctx: dict[str, Any]) -> None:
    with patch(
        "notebookbridge.adapters.imap_adapter.imaplib.IMAP4_SSL",
        return_value=ctx["fake_client"],
    ) as mock_ssl:
        with pytest.raises(IMAPAuthenticationError):
            ctx["adapter"].connect()
        ctx["mock_ssl"] = mock_ssl


@then("IMAPAuthenticationError is raised and the created client is disconnected and cleared")
def then_imap_disconnected(ctx: dict[str, Any]) -> None:
    ctx["mock_ssl"].assert_called_once_with("imap.gmail.com", 993, timeout=12.0)
    ctx["fake_client"].close.assert_called_once()
    ctx["fake_client"].logout.assert_called_once()
    assert ctx["adapter"]._client is None  # noqa: SLF001


@given("an IMAP adapter connected to a fake client")
def given_imap_fake_connected(ctx: dict[str, Any]) -> None:
    fake_client = MagicMock()
    fake_client.select.return_value = ("OK", [b"1"])
    fake_client.search.return_value = ("OK", [b""])
    ctx["fake_client"] = fake_client
    ctx["adapter"] = IMAPEmailAdapter(
        username="u@example.com",
        password="pw",  # pragma: allowlist secret  # noqa: S106
        client=fake_client,
    )


@when("searching with a subject containing a quote and backslash")
def when_imap_search_escaped(ctx: dict[str, Any]) -> None:
    ctx["adapter"].search_inbox(subject_query=r'a"b\c')


@then("the search criteria escapes the quote and backslash safely")
def then_imap_search_escaped(ctx: dict[str, Any]) -> None:
    ctx["fake_client"].search.assert_called_once_with(None, "SUBJECT", r'"a\"b\\c"')


@then("searching with a CRLF injection payload raises ValueError")
def then_imap_search_crlf_rejected(ctx: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="control characters"):
        ctx["adapter"].search_inbox(subject_query='ok"\r\nLOGOUT')


@given("an IMAP adapter whose search returns non-UTF-8 message ID bytes")
def given_imap_non_utf8_id(ctx: dict[str, Any]) -> None:
    fake_client = MagicMock()
    fake_client.select.return_value = ("OK", [b"1"])
    fake_client.search.return_value = ("OK", [b"\xff\xfe"])
    fake_client.fetch.return_value = ("NO", [])
    ctx["fake_client"] = fake_client
    ctx["adapter"] = IMAPEmailAdapter(
        username="u@example.com",
        password="pw",  # pragma: allowlist secret  # noqa: S106
        client=fake_client,
    )


@when("the IMAP adapter searches the inbox")
def when_imap_searches(ctx: dict[str, Any]) -> None:
    ctx["messages"] = ctx["adapter"].search_inbox()


@then("fetch receives the decoded replacement ID without raising UnicodeDecodeError")
def then_imap_fetch_replacement_id(ctx: dict[str, Any]) -> None:
    ctx["fake_client"].fetch.assert_called_once_with("\ufffd\ufffd", "(RFC822)")
    assert ctx["messages"] == []


# --- OCR steps ---


@given("an available OCR engine adapter with preprocessing enabled")
def given_ocr_adapter(ctx: dict[str, Any]) -> None:
    ctx["ocr"] = OCREngineAdapter()
    ctx["options"] = ImagePreprocessingOptions(grayscale=True, binarize=True)


@when("extracting text from corrupt image bytes")
def when_ocr_corrupt(ctx: dict[str, Any]) -> None:
    with (
        patch.object(ctx["ocr"], "is_available", return_value=True),
        patch("notebookbridge.adapters.ocr_engine.pytesseract", MagicMock()),
    ):
        with pytest.raises(OCRExtractionError) as exc_info:
            ctx["ocr"].extract_text(b"not-a-valid-image", options=ctx["options"])
        ctx["error"] = exc_info.value


@then("OCRExtractionError is raised instead of a raw Pillow exception")
def then_ocr_error_raised(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], OCRExtractionError)


@given("an available OCR engine adapter and a valid PNG image passed as a string path")
def given_ocr_string_path(ctx: dict[str, Any], tmp_path: Path) -> None:
    img_path = tmp_path / "scan_page.png"
    img_path.write_bytes(_make_png_bytes())
    ctx["img_path"] = img_path
    ctx["ocr"] = OCREngineAdapter()


@when("extracting the image to a SourceDocument")
def when_ocr_to_source_doc(ctx: dict[str, Any]) -> None:
    mock_tess = MagicMock()
    mock_tess.image_to_string.return_value = "Extracted text"
    with (
        patch.object(ctx["ocr"], "is_available", return_value=True),
        patch("notebookbridge.adapters.ocr_engine.pytesseract", mock_tess),
    ):
        ctx["doc"] = ctx["ocr"].extract_to_source_document(str(ctx["img_path"]))  # type: ignore[arg-type]


@then("the SourceDocument title and source URL reflect the image file path")
def then_ocr_source_doc_metadata(ctx: dict[str, Any]) -> None:
    doc = ctx["doc"]
    assert doc.title == "scan_page.png"
    assert doc.metadata.source_url == f"file://{ctx['img_path'].resolve()}"
    assert doc.content == "Extracted text"


# --- Web Clipper steps ---


@given("a running WebClipperEndpoint configured with a test auth token")
def given_running_clipper(
    ctx: dict[str, Any],
    _clipper_cleanup: list[WebClipperEndpoint],
) -> None:
    endpoint = WebClipperEndpoint(host="127.0.0.1", port=0, auth_token=TEST_AUTH_TOKEN)
    endpoint.start()
    _clipper_cleanup.append(endpoint)
    ctx["endpoint"] = endpoint


@when("sending raw HTTP POST requests with malformed, negative, and oversized Content-Length")
def when_clipper_bad_lengths(ctx: dict[str, Any]) -> None:
    port = ctx["endpoint"].port
    ctx["statuses"] = [
        _send_raw_http_post(port, {"Content-Length": "abc"}, b""),
        _send_raw_http_post(port, {"Content-Length": "-5"}, b""),
        _send_raw_http_post(
            port,
            {"Content-Length": str(MAX_CLIP_PAYLOAD_BYTES + 1)},
            b"",
        ),
    ]


@then("the server responds with 400, 400, and 413 respectively")
def then_clipper_length_statuses(ctx: dict[str, Any]) -> None:
    assert ctx["statuses"] == [400, 400, 413]


@when("sending invalid UTF-8 bytes and a JSON array to the clip endpoint")
def when_clipper_bad_bodies(ctx: dict[str, Any]) -> None:
    port = ctx["endpoint"].port
    auth = f"Bearer {TEST_AUTH_TOKEN}"
    bad_utf8 = b"\xff\xfe\x00"
    json_array = b"[1, 2, 3]"
    ctx["statuses"] = [
        _send_raw_http_post(
            port,
            {"Authorization": auth, "Content-Length": str(len(bad_utf8))},
            bad_utf8,
        ),
        _send_raw_http_post(
            port,
            {"Authorization": auth, "Content-Length": str(len(json_array))},
            json_array,
        ),
    ]


@then("both requests are rejected with HTTP 400")
def then_clipper_both_400(ctx: dict[str, Any]) -> None:
    assert ctx["statuses"] == [400, 400]


# --- Webhook Relay steps ---


@given("a WebhookRelayHub targeting an enabled endpoint")
def given_webhook_hub(ctx: dict[str, Any]) -> None:
    ctx["hub"] = WebhookRelayHub(secret=TEST_RELAY_SECRET)
    ctx["endpoint"] = WebhookEndpoint(url="https://example.invalid/hook")


@when("dispatching an event whose payload contains a set object")
def when_webhook_bad_payload(ctx: dict[str, Any]) -> None:
    event = WebhookEvent(event_type="sync.completed", payload={"bad": {1, 2, 3}})
    ctx["result"] = ctx["hub"].dispatch_to_endpoint(ctx["endpoint"], event)
    ctx["hub"].close()


@then("dispatch returns a failed WebhookDispatchResult with zero attempts")
def then_webhook_failed_result(ctx: dict[str, Any]) -> None:
    res = ctx["result"]
    assert res.success is False
    assert res.attempts == 0
    assert res.error is not None
    assert "serialization" in res.error.lower()


@given("a WebhookRelayHub signing secret")
def given_relay_secret(ctx: dict[str, Any]) -> None:
    ctx["secret"] = TEST_RELAY_SECRET


@when("verifying signatures for None and a list payload")
def when_verify_non_dicts(ctx: dict[str, Any]) -> None:
    ctx["checks"] = [
        verify_signature(None, ctx["secret"]),  # type: ignore[arg-type]
        verify_signature(["sig"], ctx["secret"]),  # type: ignore[arg-type]
    ]


@then("both signature checks return False")
def then_verify_false(ctx: dict[str, Any]) -> None:
    assert ctx["checks"] == [False, False]


# --- Tray Scheduler steps ---


@given("a TrayScheduler with a callback that fails once then succeeds")
def given_tray_scheduler(ctx: dict[str, Any]) -> None:
    calls = {"count": 0}

    def flaky_callback() -> None:
        calls["count"] += 1
        if calls["count"] == 1:
            msg = "transient failure"
            raise RuntimeError(msg)

    ctx["scheduler"] = TrayScheduler(interval_seconds=60.0, sync_callback=flaky_callback)


@when("triggering sync twice and stopping the scheduler twice")
def when_tray_trigger_and_stop(ctx: dict[str, Any]) -> None:
    sched: TrayScheduler = ctx["scheduler"]
    ctx["first_ok"] = sched.trigger_now()
    ctx["first_err"] = sched.last_error
    ctx["second_ok"] = sched.trigger_now()
    ctx["second_err"] = sched.last_error
    sched.stop()
    sched.stop()


@then(
    "the first trigger records the error, the second succeeds, and stop clears the thread cleanly"
)
def then_tray_recovered(ctx: dict[str, Any]) -> None:
    sched: TrayScheduler = ctx["scheduler"]
    assert ctx["first_ok"] is False
    assert isinstance(ctx["first_err"], RuntimeError)
    assert ctx["second_ok"] is True
    assert ctx["second_err"] is None
    assert sched.sync_count == 1
    assert sched.status == TraySchedulerStatus.STOPPED
    assert sched._thread is None  # noqa: SLF001


# --- OS Scheduler steps ---


@given("a Linux OSSchedulerAdapter with a mocked SubprocessGuard")
def given_linux_os_scheduler(ctx: dict[str, Any]) -> None:
    guard = MagicMock()
    list_res = MagicMock(returncode=1, stdout="", stderr="no crontab for user")
    install_res = MagicMock(returncode=0, stdout="", stderr="")
    guard.run.side_effect = [list_res, install_res]
    ctx["guard"] = guard
    ctx["os_sched"] = OSSchedulerAdapter(subprocess_guard=guard, platform_name="linux", env={})


@when("installing a daily schedule whose command contains a percent sign")
def when_install_percent_cron(ctx: dict[str, Any]) -> None:
    ctx["status"] = ctx["os_sched"].install_schedule(
        ScheduleFrequency.DAILY,
        command="notebookbridge watch --run-once --notebook 100%done",
    )


@then("the written crontab entry escapes the percent sign")
def then_crontab_escaped(ctx: dict[str, Any]) -> None:
    install_call = ctx["guard"].run.call_args_list[1]
    written_crontab = install_call.kwargs["input"]
    assert r"100\%done" in written_crontab


@given("a macOS OSSchedulerAdapter with a temporary home directory")
def given_macos_os_scheduler(ctx: dict[str, Any]) -> None:
    temp_dir = tempfile.TemporaryDirectory()
    ctx["temp_dir"] = temp_dir
    guard = MagicMock()
    guard.run.return_value = MagicMock(returncode=0, stdout="", stderr="")
    ctx["os_sched"] = OSSchedulerAdapter(
        subprocess_guard=guard,
        platform_name="darwin",
        env={},
        home_dir=Path(temp_dir.name),
    )


@when("installing a daily schedule succeeds")
def when_macos_install(ctx: dict[str, Any]) -> None:
    ctx["status"] = ctx["os_sched"].install_schedule(ScheduleFrequency.DAILY, notebook="research")


@then("the plist file is written cleanly with no leftover temp files")
def then_macos_plist_clean(ctx: dict[str, Any]) -> None:
    plist_path = ctx["os_sched"]._get_plist_path()  # noqa: SLF001
    try:
        assert plist_path.is_file()
        tmp_files = list(plist_path.parent.glob("*.tmp"))
        assert tmp_files == []
    finally:
        ctx["temp_dir"].cleanup()

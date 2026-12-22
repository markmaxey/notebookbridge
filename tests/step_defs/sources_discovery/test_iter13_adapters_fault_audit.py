"""Step definitions for Iteration 13 adapters fault and security audit."""

from __future__ import annotations

import io
from email.header import Header
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.cloud_sync import AccountProfile, CloudSyncGateway
from notebookbridge.adapters.dynamic_scraper import DynamicWebScraper
from notebookbridge.adapters.gmail_scraper import GmailAttachmentScraper
from notebookbridge.adapters.ocr_engine import ImagePreprocessingOptions, OCREngineAdapter
from notebookbridge.adapters.tray_scheduler import TrayScheduler
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.services.policy import EthicalCrawlingPolicy

if TYPE_CHECKING:
    from pathlib import Path

FEATURE = "../../features/sources_discovery/iter13_adapters_fault_audit.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (8, 8), color=(128, 128, 128)).save(buf, format="PNG")
    return buf.getvalue()


class _TrackingPolicy(EthicalCrawlingPolicy):
    def __init__(self) -> None:
        super().__init__()
        self.called = False

    def can_fetch(self, url: str, user_agent: str | None = None) -> bool:
        self.called = True
        return super().can_fetch(url, user_agent)


@scenario(FEATURE, "TrayScheduler rejects boolean interval_seconds")
def test_tray_scheduler_rejects_bool_interval() -> None:
    pass


@scenario(FEATURE, "GmailAttachmentScraper disconnects created client on unexpected login error")
def test_gmail_connect_cleans_up_on_unexpected_error() -> None:
    pass


@scenario(FEATURE, "GmailAttachmentScraper rejects CR-LF and null bytes in select_folder")
def test_gmail_select_folder_rejects_control_chars() -> None:
    pass


@scenario(FEATURE, "GmailAttachmentScraper escapes embedded quotes in select_folder")
def test_gmail_select_folder_escapes_quotes() -> None:
    pass


@scenario(FEATURE, "GmailAttachmentScraper rejects CR-LF and null bytes in fetch_attachments query")
def test_gmail_fetch_query_rejects_control_chars() -> None:
    pass


@scenario(FEATURE, "GmailAttachmentScraper handles non-UTF-8 message ID bytes safely")
def test_gmail_fetch_handles_invalid_utf8_msg_id() -> None:
    pass


@scenario(FEATURE, "GmailAttachmentScraper decodes non-string Header objects safely")
def test_gmail_decode_header_handles_header_object() -> None:
    pass


@scenario(FEATURE, "CloudSyncGateway rejects cloud_target_dir inside or equal to archive_dir")
def test_cloud_sync_rejects_target_inside_archive() -> None:
    pass


@scenario(FEATURE, "DynamicWebScraper rejects non-string URL with ValidationError")
def test_dynamic_scraper_rejects_non_string_url() -> None:
    pass


@scenario(FEATURE, "DynamicWebScraper checks private IP before calling policy.can_fetch")
def test_dynamic_scraper_checks_ip_before_policy() -> None:
    pass


@scenario(FEATURE, "OCREngineAdapter rejects non-finite and boolean contrast_factor values")
def test_ocr_rejects_invalid_contrast_factor() -> None:
    pass


@given("a TrayScheduler interval of boolean True")
def given_bool_interval(ctx: dict[str, Any]) -> None:
    ctx["interval"] = True


@when("the TrayScheduler is constructed")
def when_construct_scheduler(ctx: dict[str, Any]) -> None:
    try:
        TrayScheduler(interval_seconds=ctx["interval"])
    except Exception as exc:  # noqa: BLE001
        ctx["error"] = exc


@then('a ValueError is raised containing "positive number"')
def then_value_error_positive(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx.get("error"), ValueError)
    assert "positive number" in str(ctx["error"])


@given("a GmailAttachmentScraper whose IMAP login raises RuntimeError")
def given_gmail_login_runtime_error(ctx: dict[str, Any]) -> None:
    mock_client = MagicMock()
    mock_client.login.side_effect = RuntimeError("unexpected encoding failure")
    ctx["mock_client"] = mock_client
    ctx["scraper"] = GmailAttachmentScraper(
        username="user@example.com",
        password="synthetic-password",  # noqa: S106  # pragma: allowlist secret
    )


@when("connect is called")
def when_gmail_connect(ctx: dict[str, Any]) -> None:
    with patch("imaplib.IMAP4_SSL", return_value=ctx["mock_client"]):
        try:
            ctx["scraper"].connect()
        except Exception as exc:  # noqa: BLE001
            ctx["error"] = exc


@then("the RuntimeError is propagated and the IMAP client is disconnected")
def then_runtime_error_and_disconnected(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx.get("error"), RuntimeError)
    ctx["mock_client"].logout.assert_called_once()
    assert ctx["scraper"]._client is None  # noqa: SLF001


@given("a GmailAttachmentScraper with a mock IMAP client")
def given_gmail_with_mock(ctx: dict[str, Any]) -> None:
    mock_client = MagicMock()
    mock_client.select.return_value = ("OK", [b"1"])
    ctx["mock_client"] = mock_client
    ctx["scraper"] = GmailAttachmentScraper(
        username="user@example.com",
        password="synthetic-password",  # noqa: S106  # pragma: allowlist secret
        client=mock_client,
    )


@when("select_folder is called with control characters")
def when_select_folder_crlf(ctx: dict[str, Any]) -> None:
    errors: list[Exception] = []
    for bad in ("INBOX\r\nLOGOUT", "INBOX\nEXAMINE", "INBOX\x00"):
        try:
            ctx["scraper"].select_folder(bad)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
    ctx["errors"] = errors


@then('a ValueError is raised containing "control characters"')
def then_value_error_control_chars(ctx: dict[str, Any]) -> None:
    if "errors" in ctx:
        assert len(ctx["errors"]) == 3
        for err in ctx["errors"]:
            assert isinstance(err, ValueError)
            assert "control characters" in str(err)
    else:
        assert isinstance(ctx.get("error"), ValueError)
        assert "control characters" in str(ctx["error"])


@when("select_folder is called with an embedded quote folder name")
def when_select_folder_quote(ctx: dict[str, Any]) -> None:
    ctx["result"] = ctx["scraper"].select_folder('Projects"Work')


@then("the IMAP select command receives escaped quotes")
def then_select_escaped_quotes(ctx: dict[str, Any]) -> None:
    assert ctx["result"] is True
    ctx["mock_client"].select.assert_called_once_with('"Projects\\"Work"')


@when("fetch_attachments is called with a CR-LF query")
def when_fetch_crlf_query(ctx: dict[str, Any]) -> None:
    try:
        ctx["scraper"].fetch_attachments(query="ALL\r\nNOOP")
    except Exception as exc:  # noqa: BLE001
        ctx["error"] = exc


@given("a GmailAttachmentScraper returning invalid UTF-8 message ID bytes")
def given_gmail_invalid_utf8_id(ctx: dict[str, Any]) -> None:
    mock_client = MagicMock()
    mock_client.select.return_value = ("OK", [b"1"])
    mock_client.search.return_value = ("OK", [b"\xff\xfe"])
    raw = b"From: a@example.com\r\nSubject: Hi\r\n\r\nHello"
    mock_client.fetch.return_value = ("OK", [(b"1 (RFC822 {40})", raw)])
    ctx["scraper"] = GmailAttachmentScraper(
        username="user@example.com",
        password="synthetic-password",  # noqa: S106  # pragma: allowlist secret
        client=mock_client,
    )


@when("fetch_attachments is called")
def when_fetch_attachments(ctx: dict[str, Any]) -> None:
    ctx["docs"] = ctx["scraper"].fetch_attachments()


@then("it completes without raising UnicodeDecodeError")
def then_docs_returned(ctx: dict[str, Any]) -> None:
    assert len(ctx["docs"]) == 1


@given("a GmailAttachmentScraper decoding an email Header object")
def given_gmail_header_object(ctx: dict[str, Any]) -> None:
    ctx["header"] = Header("Subject text", "utf-8")


@when("_decode_header is invoked")
def when_decode_header(ctx: dict[str, Any]) -> None:
    ctx["decoded"] = GmailAttachmentScraper._decode_header(ctx["header"])  # noqa: SLF001


@then("it returns the decoded string without raising")
def then_header_decoded(ctx: dict[str, Any]) -> None:
    assert ctx["decoded"] == "Subject text"


@given("a CloudSyncGateway profile whose cloud_target_dir is inside archive_dir")
def given_cloud_sync_nested_target(tmp_path: Path, ctx: dict[str, Any]) -> None:
    archive_dir = tmp_path / "archive"
    archive_dir.mkdir()
    (archive_dir / "note.txt").write_text("hello", encoding="utf-8")
    nested_target = archive_dir / "backup"
    gw = CloudSyncGateway()
    gw.register_profile(
        AccountProfile(
            account_id="acct1",
            display_name="Test",
            archive_dir=archive_dir,
            cloud_target_dir=nested_target,
            sync_enabled=True,
        )
    )
    ctx["gateway"] = gw
    ctx["nested_target"] = nested_target


@when("sync_archive_to_cloud is called")
def when_sync_archive(ctx: dict[str, Any]) -> None:
    try:
        ctx["gateway"].sync_archive_to_cloud("acct1")
    except Exception as exc:  # noqa: BLE001
        ctx["error"] = exc


@then("a ValueError is raised and the nested target directory is not created")
def then_nested_target_rejected(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx.get("error"), ValueError)
    assert not ctx["nested_target"].exists()


@given("a DynamicWebScraper instance")
def given_dynamic_scraper(ctx: dict[str, Any]) -> None:
    ctx["scraper"] = DynamicWebScraper()


@when("_validate_url is called with an integer URL")
def when_validate_int_url(ctx: dict[str, Any]) -> None:
    try:
        ctx["scraper"]._validate_url(123)  # type: ignore[arg-type]  # noqa: SLF001
    except Exception as exc:  # noqa: BLE001
        ctx["error"] = exc


@then("a ValidationError is raised")
def then_validation_error(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx.get("error"), ValidationError)


@given("a DynamicWebScraper with a tracking crawl policy")
def given_dynamic_scraper_tracking_policy(ctx: dict[str, Any]) -> None:
    policy = _TrackingPolicy()
    ctx["policy"] = policy
    ctx["scraper"] = DynamicWebScraper(policy=policy)


@when("_validate_url is called with a loopback IP URL")
def when_validate_loopback_url(ctx: dict[str, Any]) -> None:
    try:
        ctx["scraper"]._validate_url("http://127.0.0.1:8080/secret")  # noqa: SLF001
    except Exception as exc:  # noqa: BLE001
        ctx["error"] = exc


@then("a ValidationError is raised without calling policy.can_fetch")
def then_validation_error_without_policy(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx.get("error"), ValidationError)
    assert ctx["policy"].called is False


@given("an OCREngineAdapter and a small PNG image")
def given_ocr_and_png(ctx: dict[str, Any]) -> None:
    ctx["adapter"] = OCREngineAdapter()
    ctx["png"] = _make_png_bytes()


@when("preprocess_image is called with NaN, Inf, negative, and boolean contrast factors")
def when_ocr_invalid_contrast(ctx: dict[str, Any]) -> None:
    errors: list[Exception] = []
    for bad in (float("nan"), float("inf"), float("-inf"), -1.0, True, False):
        opts = ImagePreprocessingOptions(contrast_factor=bad)
        try:
            ctx["adapter"].preprocess_image(ctx["png"], opts)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
    ctx["errors"] = errors


@then("each invalid contrast_factor raises ValueError")
def then_all_contrast_errors_value_error(ctx: dict[str, Any]) -> None:
    assert len(ctx["errors"]) == 6
    assert all(isinstance(err, ValueError) for err in ctx["errors"])

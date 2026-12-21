"""BDD step definitions for Iteration 11 CLI, packaging, web, and IMAP audit regressions."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import WebSocketDisconnect
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.imap_adapter import EmailMessageSummary, IMAPEmailAdapter
from notebookbridge.adapters.web.routers.ws import MAX_WS_QUEUE_SIZE, websocket_status
from notebookbridge.cli.bug_reporter import GitHubBugReporter
from notebookbridge.packaging.distribution import PackageDistributionMatrix

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/security_resilience/iter11_cli_packaging_web_imap_audit.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE_FILE,
    "IMAPEmailAdapter disconnects newly created client on unexpected login exception",
)
def test_imap_connect_disconnects_on_unexpected_exception() -> None:
    """Verify newly created IMAP SSL client is cleaned up on non-IMAP/non-OS login errors."""


@scenario(
    FEATURE_FILE,
    "IMAPEmailAdapter decodes RFC 2047 encoded headers and attachment filenames",
)
def test_imap_decodes_rfc2047_headers() -> None:
    """Verify RFC 2047 UTF-8 encoded headers and attachment names are decoded to str."""


@scenario(
    FEATURE_FILE,
    "IMAPEmailAdapter handles RFC 2047 header with unknown charset without crashing",
)
def test_imap_unknown_charset_header() -> None:
    """Verify unknown charsets in RFC 2047 headers degrade cleanly without raising LookupError."""


@scenario(
    FEATURE_FILE,
    "PackageDistributionMatrix writes distinct non-overlapping RPM and PyInstaller specs",
)
def test_distribution_specs_do_not_collide() -> None:
    """Verify RPM and PyInstaller generated spec files use distinct paths and keep content."""


@scenario(
    FEATURE_FILE,
    "websocket_status uses a bounded queue and unsubscribes on disconnect",
)
def test_ws_status_uses_bounded_queue() -> None:
    """Verify /ws/status subscribes with a bounded queue and unsubscribes on disconnect."""


@scenario(
    FEATURE_FILE,
    "GitHubBugReporter submit_github_issue catches ValueError from embedded null byte",
)
def test_bug_reporter_handles_null_byte_value_error() -> None:
    """Verify subprocess ValueError (e.g. embedded null byte) returns (False, message)."""


@given(
    "an IMAPEmailAdapter that creates a mock SSL client whose login raises RuntimeError",
)
def given_imap_client_raises_runtime_error(ctx: dict[str, Any]) -> None:
    mock_client = MagicMock()
    mock_client.login.side_effect = RuntimeError("unexpected protocol failure")
    ctx["mock_client"] = mock_client
    ctx["adapter"] = IMAPEmailAdapter(
        "user@example.com",
        "test-pw",  # pragma: allowlist secret
        host="imap.example.com",
    )


@when("connect is called on the IMAPEmailAdapter")
def when_imap_connect(ctx: dict[str, Any]) -> None:
    adapter: IMAPEmailAdapter = ctx["adapter"]
    with patch(
        "notebookbridge.adapters.imap_adapter.imaplib.IMAP4_SSL",
        return_value=ctx["mock_client"],
    ):
        try:
            adapter.connect()
        except Exception as exc:  # noqa: BLE001
            ctx["exc"] = exc


@then("connect raises RuntimeError and logs out and clears the client")
def then_imap_cleaned_up(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx.get("exc"), RuntimeError)
    mock_client: MagicMock = ctx["mock_client"]
    mock_client.close.assert_called_once()
    mock_client.logout.assert_called_once()
    assert ctx["adapter"]._client is None  # noqa: SLF001


@given(
    "a raw MIME email with RFC 2047 UTF-8 encoded subject, sender, and attachment filename",
)
def given_rfc2047_mime_email(ctx: dict[str, Any]) -> None:
    """Build a raw MIME message with base64 UTF-8 encoded headers and filename."""
    raw_mime = (
        "From: =?utf-8?B?Sm9zw6k=?= <jose@example.com>\r\n"
        "Subject: =?utf-8?B?VmVyaWZ5IDEyMzQ1NiBjYWbDqQ==?=\r\n"
        "MIME-Version: 1.0\r\n"
        'Content-Type: multipart/mixed; boundary="b1"\r\n'
        "\r\n"
        "--b1\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        "\r\n"
        "Hello\r\n"
        "--b1\r\n"
        'Content-Type: text/plain; name="=?utf-8?B?csOpc3Vtw6kudHh0?="\r\n'
        "Content-Disposition: attachment; "
        'filename="=?utf-8?B?csOpc3Vtw6kudHh0?="\r\n'
        "\r\n"
        "payload\r\n"
        "--b1--\r\n"
    )
    ctx["raw_mime"] = raw_mime
    ctx["adapter"] = IMAPEmailAdapter("user@example.com", "pw")  # pragma: allowlist secret


@given("a raw MIME email with an unknown charset in the Subject header")
def given_unknown_charset_mime_email(ctx: dict[str, Any]) -> None:
    raw_mime = (
        "From: sender@example.com\r\n"
        "Subject: =?x-unknown-charset?B?SGVsbG8=?=\r\n"
        "Content-Type: text/plain; charset=utf-8\r\n"
        "\r\n"
        "Body\r\n"
    )
    ctx["raw_mime"] = raw_mime
    ctx["adapter"] = IMAPEmailAdapter("user@example.com", "pw")  # pragma: allowlist secret


@when("parse_raw_mime parses the encoded email")
def when_parse_raw_mime(ctx: dict[str, Any]) -> None:
    adapter: IMAPEmailAdapter = ctx["adapter"]
    summary = adapter.parse_raw_mime(ctx["raw_mime"])
    ctx["summary"] = summary


@then("the decoded summary fields match plain text and the OTP code is extracted")
def then_decoded_fields_and_otp(ctx: dict[str, Any]) -> None:
    summary: EmailMessageSummary = ctx["summary"]
    adapter: IMAPEmailAdapter = ctx["adapter"]
    assert isinstance(summary.subject, str)
    assert summary.subject == "Verify 123456 caf\u00e9"
    assert "Jos\u00e9" in summary.sender
    assert len(summary.attachments) == 1
    assert summary.attachments[0][0] == "r\u00e9sum\u00e9.txt"
    assert adapter.extract_verification_code(summary) == "123456"


@then("the decoded summary subject is a string containing replacement text")
def then_unknown_charset_decoded(ctx: dict[str, Any]) -> None:
    summary: EmailMessageSummary = ctx["summary"]
    assert isinstance(summary.subject, str)
    assert summary.subject == "Hello"


@given("a PackageDistributionMatrix instance and a temporary output directory")
def given_distribution_matrix_and_dir(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["matrix"] = PackageDistributionMatrix()
    ctx["out_dir"] = tmp_path / "dist_specs"


@when("generate_distribution_specs is called on the output directory")
def when_generate_distribution_specs(ctx: dict[str, Any]) -> None:
    matrix: PackageDistributionMatrix = ctx["matrix"]
    ctx["generated"] = matrix.generate_distribution_specs(ctx["out_dir"])
    ctx["validation"] = matrix.validate_package_specs(ctx["out_dir"])


@then(
    "the RPM and PyInstaller spec paths are distinct and contain their own template headers",
)
def then_rpm_and_pyinstaller_distinct(ctx: dict[str, Any]) -> None:
    generated: dict[str, Path] = ctx["generated"]
    rpm_path = generated["rpm"]
    pyi_path = generated["pyinstaller"]
    assert rpm_path != pyi_path
    assert rpm_path.name == "notebookbridge.rpm.spec"
    assert pyi_path.name == "notebookbridge.spec"
    assert "Name:" in rpm_path.read_text(encoding="utf-8")
    assert "Analysis(" in pyi_path.read_text(encoding="utf-8")
    assert all(ctx["validation"].values())


@given("a mock EventHub and WebSocket client that disconnects after accepting")
def given_mock_ws_and_hub(ctx: dict[str, Any]) -> None:
    subscribed_queues: list[asyncio.Queue[Any]] = []
    unsubscribed_queues: list[asyncio.Queue[Any]] = []

    class _FakeHub:
        def subscribe(self, q: asyncio.Queue[Any]) -> None:
            subscribed_queues.append(q)

        def unsubscribe(self, q: asyncio.Queue[Any]) -> None:
            unsubscribed_queues.append(q)

    ws = MagicMock()
    ws.accept = AsyncMock()
    ws.send_json = AsyncMock(side_effect=WebSocketDisconnect())
    ws.app.state.event_hub = _FakeHub()

    ctx["ws"] = ws
    ctx["subscribed"] = subscribed_queues
    ctx["unsubscribed"] = unsubscribed_queues


@when("websocket_status handles the connection")
def when_ws_status_runs(ctx: dict[str, Any]) -> None:
    async def _run() -> None:
        task = asyncio.create_task(websocket_status(ctx["ws"]))
        await asyncio.sleep(0)
        assert ctx["subscribed"], "Expected websocket_status to subscribe a queue"
        fake_event = MagicMock()
        fake_event.to_dict.return_value = {"event_type": "ping"}
        ctx["subscribed"][0].put_nowait(fake_event)
        await task

    asyncio.run(_run())


@then(
    "the subscribed queue has a positive maxsize matching MAX_WS_QUEUE_SIZE and is unsubscribed",
)
def then_ws_queue_bounded_and_unsubscribed(ctx: dict[str, Any]) -> None:
    subscribed: list[asyncio.Queue[Any]] = ctx["subscribed"]
    unsubscribed: list[asyncio.Queue[Any]] = ctx["unsubscribed"]
    assert len(subscribed) == 1
    assert subscribed[0].maxsize == MAX_WS_QUEUE_SIZE
    assert MAX_WS_QUEUE_SIZE > 0
    assert unsubscribed == subscribed


@given("a GitHubBugReporter and a mocked gh binary on PATH")
def given_bug_reporter(ctx: dict[str, Any]) -> None:
    ctx["reporter"] = GitHubBugReporter()


@when("submit_github_issue is called with an embedded null byte in the body")
def when_submit_with_null_byte(ctx: dict[str, Any]) -> None:
    reporter: GitHubBugReporter = ctx["reporter"]
    with (
        patch("shutil.which", return_value="/usr/bin/gh"),
        patch("subprocess.run", side_effect=ValueError("embedded null byte")),
    ):
        ok, msg = reporter.submit_github_issue("Bug title", "bad\x00body")
    ctx["submit_ok"] = ok
    ctx["submit_msg"] = msg


@then("submit_github_issue returns False with a failure message")
def then_submit_returns_false(ctx: dict[str, Any]) -> None:
    assert ctx["submit_ok"] is False
    assert "Failed to run GitHub CLI" in ctx["submit_msg"]

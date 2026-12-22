"""BDD step definitions for Iteration 4 security and hostile-input hardening."""

from __future__ import annotations

import http.client
import json
import subprocess
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

if TYPE_CHECKING:
    from pathlib import Path

import httpx
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.dynamic_scraper import DynamicWebScraper
from notebookbridge.adapters.playwright_gateway import (
    PlaywrightNotebookLMGateway,
    validate_wsl_profile_path,
)
from notebookbridge.adapters.web_clipper import WebClipperEndpoint
from notebookbridge.adapters.webhook_relay import (
    RetryPolicy,
    WebhookEndpoint,
    WebhookRelayHub,
)
from notebookbridge.cli import _format_safe_config_json
from notebookbridge.cli.bug_reporter import GitHubBugReporter
from notebookbridge.domain.audio_studio import (
    AudioGenerationState,
    AudioOverviewArtifactHandle,
    PodcastHostProfile,
)
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.gui.diagnostics import export_diagnostics_gui_action

FEATURE = "../../features/security_resilience/iter4_security_hostile_input.feature"

_HOSTILE_SSRF_URLS = [
    "file:///etc/passwd",
    "javascript:alert(1)",
    "data:text/html,<script>alert(1)</script>",
    "http://127.0.0.1:8080/admin",
    "http://localhost/internal",
    "http://169.254.169.254/latest/meta-data/",
    "http://[::1]:8080/secret",
    "http://0.0.0.0:8000/",
    "http://10.0.0.1/private",
    "http://192.168.1.1/router",
    "http://metadata.google.internal/computeMetadata/v1/",
    "https://example.com/path\r\nX-Injected: 1",
    "https://example.com/path\x00.json",
]

_FAKE_COOKIE = "SID=fake_sid_cookie_value_123456"  # pragma: allowlist secret
_FAKE_API_KEY = "sk-fake_test_key_0123456789abcdef"  # pragma: allowlist secret
_FAKE_WEBHOOK_SECRET = "whsec_fake_secret_value_987654"  # noqa: S105 # pragma: allowlist secret
_FAKE_BEARER = "Bearer fake_bearer_token_abcdef123456"  # pragma: allowlist secret


@scenario(FEATURE, "WebhookRelayHub rejects unsafe schemes and internal SSRF targets")
def test_webhook_relay_rejects_ssrf_and_unsafe_schemes() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "DynamicWebScraper rejects SSRF loopback, metadata, private IPs, and control characters",
)
def test_dynamic_scraper_rejects_ssrf_and_control_chars() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "WebClipperEndpoint rejects unsafe URL schemes, control chars, and traversal source_id",
)
def test_web_clipper_rejects_unsafe_urls_and_source_id() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "WebClipperHandler hides internal exception details in HTTP 500 responses",
)
def test_web_clipper_hides_internal_exception_details() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "PlaywrightNotebookLMGateway blocks metadata SSRF and unsafe redirects on audio download",
)
def test_playwright_gateway_blocks_metadata_ssrf_and_redirects() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "PlaywrightNotebookLMGateway rejects null bytes and control chars in artifact_id",
)
def test_playwright_gateway_rejects_control_chars_in_artifact_id() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "validate_wsl_profile_path blocks dot-dot and mixed-case DrvFs mount paths",
)
def test_validate_wsl_profile_path_blocks_obfuscated_mnt() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "export_diagnostics_gui_action rejects backslash, nested slash, and null-byte filenames",
)
def test_export_diagnostics_rejects_hostile_filenames() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "GitHubBugReporter redacts extra_context keys, labels, cookies, and gh CLI output",
)
def test_bug_reporter_redacts_keys_labels_cookies_and_gh_output() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "GitHubBugReporter rejects hostile repository slugs in build_github_issue_url",
)
def test_bug_reporter_rejects_hostile_repo_slugs() -> None:
    """Scenario wrapper."""


@scenario(
    FEATURE,
    "CLI _format_safe_config_json redacts sensitive nested and alternate secret keys",
)
def test_format_safe_config_json_redacts_sensitive_keys() -> None:
    """Scenario wrapper."""


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


# --- WebhookRelayHub ---


@given("a WebhookRelayHub with a recording mock HTTP client")
def given_webhook_hub(ctx: dict[str, Any]) -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(str(request.url))
        return httpx.Response(200, text="ok")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    ctx["calls"] = calls
    ctx["client"] = client
    ctx["hub"] = WebhookRelayHub(
        secret="unit_test_secret",  # noqa: S106 # pragma: allowlist secret
        retry_policy=RetryPolicy(max_retries=1, backoff_factor=0.0),
        http_client=client,
    )


@when("I dispatch an event to hostile webhook endpoint URLs")
def when_dispatch_hostile_webhooks(ctx: dict[str, Any]) -> None:
    hub: WebhookRelayHub = ctx["hub"]
    event = hub.create_event("source.updated", {"id": "1"})
    results = []
    for url in _HOSTILE_SSRF_URLS:
        res = hub.dispatch_to_endpoint(WebhookEndpoint(url=url), event)
        results.append((url, res))
    ctx["results"] = results
    ctx["client"].close()
    hub.close()


@then("every hostile webhook dispatch fails without issuing an HTTP request")
def then_hostile_webhooks_blocked(ctx: dict[str, Any]) -> None:
    assert ctx["calls"] == [], f"Unexpected HTTP requests sent: {ctx['calls']}"
    for url, res in ctx["results"]:
        assert res.success is False, f"Expected failure for {url!r}"
        assert res.attempts == 0, f"Expected 0 attempts for {url!r}, got {res.attempts}"


# --- DynamicWebScraper ---


@given("a DynamicWebScraper with a fake page factory")
def given_dynamic_scraper(ctx: dict[str, Any]) -> None:
    nav_calls: list[str] = []

    class FakePage:
        def goto(self, url: str) -> None:
            nav_calls.append(url)

        def content(self) -> str:
            return "<html><body>ok</body></html>"

        def title(self) -> str:
            return "ok"

        def close(self) -> None:
            pass

    ctx["nav_calls"] = nav_calls
    ctx["scraper"] = DynamicWebScraper(page_factory=FakePage)


@when("DynamicWebScraper attempts to scrape hostile SSRF and control-char URLs")
def when_scraper_hostile_urls(ctx: dict[str, Any]) -> None:
    scraper: DynamicWebScraper = ctx["scraper"]
    outcomes: list[tuple[str, str | None]] = []
    for url in _HOSTILE_SSRF_URLS:
        try:
            scraper.scrape_url(url)
            outcomes.append((url, None))
        except ValidationError as exc:
            outcomes.append((url, str(exc)))
    ctx["outcomes"] = outcomes


@then("every hostile scrape URL is rejected with ValidationError without navigating")
def then_scraper_rejected(ctx: dict[str, Any]) -> None:
    assert ctx["nav_calls"] == [], f"Unexpected page.goto calls: {ctx['nav_calls']}"
    for url, err in ctx["outcomes"]:
        assert err is not None, f"Expected ValidationError for {url!r}"


# --- WebClipperEndpoint ---


@given("a WebClipperEndpoint without authentication")
def given_clipper_no_auth(ctx: dict[str, Any]) -> None:
    ctx["endpoint"] = WebClipperEndpoint(host="127.0.0.1", port=0)


@when("WebClipperEndpoint receives clips with unsafe URLs or traversal source IDs")
def when_clipper_hostile_inputs(ctx: dict[str, Any]) -> None:
    endpoint: WebClipperEndpoint = ctx["endpoint"]
    cases = [
        {"url": "javascript:alert(1)", "content": "x"},
        {"url": "data:text/html,<script>alert(1)</script>", "content": "x"},
        {"url": "file:///etc/passwd", "content": "x"},
        {"url": "https://example.com/\r\nX-Hdr: 1", "content": "x"},
        {"url": "https://example.com/\x00foo", "content": "x"},
        {"url": "https://example.com/ok", "content": "x", "source_id": "../../etc/passwd"},
        {"url": "https://example.com/ok", "content": "x", "source_id": "bad\\id"},
        {"url": "https://example.com/ok", "content": "x", "source_id": "bad\x00id"},
    ]
    outcomes: list[tuple[dict[str, Any], bool]] = []
    for payload in cases:
        try:
            endpoint.handle_clip_request(payload)
            outcomes.append((payload, False))
        except ValueError:
            outcomes.append((payload, True))
    ctx["clip_outcomes"] = outcomes


@then("every hostile clip request raises ValueError")
def then_clipper_rejected(ctx: dict[str, Any]) -> None:
    for payload, raised in ctx["clip_outcomes"]:
        assert raised is True, f"Expected ValueError for payload {payload!r}"


@given("a running WebClipperEndpoint whose handler raises an internal exception with a secret path")
def given_clipper_internal_error(ctx: dict[str, Any]) -> None:
    endpoint = WebClipperEndpoint(host="127.0.0.1", port=0)

    def boom(_payload: Any, token_header: str | None = None) -> dict[str, Any]:
        del token_header
        msg = "db crash at /secret/internal/token_file"
        raise RuntimeError(msg)

    endpoint.handle_clip_request = boom  # type: ignore[method-assign]
    endpoint.start()
    ctx["endpoint"] = endpoint


@when("an HTTP client posts a valid clip request to /api/clip")
def when_http_post_clip(ctx: dict[str, Any]) -> None:
    endpoint: WebClipperEndpoint = ctx["endpoint"]
    try:
        conn = http.client.HTTPConnection("127.0.0.1", endpoint.port, timeout=3.0)
        body = json.dumps({"url": "https://example.com/ok", "content": "hello"})
        conn.request("POST", "/api/clip", body=body, headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        ctx["status"] = resp.status
        ctx["body"] = resp.read().decode("utf-8")
        conn.close()
    finally:
        endpoint.stop()


@then("the HTTP 500 response omits the internal exception detail")
def then_clipper_500_sanitized(ctx: dict[str, Any]) -> None:
    assert ctx["status"] == 500
    assert "/secret/internal/token_file" not in ctx["body"]
    assert "db crash" not in ctx["body"]


# --- PlaywrightNotebookLMGateway ---


@given("a PlaywrightNotebookLMGateway with a mocked httpx client")
def given_pgw_mocked_httpx(ctx: dict[str, Any]) -> None:
    ctx["gateway"] = PlaywrightNotebookLMGateway(page_factory=MagicMock)


@when("the gateway attempts to download audio from metadata or redirecting-to-metadata URLs")
def when_pgw_downloads_unsafe_urls(ctx: dict[str, Any]) -> None:
    gateway: PlaywrightNotebookLMGateway = ctx["gateway"]
    outcomes: list[tuple[str, bool]] = []
    direct_urls = [
        "file:///etc/passwd",
        "http://169.254.169.254/latest/meta-data/",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://[fe80::1]/secret",
        "https://example.com/a\r\nX-Injected: 1",
    ]

    def fake_direct_get(*_args: Any, **_kwargs: Any) -> httpx.Response:
        msg = "network should not be called for unsafe URLs"
        raise AssertionError(msg)

    with patch(
        "notebookbridge.adapters.playwright_gateway.httpx.get",
        side_effect=fake_direct_get,
    ):
        for url in direct_urls:
            try:
                gateway._download_audio_bytes(url)  # noqa: SLF001
                outcomes.append((url, False))
            except ValidationError:
                outcomes.append((url, True))

    redirect_resp = httpx.Response(
        302,
        headers={"Location": "http://169.254.169.254/latest/meta-data/"},
        request=httpx.Request("GET", "https://cdn.example.com/audio.mp3"),
    )

    def fake_get(*_args: Any, **_kwargs: Any) -> httpx.Response:
        return redirect_resp

    with patch("notebookbridge.adapters.playwright_gateway.httpx.get", side_effect=fake_get):
        try:
            gateway._download_audio_bytes("https://cdn.example.com/audio.mp3")  # noqa: SLF001
            outcomes.append(("redirect-to-metadata", False))
        except ValidationError:
            outcomes.append(("redirect-to-metadata", True))

    ctx["pgw_outcomes"] = outcomes


@then("every unsafe audio download fails with ValidationError")
def then_pgw_unsafe_downloads_blocked(ctx: dict[str, Any]) -> None:
    for label, raised in ctx["pgw_outcomes"]:
        assert raised is True, f"Expected ValidationError for {label!r}"


@given("a PlaywrightNotebookLMGateway configured with a fake authenticated page")
def given_pgw_fake_page(ctx: dict[str, Any]) -> None:
    fake_page = MagicMock()
    fake_page.audio_bytes = b"MP3DATA"
    fake_page.transcript_segments = []
    ctx["gateway"] = PlaywrightNotebookLMGateway(page_factory=lambda: fake_page)


@when("download_audio_and_transcript is called with null-byte or control-char artifact IDs")
def when_pgw_bad_artifact_ids(ctx: dict[str, Any], tmp_path: Path) -> None:
    gateway: PlaywrightNotebookLMGateway = ctx["gateway"]
    bad_ids = ["audio\x00.mp3", "audio\r\nname", "audio\nname"]
    outcomes: list[tuple[str, bool]] = []
    for bad_id in bad_ids:
        handle = AudioOverviewArtifactHandle(
            artifact_id=bad_id,
            notebook_id="nb1",
            host_profile=PodcastHostProfile(focus_prompt="test"),
            state=AudioGenerationState.COMPLETED,
            audio_url="",
        )
        try:
            gateway.download_audio_and_transcript(handle, tmp_path)
            outcomes.append((bad_id, False))
        except ValidationError:
            outcomes.append((bad_id, True))
    ctx["artifact_outcomes"] = outcomes


@then("every invalid artifact_id raises ValidationError")
def then_pgw_bad_artifact_ids_rejected(ctx: dict[str, Any]) -> None:
    for bad_id, raised in ctx["artifact_outcomes"]:
        assert raised is True, f"Expected ValidationError for {bad_id!r}"


@given("a WSL environment with WSL_DISTRO_NAME set")
def given_wsl_env(ctx: dict[str, Any]) -> None:
    ctx["env"] = {"WSL_DISTRO_NAME": "Ubuntu"}


@when("validate_wsl_profile_path checks obfuscated /mnt profile paths")
def when_check_obfuscated_wsl_paths(ctx: dict[str, Any]) -> None:
    paths = [
        "/tmp/../mnt/c/Users/alice/profile",  # noqa: S108
        "/MNT/c/Users/alice/profile",
        "//mnt/d/profile",
        r"\mnt\c\Users\alice\profile",
    ]
    outcomes: list[tuple[str, bool]] = []
    for p in paths:
        try:
            validate_wsl_profile_path(p, env=ctx["env"])
            outcomes.append((p, False))
        except ValidationError:
            outcomes.append((p, True))
    ctx["wsl_outcomes"] = outcomes


@then("every obfuscated WSL /mnt path raises ValidationError")
def then_wsl_paths_rejected(ctx: dict[str, Any]) -> None:
    for p, raised in ctx["wsl_outcomes"]:
        assert raised is True, f"Expected ValidationError for {p!r}"


# --- gui/diagnostics.py ---


@given("a temporary diagnostics destination directory")
def given_diag_dir(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["dest"] = tmp_path / "diag_out"


@when("export_diagnostics_gui_action is called with hostile output filenames")
def when_diag_hostile_names(ctx: dict[str, Any]) -> None:
    names = [
        r"..\..\evil.zip",
        "subdir/evil.zip",
        "bad\x00name.zip",
        "/tmp/escape.zip",  # noqa: S108
        "..",
    ]
    outcomes: list[tuple[str, bool]] = []
    for name in names:
        try:
            export_diagnostics_gui_action(ctx["dest"], output_name=name)
            outcomes.append((name, False))
        except ValidationError:
            outcomes.append((name, True))
    ctx["diag_outcomes"] = outcomes


@then("every hostile diagnostic filename raises ValidationError")
def then_diag_hostile_rejected(ctx: dict[str, Any]) -> None:
    for name, raised in ctx["diag_outcomes"]:
        assert raised is True, f"Expected ValidationError for {name!r}"


# --- cli/bug_reporter.py ---


@given("a GitHubBugReporter instance")
def given_bug_reporter(ctx: dict[str, Any]) -> None:
    ctx["reporter"] = GitHubBugReporter()


@when("I generate reports, concise URLs, and submit issues containing secrets and cookies")
def when_bug_reporter_secrets(ctx: dict[str, Any]) -> None:
    reporter: GitHubBugReporter = ctx["reporter"]
    md = reporter.generate_report_markdown(
        error_message=f"err {_FAKE_COOKIE}",
        traceback_str=f"Set-Cookie: {_FAKE_COOKIE}\n{_FAKE_BEARER}",
        extra_context={f"key_{_FAKE_API_KEY}": "val"},
    )
    concise_url = reporter.build_concise_issue_url(
        title=f"Bug prefix {'x' * 80} Cookie: {_FAKE_COOKIE}",
        active_view=f"view {_FAKE_COOKIE}",
        attachment_name=f"{_FAKE_COOKIE}.zip",
    )
    full_url = reporter.build_github_issue_url(
        title="t",
        body="b",
        labels=[f"lbl-{_FAKE_API_KEY}", f"c-{_FAKE_COOKIE}"],
    )
    fake_proc = subprocess.CompletedProcess(
        args=["gh"],
        returncode=1,
        stdout="",
        stderr=f"auth failed Cookie: {_FAKE_COOKIE} {_FAKE_API_KEY}",
    )
    with (
        patch("notebookbridge.cli.bug_reporter.shutil.which", return_value="/usr/bin/gh"),
        patch("notebookbridge.cli.bug_reporter.subprocess.run", return_value=fake_proc) as mock_run,
    ):
        ok, err_msg = reporter.submit_github_issue(
            title=f"Title {_FAKE_COOKIE}",
            body=f"Body {_FAKE_API_KEY}",
        )
        cmd_args = " ".join(mock_run.call_args.args[0])
    ctx["outputs"] = [md, concise_url, full_url, err_msg, cmd_args]
    ctx["submit_ok"] = ok


@then("no raw secret, token, or cookie appears in generated output or errors")
def then_bug_reporter_redacted(ctx: dict[str, Any]) -> None:
    assert ctx["submit_ok"] is False
    for out in ctx["outputs"]:
        assert "fake_sid_cookie_value_123456" not in out
        assert "sk-fake_test_key_0123456789abcdef" not in out
        assert "fake_bearer_token_abcdef123456" not in out


@when("build_github_issue_url is called with hostile repository slugs")
def when_bug_reporter_hostile_repos(ctx: dict[str, Any]) -> None:
    reporter: GitHubBugReporter = ctx["reporter"]
    repos = [
        "evil.com/x#fragment",
        "owner/repo?redirect=https://evil.com",
        "../../admin",
        "owner/repo\r\nInjected: 1",
        "just-one-segment",
    ]
    outcomes: list[tuple[str, bool]] = []
    for repo in repos:
        try:
            reporter.build_github_issue_url(title="t", body="b", repo=repo)
            outcomes.append((repo, False))
        except ValueError:
            outcomes.append((repo, True))
    ctx["repo_outcomes"] = outcomes


@then("every hostile repository slug raises ValueError")
def then_bug_reporter_hostile_repos_rejected(ctx: dict[str, Any]) -> None:
    for repo, raised in ctx["repo_outcomes"]:
        assert raised is True, f"Expected ValueError for repo {repo!r}"


# --- cli/__init__.py ---


@given("a config dictionary containing API keys, webhook secrets, tokens, and emails")
def given_config_with_secrets(ctx: dict[str, Any]) -> None:
    ctx["config"] = {
        "primary_email": "alice@example.com",
        "gemini_api_key": _FAKE_API_KEY,
        "webhook_secret": _FAKE_WEBHOOK_SECRET,
        "auth_token": "tok_fake_value_abcdef123456",  # pragma: allowlist secret
        "nested": {
            "openai_api_key": _FAKE_API_KEY,
            "password": "super_secret_password_123",  # pragma: allowlist secret
            "safe_option": "enabled",
        },
    }


@when("_format_safe_config_json formats the configuration")
def when_format_config(ctx: dict[str, Any]) -> None:
    ctx["formatted"] = _format_safe_config_json(ctx["config"])


@then("no raw secret or email value appears in the formatted JSON")
def then_config_redacted(ctx: dict[str, Any]) -> None:
    text: str = ctx["formatted"]
    assert "alice@example.com" not in text
    assert _FAKE_API_KEY not in text
    assert _FAKE_WEBHOOK_SECRET not in text
    assert "tok_fake_value_abcdef123456" not in text
    assert "super_secret_password_123" not in text
    parsed = json.loads(text)
    assert parsed["nested"]["safe_option"] == "enabled"

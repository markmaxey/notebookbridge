"""BDD tests for hardened Google NotebookLM browser sign-in."""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.playwright_gateway import (
    _AUTH_CANCELLED_MSG,
    _AUTH_REDIRECT_MSG,
    NOTEBOOKLM_BASE_URL,
    PlaywrightNotebookLMGateway,
    is_unauthenticated_url,
)
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.services.browser_runtime import BrowserRuntimeResolver

_FEATURE = "../../features/security_resilience/auth_google_signin_hardening.feature"


@pytest.fixture
def auth_ctx(tmp_path: Path) -> Any:
    orig_pw_path = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    try:
        yield {"tmp_path": tmp_path}
    finally:
        if orig_pw_path is None:
            os.environ.pop("PLAYWRIGHT_BROWSERS_PATH", None)
        else:
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = orig_pw_path


@scenario(
    _FEATURE,
    "Harden persistent Playwright context args and fall back to standard cache",
)
def test_harden_persistent_context_and_fallback_cache() -> None:
    pass


@scenario(
    _FEATURE,
    "Launch an un-automated browser subprocess with dedicated profile directory",
)
def test_launch_unautomated_browser_subprocess() -> None:
    pass


@scenario(
    _FEATURE,
    "Surface clean cancellation and redirect errors during authenticate",
)
def test_authenticate_cancellation_and_redirect_errors() -> None:
    pass


@given(
    "a BrowserRuntimeResolver with an empty managed cache and a populated standard "
    "ms-playwright cache"
)
def given_fallback_cache_resolver(
    auth_ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    tmp_path: Path = auth_ctx["tmp_path"]
    fake_home = tmp_path / "home"
    managed = tmp_path / "managed_cache" / "NotebookBridge" / "ms-playwright"
    standard = fake_home / ".cache" / "ms-playwright"
    fake_bin = standard / "chromium-1255" / "chrome-linux64" / "chrome"
    fake_bin.parent.mkdir(parents=True)
    fake_bin.write_text("#!/bin/sh\n", encoding="utf-8")

    auth_ctx["orig_pw_path"] = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", "")
    monkeypatch.setattr(Path, "home", lambda: fake_home)
    monkeypatch.setattr(
        "notebookbridge.services.browser_runtime.platformdirs.user_cache_dir",
        lambda _app: str(tmp_path / "managed_cache" / "NotebookBridge"),
    )

    resolver = BrowserRuntimeResolver(
        platform_name="linux",
        executable_finder=lambda _channel: None,
    )
    auth_ctx["resolver"] = resolver
    auth_ctx["managed"] = managed
    auth_ctx["standard"] = standard
    auth_ctx["fake_bin"] = fake_bin


@when("resolve_browsers_dir and launch_persistent_context are called")
def when_resolve_and_launch(auth_ctx: dict[str, Any]) -> None:
    resolver: BrowserRuntimeResolver = auth_ctx["resolver"]
    captured: dict[str, Any] = {}

    def _fake_launch(**kwargs: Any) -> SimpleNamespace:
        captured.update(kwargs)
        return SimpleNamespace(pages=[], close=lambda: None)

    fake_pw = SimpleNamespace(chromium=SimpleNamespace(launch_persistent_context=_fake_launch))
    try:
        exe_path = resolver.resolve_executable_path()
        # Populate managed cache so launch_persistent_context proceeds without real OS browsers
        (auth_ctx["managed"] / "chromium-1255").mkdir(parents=True, exist_ok=True)
        resolver.launch_persistent_context(
            fake_pw,
            auth_ctx["tmp_path"] / "profile",
            headless=True,
        )
    finally:
        orig = auth_ctx.get("orig_pw_path")
        if orig is None:
            os.environ.pop("PLAYWRIGHT_BROWSERS_PATH", None)
        else:
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = orig
    auth_ctx["exe_path"] = exe_path
    auth_ctx["captured_kwargs"] = captured


@then("resolve_browsers_dir falls back to the standard ms-playwright cache directory")
def then_fallback_dir(auth_ctx: dict[str, Any]) -> None:
    assert auth_ctx["exe_path"] == auth_ctx["fake_bin"]


@then(
    "launch_persistent_context omits --enable-automation and adds "
    "--disable-blink-features=AutomationControlled"
)
def then_launch_args_hardened(auth_ctx: dict[str, Any]) -> None:
    kwargs = auth_ctx["captured_kwargs"]
    assert "--enable-automation" in kwargs["ignore_default_args"]
    assert "--disable-blink-features=AutomationControlled" in kwargs["args"]


@given("a BrowserRuntimeResolver detecting a Chrome executable")
def given_chrome_resolver(auth_ctx: dict[str, Any]) -> None:
    fake_chrome = auth_ctx["tmp_path"] / "google-chrome"
    fake_chrome.write_text("#!/bin/sh\n", encoding="utf-8")
    resolver = BrowserRuntimeResolver(
        platform_name="linux",
        executable_finder=lambda ch: fake_chrome if ch == "chrome" else None,
    )
    auth_ctx["resolver"] = resolver
    auth_ctx["fake_chrome"] = fake_chrome


@when("launch_unautomated_browser is called for NotebookLM")
def when_launch_unautomated(auth_ctx: dict[str, Any]) -> None:
    recorded: dict[str, Any] = {}
    fake_proc = MagicMock()

    def _fake_popen(cmd: list[str], **kwargs: Any) -> MagicMock:
        recorded["cmd"] = cmd
        recorded["kwargs"] = kwargs
        return fake_proc

    profile = auth_ctx["tmp_path"] / "nb_profile"
    resolver: BrowserRuntimeResolver = auth_ctx["resolver"]
    proc = resolver.launch_unautomated_browser(
        NOTEBOOKLM_BASE_URL,
        profile,
        popen_fn=_fake_popen,
    )
    auth_ctx["recorded"] = recorded
    auth_ctx["profile"] = profile
    auth_ctx["proc"] = proc


@then(
    "subprocess.Popen receives the browser binary, --user-data-dir, and URL "
    "with no automation flags"
)
def then_popen_clean(auth_ctx: dict[str, Any]) -> None:
    cmd: list[str] = auth_ctx["recorded"]["cmd"]
    assert cmd[0] == str(auth_ctx["fake_chrome"])
    assert f"--user-data-dir={auth_ctx['profile']}" in cmd
    assert NOTEBOOKLM_BASE_URL in cmd
    joined = " ".join(cmd).lower()
    assert "enable-automation" not in joined
    assert "remote-debugging" not in joined
    assert auth_ctx["profile"].is_dir()


@given("PlaywrightNotebookLMGateway instances simulating closed page and unauthenticated redirects")
def given_error_gateways(auth_ctx: dict[str, Any]) -> None:
    profile = auth_ctx["tmp_path"] / "gw_profile"

    def _closed_page_factory() -> Any:
        page = MagicMock()
        page.url = NOTEBOOKLM_BASE_URL
        page.wait_for_selector.side_effect = RuntimeError(
            "Page.wait_for_selector: Target page, context or browser has been closed"
        )
        return page

    def _make_redirect_factory(redirect_url: str) -> Any:
        def _factory() -> Any:
            page = MagicMock()
            page.url = redirect_url
            page.wait_for_selector.return_value = None
            return page

        return _factory

    auth_ctx["gw_closed"] = PlaywrightNotebookLMGateway(
        user_data_dir=profile,
        headless=False,
        page_factory=_closed_page_factory,
    )
    auth_ctx["gw_accounts"] = PlaywrightNotebookLMGateway(
        user_data_dir=profile,
        headless=True,
        page_factory=_make_redirect_factory("https://accounts.google.com/v3/signin/identifier"),
    )
    auth_ctx["gw_trynow"] = PlaywrightNotebookLMGateway(
        user_data_dir=profile,
        headless=True,
        page_factory=_make_redirect_factory("https://notebook.google.com/trynow"),
    )


@when("authenticate is invoked on each gateway")
def when_authenticate_errors(auth_ctx: dict[str, Any]) -> None:
    errors: dict[str, str] = {}
    for key in ("gw_closed", "gw_accounts", "gw_trynow"):
        gw: PlaywrightNotebookLMGateway = auth_ctx[key]
        with pytest.raises(ValidationError) as exc_info:
            gw.authenticate(timeout_ms=1000)
        errors[key] = str(exc_info.value)
    auth_ctx["errors"] = errors


@then("closing the browser yields a clean cancellation ValidationError")
def then_clean_cancellation(auth_ctx: dict[str, Any]) -> None:
    msg = auth_ctx["errors"]["gw_closed"].lower()
    assert "cancelled" in msg
    assert "closed" in msg


@then("redirecting to accounts.google.com or trynow yields an unauthenticated ValidationError")
def then_clean_redirect_errors(auth_ctx: dict[str, Any]) -> None:
    assert is_unauthenticated_url("https://accounts.google.com/v3/signin/identifier") is True
    assert is_unauthenticated_url("https://notebook.google.com/trynow") is True
    assert is_unauthenticated_url("https://notebooklm.google.com/notebook/abc123") is False
    assert "not authenticated" in auth_ctx["errors"]["gw_accounts"].lower()
    assert "not authenticated" in auth_ctx["errors"]["gw_trynow"].lower()


@scenario(
    _FEATURE,
    "Interactive authenticate override launches un-automated browser "
    "when gateway defaults to headless",
)
def test_interactive_authenticate_override_launches_unautomated_browser() -> None:
    pass


@scenario(
    _FEATURE,
    "1-Click Re-Auth requests interactive sign-in and suppresses bug-report banner "
    "on incomplete sign-in",
)
def test_reauth_interactive_and_suppresses_bug_report_on_incomplete_signin() -> None:
    pass


@given("a headless PlaywrightNotebookLMGateway with a runtime resolver spy and stale profile lock")
def given_headless_gw_with_spy(auth_ctx: dict[str, Any]) -> None:
    profile = auth_ctx["tmp_path"] / "headless_override_profile"
    profile.mkdir(parents=True, exist_ok=True)
    stale_lock = profile / "SingletonLock"
    stale_lock.write_text("stale", encoding="utf-8")

    fake_proc = MagicMock()
    fake_proc.wait.return_value = 0

    resolver = MagicMock()
    resolver.launch_unautomated_browser.return_value = fake_proc

    def _ok_page_factory() -> Any:
        page = MagicMock()
        page.url = NOTEBOOKLM_BASE_URL
        page.wait_for_selector.return_value = None
        return page

    gw = PlaywrightNotebookLMGateway(
        user_data_dir=profile,
        headless=True,
        runtime_resolver=resolver,
    )
    auth_ctx["override_gw"] = gw
    auth_ctx["override_resolver"] = resolver
    auth_ctx["stale_lock"] = stale_lock
    auth_ctx["ok_page_factory"] = _ok_page_factory


@when("authenticate is invoked with headless=False")
def when_authenticate_headless_false(
    auth_ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    gw: PlaywrightNotebookLMGateway = auth_ctx["override_gw"]
    ok_page = auth_ctx["ok_page_factory"]()

    monkeypatch.setattr(gw, "_get_page", lambda **_kwargs: ok_page)
    monkeypatch.setattr(gw, "close", lambda: None)

    result = gw.authenticate(timeout_ms=5_000, headless=False)
    auth_ctx["override_result"] = result


@then("stale profile locks are cleared and launch_unautomated_browser is invoked")
def then_locks_cleared_and_browser_launched(auth_ctx: dict[str, Any]) -> None:
    assert auth_ctx["override_result"] is True
    assert not auth_ctx["stale_lock"].exists()
    auth_ctx["override_resolver"].launch_unautomated_browser.assert_called_once()


@given(
    "a NotebookBridgeUniversalApp mounted with a gateway that rejects headless auth "
    "or returns incomplete sign-in"
)
def given_app_for_reauth_recovery(auth_ctx: dict[str, Any]) -> None:
    tmp_path: Path = auth_ctx["tmp_path"]
    auth_calls: list[dict[str, Any]] = []
    mode: dict[str, str] = {"kind": "redirect"}

    class _Gateway:
        headless = True

        def authenticate(self, *, timeout_ms: int = 120_000, headless: bool | None = None) -> bool:
            auth_calls.append({"timeout_ms": timeout_ms, "headless": headless})
            if headless is not False or mode["kind"] == "redirect":
                raise ValidationError(_AUTH_REDIRECT_MSG)
            if mode["kind"] == "cancelled":
                raise ValidationError(_AUTH_CANCELLED_MSG)
            if mode["kind"] == "unexpected":
                crash_msg = "Unexpected transport crash"
                raise RuntimeError(crash_msg)
            return True

    app = NotebookBridgeUniversalApp(
        target_gateway=_Gateway(),
        audio_gateway=None,
        audio_download_gateway=None,
    )
    app.workspace_state.state_dir = tmp_path
    app.workspace_state.auth_required = True
    # Pre-seed an auth-redirect last_error like the one produced before clicking 1-Click Re-Auth
    app._report_error(ValidationError(_AUTH_REDIRECT_MSG))  # noqa: SLF001
    auth_ctx["app"] = app
    auth_ctx["auth_calls"] = auth_calls
    auth_ctx["mode"] = mode


@when("the user triggers 1-Click Re-Auth and sign-in is incomplete or cancelled")
def when_reauth_incomplete_or_cancelled(auth_ctx: dict[str, Any]) -> None:
    app = auth_ctx["app"]
    mode = auth_ctx["mode"]

    mode["kind"] = "redirect"
    app._on_reauth_click()  # noqa: SLF001
    auth_ctx["after_redirect_auth_required"] = app.workspace_state.auth_required
    auth_ctx["after_redirect_last_error"] = app.workspace_state.last_error
    auth_ctx["after_redirect_status"] = app._stage_status_label  # noqa: SLF001

    mode["kind"] = "cancelled"
    app._on_reauth_click()  # noqa: SLF001
    auth_ctx["after_cancel_auth_required"] = app.workspace_state.auth_required
    auth_ctx["after_cancel_last_error"] = app.workspace_state.last_error
    auth_ctx["after_cancel_status"] = app._stage_status_label  # noqa: SLF001

    mode["kind"] = "unexpected"
    app._on_reauth_click()  # noqa: SLF001
    auth_ctx["after_unexpected_last_error"] = app.workspace_state.last_error


@then(
    "authenticate receives headless=False, auth_required stays active, "
    "last_error stays cleared, and non-auth errors still report"
)
def then_reauth_behavior_verified(auth_ctx: dict[str, Any]) -> None:
    assert all(call["headless"] is False for call in auth_ctx["auth_calls"])
    assert auth_ctx["after_redirect_auth_required"] is True
    assert auth_ctx["after_redirect_last_error"] is None
    assert "sign-in" in auth_ctx["after_redirect_status"].lower()
    assert auth_ctx["after_cancel_auth_required"] is True
    assert auth_ctx["after_cancel_last_error"] is None
    assert "sign-in" in auth_ctx["after_cancel_status"].lower()
    assert auth_ctx["after_unexpected_last_error"] is not None
    assert "Unexpected" in auth_ctx["after_unexpected_last_error"].title

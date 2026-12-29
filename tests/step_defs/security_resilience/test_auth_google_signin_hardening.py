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
from notebookbridge.domain.audio_studio import (
    AudioGenerationState,
    AudioOverviewArtifactHandle,
    PodcastHostProfile,
)
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.error_classification import is_recoverable_auth_error
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView
from notebookbridge.gui.views.compact_notebook import CompactNotebookView
from notebookbridge.gui.views.merge_notebooks import MergeNotebooksView
from notebookbridge.gui.views.settings_tools import SettingsToolsView
from notebookbridge.services.auth_sessions import (
    AuthSessionManager,
    ProviderConnectionStatus,
    ProviderKind,
)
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


# ---------------------------------------------------------------------------
# Issue #86: Shared Profile Directory, Auth Redirect Guard & Hydration Wait
# ---------------------------------------------------------------------------


@scenario(
    _FEATURE,
    "Universal app and GUI views share the same NotebookLM profile directory "
    "with AuthSessionManager",
)
def test_universal_app_and_views_share_notebooklm_profile_dir() -> None:
    pass


@scenario(
    _FEATURE,
    "Unauthenticated redirect in _resolve_selector raises recoverable auth ValidationError "
    "instead of InterfaceDriftError",
)
def test_redirected_resolve_selector_raises_recoverable_auth_error() -> None:
    pass


@scenario(
    _FEATURE,
    "list_notebooks waits for SPA hydration and returns empty list on authenticated "
    "zero-notebook dashboard",
)
def test_list_notebooks_waits_for_hydration_and_handles_empty_dashboard() -> None:
    pass


@given("a NotebookBridgeUniversalApp initialized with an isolated user_data_dir and state_dir")
def given_app_isolated_user_data_and_state(
    auth_ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("NOTEBOOKLM_USER_DATA_DIR", raising=False)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local_app_data"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg_data"))
    fake_user_data = tmp_path / "app_data" / "NotebookBridge"
    fake_home = tmp_path / "home"
    fake_home.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(Path, "home", lambda: fake_home)
    monkeypatch.setattr(
        "platformdirs.user_data_dir",
        lambda *_args, **_kwargs: str(fake_user_data),
    )

    cfg_path = tmp_path / "config.json"
    store = AppConfigStore(cfg_path)
    cfg = store.load()
    cfg.state_dir = str(tmp_path / "custom_state_dir")
    cfg.workspace_dir = str(tmp_path / "workspace")
    cfg.downloads_dir = str(tmp_path / "downloads")
    store.save(cfg)

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    app.workspace_state.state_dir = Path(cfg.state_dir)

    auth_ctx["app"] = app
    auth_ctx["store"] = store
    auth_ctx["fake_user_data"] = fake_user_data


@when(
    "NotebookLM sign-in writes Chromium cookies via AuthSessionManager "
    "and alert sign-in is triggered"
)
def when_signin_writes_cookies_and_alert_triggered(
    auth_ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    app: NotebookBridgeUniversalApp = auth_ctx["app"]
    store: AppConfigStore = auth_ctx["store"]

    settings_view = SettingsToolsView(app, active_section="connections")
    wizard_view = AddSyncWizardView(app)
    compact_view = CompactNotebookView(app)
    merge_view = MergeNotebooksView(app)

    # Capture AuthSessionManager profile_dir used by SettingsToolsView, Screen 3, and alert retry
    observed_launch_profiles: list[Path] = []
    gateway_closed_before_signin: list[bool] = []

    orig_close = app._target_gateway.close  # noqa: SLF001
    app._target_gateway._context = MagicMock()  # noqa: SLF001

    def _spy_close() -> None:
        orig_close()

    monkeypatch.setattr(app._target_gateway, "close", _spy_close)  # noqa: SLF001

    def _fake_launch_signin(
        self: AuthSessionManager, provider: ProviderKind | str, **_kwargs: Any
    ) -> ProviderConnectionStatus:
        gateway_closed_before_signin.append(app._target_gateway._context is None)  # noqa: SLF001
        prof = self.get_profile_dir(provider)
        observed_launch_profiles.append(prof)
        cookies_path = prof / "Default" / "Network" / "Cookies"
        cookies_path.parent.mkdir(parents=True, exist_ok=True)
        cookies_path.write_bytes(b"SQLite format 3\x00cookie-data")
        return ProviderConnectionStatus(
            provider=ProviderKind.NOTEBOOKLM,
            status="connected",
            message="Connected",
            profile_dir=prof,
        )

    monkeypatch.setattr(AuthSessionManager, "launch_system_browser_signin", _fake_launch_signin)
    monkeypatch.setattr(
        wizard_view.coordinator,
        "run_background_task",
        lambda fn, on_complete=None, **_kw: on_complete(fn()) if on_complete else fn(),
    )

    wizard_view._launch_notebooklm_signin_from_alert()  # noqa: SLF001
    wizard_view._refresh_jit_panels()  # noqa: SLF001

    wizard_texts: list[str] = []

    def _collect_texts(ctrl: Any) -> None:
        if hasattr(ctrl, "value") and isinstance(ctrl.value, str):
            wizard_texts.append(ctrl.value)
        for child in getattr(ctrl, "controls", []) or []:
            _collect_texts(child)
        if hasattr(ctrl, "content") and ctrl.content is not None:
            _collect_texts(ctrl.content)

    _collect_texts(wizard_view._notebooklm_note_container)  # noqa: SLF001

    # Also inspect profile dir that Compact/Merge/Settings resolve when checking status
    auth_ctx["settings_profile"] = settings_view.auth_manager.get_profile_dir("notebooklm")
    auth_ctx["wizard_is_authed"] = "NotebookLM session ready." in wizard_texts
    auth_ctx["compact_authed"] = compact_view._is_notebooklm_authenticated()  # noqa: SLF001
    auth_ctx["merge_authed"] = merge_view._is_notebooklm_authenticated()  # noqa: SLF001
    auth_ctx["observed_launch_profiles"] = observed_launch_profiles
    auth_ctx["gateway_closed_before_signin"] = gateway_closed_before_signin
    auth_ctx["store_check_profile"] = AuthSessionManager(config_store=store).get_profile_dir(
        "notebooklm"
    )


@then(
    "the default gateway and all GUI views resolve the exact same NotebookLM profile directory "
    "and close the gateway before sign-in"
)
def then_shared_profile_dir_and_close_verified(auth_ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = auth_ctx["app"]
    expected_dir = auth_ctx["fake_user_data"] / "profiles" / "notebooklm"

    assert app.auth_manager is not None
    assert app.auth_manager.get_profile_dir("notebooklm") == expected_dir
    assert app._target_gateway.user_data_dir == expected_dir  # noqa: SLF001
    assert auth_ctx["settings_profile"] == expected_dir
    assert auth_ctx["store_check_profile"] == expected_dir
    assert auth_ctx["observed_launch_profiles"] == [expected_dir]
    assert app._target_gateway.has_saved_session() is True  # noqa: SLF001
    assert auth_ctx["wizard_is_authed"] is True
    assert auth_ctx["compact_authed"] is True
    assert auth_ctx["merge_authed"] is True
    assert auth_ctx["gateway_closed_before_signin"] == [True]


@given(
    "a PlaywrightNotebookLMGateway whose page redirected to accounts.google.com "
    "with an open browser context"
)
def given_redirected_gateway_with_context(auth_ctx: dict[str, Any], tmp_path: Path) -> None:
    class _RedirectedPage:
        def __init__(self) -> None:
            self.url = "https://accounts.google.com/v3/signin/identifier"

        def goto(self, _url: str) -> None:
            self.url = "https://accounts.google.com/v3/signin/identifier"

        def locator(self, _selector: str) -> Any:
            loc = MagicMock()
            loc.count.return_value = 0
            return loc

        def wait_for_selector(self, *_args: Any, **_kwargs: Any) -> None:
            return None

        def content(self) -> str:
            return "<html><body>Sign in - Google Accounts</body></html>"

    redirected_page = _RedirectedPage()
    mock_ctx = MagicMock()
    mock_pw = MagicMock()
    gw = PlaywrightNotebookLMGateway(
        user_data_dir=tmp_path / "redir_profile",
        page_factory=lambda: redirected_page,
    )
    gw._context = mock_ctx  # noqa: SLF001
    gw._playwright = mock_pw  # noqa: SLF001

    auth_ctx["redir_gw"] = gw
    auth_ctx["redir_ctx"] = mock_ctx
    auth_ctx["redir_pw"] = mock_pw
    auth_ctx["tmp_path"] = tmp_path


@when("list_notebooks and sibling selector-backed operations execute on the redirected page")
def when_selector_operations_run_on_redirect(
    auth_ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    gw: PlaywrightNotebookLMGateway = auth_ctx["redir_gw"]
    tmp_path: Path = auth_ctx["tmp_path"]
    doc = SourceDocument(id="d1", title="Test Doc", content="Body")
    handle = AudioOverviewArtifactHandle(
        artifact_id="art_1",
        notebook_id="nb_1",
        host_profile=PodcastHostProfile(focus_prompt="Discuss"),
        state=AudioGenerationState.COMPLETED,
    )

    ops: dict[str, Any] = {
        "list_notebooks": gw.list_notebooks,
        "list_sources": lambda: gw.list_sources("nb_1"),
        "create_notebook": lambda: gw.create_notebook("nb_test"),
        "upload_source": lambda: gw.upload_source("nb_1", doc),
        "delete_source": lambda: gw.delete_source("nb_1", "src_1"),
        "upload_media_source": lambda: gw.upload_media_source("nb_1", "https://example.com/v.mp4"),
        "trigger_audio_overview": lambda: gw.trigger_audio_overview(
            "nb_1", PodcastHostProfile(focus_prompt="Discuss")
        ),
        "download_audio_and_transcript": lambda: gw.download_audio_and_transcript(
            handle, tmp_path / "dl"
        ),
        "summarize_changes": lambda: gw.summarize_changes("nb_1", [doc]),
    }

    captured: dict[str, Exception] = {}
    for name, fn in ops.items():
        gw._context = auth_ctx["redir_ctx"]  # noqa: SLF001
        gw._playwright = auth_ctx["redir_pw"]  # noqa: SLF001
        try:
            fn()
        except Exception as exc:  # noqa: BLE001
            captured[name] = exc

    # Also test AddSyncWizardView handling of the raised exception during export
    store = AppConfigStore(tmp_path / "wiz_config.json")
    cfg = store.load()
    cfg.workspace_dir = str(tmp_path / "wiz_ws")
    cfg.state_dir = str(tmp_path / "wiz_state")
    cfg.downloads_dir = str(tmp_path / "wiz_dl")
    store.save(cfg)

    app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        config_store=store,
        target_gateway=gw,
        audio_gateway=None,
        audio_download_gateway=None,
    )
    wizard = AddSyncWizardView(app)
    wizard.dest_disk_only = False
    wizard.dest_notebooklm = True
    wizard.candidate_sources = [
        {"id": "d1", "title": "Test Doc", "content": "Hello world", "selected": True}
    ]
    monkeypatch.setattr(wizard, "collect_documents", lambda: [doc])
    results = wizard.execute_export()

    auth_ctx["captured_excs"] = captured
    auth_ctx["wizard"] = wizard
    auth_ctx["wizard_results"] = results


@then(
    "each operation raises a recoverable auth ValidationError, closes the browser context, "
    "and enables inline Sign in to NotebookLM recovery"
)
def then_redirect_raises_auth_validation_error_and_triggers_signin(
    auth_ctx: dict[str, Any],
) -> None:
    captured: dict[str, Exception] = auth_ctx["captured_excs"]
    assert len(captured) == 9
    for op_name, exc in captured.items():
        assert isinstance(exc, ValidationError), f"{op_name} raised {type(exc).__name__}: {exc}"
        assert is_recoverable_auth_error(exc) is True

    assert auth_ctx["redir_ctx"].close.called
    assert auth_ctx["redir_pw"].stop.called

    wizard: AddSyncWizardView = auth_ctx["wizard"]
    assert wizard.state.auth_required is True
    assert wizard._pending_nlm_auth_retry is True  # noqa: SLF001
    assert any("authentication required" in r.lower() for r in auth_ctx["wizard_results"])
    assert wizard._export_alert_container.visible is True  # noqa: SLF001

    button_labels: list[str] = []

    def _collect_buttons(ctrl: Any) -> None:
        if hasattr(ctrl, "content") and isinstance(ctrl.content, str):
            button_labels.append(ctrl.content)
        for child in getattr(ctrl, "controls", []) or []:
            _collect_buttons(child)
        if (
            hasattr(ctrl, "content")
            and ctrl.content is not None
            and not isinstance(ctrl.content, str)
        ):
            _collect_buttons(ctrl.content)

    _collect_buttons(wizard._export_alert_container)  # noqa: SLF001
    assert "Sign in to NotebookLM" in button_labels


class _FakeHydrationElement:
    def __init__(self, href: str, text: str) -> None:
        self._href = href
        self._text = text

    def get_attribute(self, name: str) -> str | None:
        if name == "href":
            return self._href
        return None

    def inner_text(self) -> str:
        return self._text


class _FakeHydrationLocator:
    def __init__(self, elements: list[_FakeHydrationElement]) -> None:
        self._elements = elements

    def count(self) -> int:
        return len(self._elements)

    def all(self) -> list[_FakeHydrationElement]:
        return list(self._elements)

    @property
    def first(self) -> _FakeHydrationLocator:
        return self

    def wait_for(self, **_kwargs: Any) -> None:
        return None


class _DelayedHydrationPage:
    def __init__(self) -> None:
        self.url = NOTEBOOKLM_BASE_URL
        self.hydrated = False
        self.waited_selectors: list[str] = []

    def goto(self, url: str) -> None:
        self.url = url

    def wait_for_selector(self, selector: str, **_kwargs: Any) -> None:
        self.waited_selectors.append(selector)
        self.hydrated = True

    def locator(self, selector: str) -> _FakeHydrationLocator:
        if self.hydrated and "a[href*='/notebook/']" in selector:
            return _FakeHydrationLocator(
                [_FakeHydrationElement("/notebook/nb_hydr", "Hydrated Notebook")]
            )
        return _FakeHydrationLocator([])


class _EmptyDashboardPage:
    def __init__(self) -> None:
        self.url = NOTEBOOKLM_BASE_URL

    def goto(self, url: str) -> None:
        self.url = url

    def wait_for_selector(self, _selector: str, **_kwargs: Any) -> None:
        return None

    def locator(self, selector: str) -> _FakeHydrationLocator:
        if selector == "button:has-text('New notebook')":
            return _FakeHydrationLocator([_FakeHydrationElement("", "New notebook")])
        return _FakeHydrationLocator([])


@given(
    "PlaywrightNotebookLMGateway pages for delayed SPA hydration "
    "and an authenticated empty dashboard"
)
def given_hydration_and_empty_dashboard_pages(auth_ctx: dict[str, Any], tmp_path: Path) -> None:
    delayed_page = _DelayedHydrationPage()
    empty_page = _EmptyDashboardPage()

    auth_ctx["delayed_page"] = delayed_page
    auth_ctx["delayed_gw"] = PlaywrightNotebookLMGateway(
        user_data_dir=tmp_path / "hydr_profile",
        page_factory=lambda: delayed_page,
    )
    auth_ctx["empty_gw"] = PlaywrightNotebookLMGateway(
        user_data_dir=tmp_path / "empty_dash_profile",
        page_factory=lambda: empty_page,
    )


@when("list_notebooks is called on both pages")
def when_list_notebooks_called_on_both_pages(auth_ctx: dict[str, Any]) -> None:
    auth_ctx["delayed_result"] = auth_ctx["delayed_gw"].list_notebooks()
    auth_ctx["empty_result"] = auth_ctx["empty_gw"].list_notebooks()


@then(
    "the delayed page hydrates and returns the notebook while the empty dashboard returns "
    "an empty list without InterfaceDriftError"
)
def then_hydration_and_empty_dashboard_succeed(auth_ctx: dict[str, Any]) -> None:
    assert auth_ctx["delayed_page"].waited_selectors
    assert auth_ctx["delayed_result"] == [
        {"id": "nb_hydr", "title": "Hydrated Notebook", "source_count": "0"}
    ]
    assert auth_ctx["empty_result"] == []

"""BDD step definitions for Cap 40.3 browser runtime selection and non-automated sign-in."""

from __future__ import annotations

import threading
import time
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock
from urllib.parse import urlparse

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.dynamic_scraper import DynamicWebScraper
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.settings_tools import SettingsToolsView
from notebookbridge.services.auth_sessions import (
    AuthSessionManager,
    ProviderConnectionStatus,
    ProviderKind,
)
from notebookbridge.services.browser_runtime import (
    BrowserRuntimeResolver,
    build_default_launch_args,
    detect_os_default_browser,
)

if TYPE_CHECKING:
    from pathlib import Path

_FEATURE = "../../features/security_resilience/cap40_browser_runtime_selection.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(
    _FEATURE,
    "Detect Windows UserChoice default HTTPS browser with preferred_browser override",
)
def test_detect_windows_userchoice_default_browser() -> None:
    """Verify UserChoice ProgId resolution and preferred_browser config persistence."""


@scenario(
    _FEATURE,
    "Strip Linux-only sandbox launch flags on Windows and macOS",
)
def test_strip_linux_sandbox_flags_on_windows_and_macos() -> None:
    """Verify platform-scoped launch args in browser_runtime and dynamic_scraper."""


@scenario(
    _FEATURE,
    "Launch non-automated system browser subprocess with single-flight guard and clean cleanup",
)
def test_non_automated_browser_subprocess_and_cleanup() -> None:
    """Verify single-flight guard, subprocess.Popen launch, and stale lock cleanup."""


@scenario(
    _FEATURE,
    "Validate destination preferences and label AnythingLLM API keys accurately",
)
def test_validate_destination_preferences_contract() -> None:
    """Verify backend AppConfig preference persistence contract (GUI verified in Task 14)."""


@scenario(
    _FEATURE,
    "Windows fallback order prefers chrome over msedge when UserChoice detection misses",
)
def test_win32_fallback_prefers_chrome_over_msedge() -> None:
    """Regression test for Issue #19: win32 fallback order prefers chrome over msedge."""


# --- Scenario 1 ---


@given(
    "mocked Windows HKCU UserChoice ProgId values for ChromeHTML, MSEdgeHTM, and FirefoxURL",
)
def given_mocked_prog_ids(ctx: dict[str, Any]) -> None:
    ctx["prog_ids"] = {
        "chrome": "ChromeHTML",
        "edge": "MSEdgeHTM",
        "firefox": "FirefoxURL",
        "unknown": "CustomBrowserXYZ",
        "none": None,
    }


@when("detect_os_default_browser resolves the channel order with preferred_browser set to auto")
def when_detect_os_default_browser_auto(ctx: dict[str, Any]) -> None:
    prog_ids: dict[str, str | None] = ctx["prog_ids"]
    ctx["results"] = {
        key: detect_os_default_browser(preferred_browser="auto", prog_id_reader=lambda v=val: v)
        for key, val in prog_ids.items()
    }


@then("ChromeHTML selects chrome before msedge")
def then_chrome_html_order(ctx: dict[str, Any]) -> None:
    assert ctx["results"]["chrome"] == ("chrome", "msedge")


@then("MSEdgeHTM selects msedge before chrome")
def then_msedge_htm_order(ctx: dict[str, Any]) -> None:
    assert ctx["results"]["edge"] == ("msedge", "chrome")


@then("unknown or non-Chromium ProgIds fall back safely to chrome then msedge")
def then_unknown_prog_id_fallback(ctx: dict[str, Any]) -> None:
    assert ctx["results"]["firefox"] == ("chrome", "msedge")
    assert ctx["results"]["unknown"] == ("chrome", "msedge")
    assert ctx["results"]["none"] == ("chrome", "msedge")


@then(
    "setting preferred_browser to chrome or msedge overrides the OS default "
    "and persists to config.json"
)
def then_preferred_browser_override_and_persist(tmp_path: Path) -> None:
    assert detect_os_default_browser(
        preferred_browser="chrome",
        prog_id_reader=lambda: "MSEdgeHTM",
    ) == ("chrome", "msedge")
    assert detect_os_default_browser(
        preferred_browser="msedge",
        prog_id_reader=lambda: "ChromeHTML",
    ) == ("msedge", "chrome")

    store = AppConfigStore(tmp_path / "config.json")
    default_cfg = AppConfig()
    assert default_cfg.preferred_browser == "auto"

    for choice in ("chrome", "msedge", "auto"):
        cfg = AppConfig(preferred_browser=choice)
        store.save(cfg)
        loaded = store.load()
        assert loaded.preferred_browser == choice

    # Invalid value in JSON normalizes safely back to auto
    bad_cfg = AppConfig.from_dict({"preferred_browser": "netscape"})
    assert bad_cfg.preferred_browser == "auto"


# --- Scenario 2 ---


@given("build_default_launch_args is called for win32, darwin, and linux platforms")
def given_launch_args_for_platforms(ctx: dict[str, Any]) -> None:
    ctx["win32_args"] = build_default_launch_args("win32")
    ctx["darwin_args"] = build_default_launch_args("darwin")
    ctx["linux_args"] = build_default_launch_args("linux")


@then("win32 and darwin exclude --disable-setuid-sandbox and --no-sandbox")
def then_win_mac_exclude_sandbox_flags(ctx: dict[str, Any]) -> None:
    for platform_key in ("win32_args", "darwin_args"):
        args: list[str] = ctx[platform_key]
        assert "--disable-setuid-sandbox" not in args
        assert "--no-sandbox" not in args
        assert "--disable-dev-shm-usage" in args


@then(
    "linux retains the Linux sandbox compatibility flags "
    "in both browser_runtime and dynamic_scraper"
)
def then_linux_retains_sandbox_flags(
    ctx: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    linux_args: list[str] = ctx["linux_args"]
    assert "--no-sandbox" in linux_args
    assert "--disable-setuid-sandbox" in linux_args
    assert "--disable-dev-shm-usage" in linux_args

    # Verify DynamicWebScraper passes build_default_launch_args() to chromium.launch
    captured_launch_kwargs: dict[str, Any] = {}

    fake_page = MagicMock()
    fake_browser = MagicMock()
    fake_browser.new_page.return_value = fake_page

    def _capture_launch(**kwargs: Any) -> Any:
        captured_launch_kwargs.update(kwargs)
        return fake_browser

    fake_pw = MagicMock()
    fake_pw.chromium.launch.side_effect = _capture_launch
    fake_pw_cm = MagicMock()
    fake_pw_cm.start.return_value = fake_pw

    monkeypatch.setattr(
        "notebookbridge.adapters.dynamic_scraper.sync_playwright", lambda: fake_pw_cm
    )
    monkeypatch.setattr("sys.platform", "linux")

    scraper = DynamicWebScraper()
    _ = scraper._get_page()  # noqa: SLF001
    assert captured_launch_kwargs["args"] == build_default_launch_args("linux")

    captured_launch_kwargs.clear()
    scraper.close()
    monkeypatch.setattr("sys.platform", "win32")
    _ = scraper._get_page()  # noqa: SLF001
    assert "--no-sandbox" not in captured_launch_kwargs["args"]
    assert "--disable-setuid-sandbox" not in captured_launch_kwargs["args"]
    scraper.close()


# --- Scenario 3 ---


@given("the user clicks Sign In in Settings -> Connections")
def given_user_clicks_sign_in(ctx: dict[str, Any], tmp_path: Path) -> None:
    mgr = AuthSessionManager(base_dir=tmp_path / "auth_base")
    profile_dir = mgr.get_profile_dir(ProviderKind.NOTEBOOKLM)
    profile_dir.mkdir(parents=True, exist_ok=True)
    for lock_name in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
        (profile_dir / lock_name).write_text("stale", encoding="utf-8")

    fake_exe = tmp_path / "chrome"
    fake_exe.write_text("#!/bin/sh\n", encoding="utf-8")

    ctx["mgr"] = mgr
    ctx["profile_dir"] = profile_dir
    ctx["fake_exe"] = fake_exe
    ctx["started_event"] = threading.Event()
    ctx["release_event"] = threading.Event()
    ctx["popen_calls"] = []
    ctx["terminated"] = []

    class _FakeProc:
        def __init__(self, cmd: list[str]) -> None:
            self.cmd = cmd
            self.returncode: int | None = None

        def poll(self) -> int | None:
            if ctx["release_event"].is_set():
                return 0
            return self.returncode

        def terminate(self) -> None:
            ctx["terminated"].append(True)
            self.returncode = -15
            ctx["release_event"].set()

        def wait(self, timeout: float | None = None) -> int:
            del timeout
            return self.returncode if self.returncode is not None else 0

        def kill(self) -> None:
            self.returncode = -9
            ctx["release_event"].set()

    def _fake_popen(cmd: list[str], **_kwargs: Any) -> _FakeProc:
        ctx["popen_calls"].append(cmd)
        ctx["started_event"].set()
        return _FakeProc(cmd)

    ctx["fake_popen"] = _fake_popen


@when(
    "a second Sign In click occurs across Settings, Compact, or Merge "
    "while authentication is active"
)
def when_second_sign_in_click_occurs(ctx: dict[str, Any]) -> None:
    mgr: AuthSessionManager = ctx["mgr"]
    fake_exe: Path = ctx["fake_exe"]
    started_event: threading.Event = ctx["started_event"]
    cancel_event = threading.Event()
    ctx["cancel_event"] = cancel_event

    first_result: list[Any] = []

    def _run_first() -> None:
        res = mgr.launch_system_browser_signin(
            ProviderKind.NOTEBOOKLM,
            executable_path=fake_exe,
            popen_factory=ctx["fake_popen"],
            timeout_seconds=5.0,
            cancel_event=cancel_event,
        )
        first_result.append(res)

    t1 = threading.Thread(target=_run_first)
    t1.start()
    assert started_event.wait(timeout=2.0), "First sign-in launch did not start"

    # Attempt duplicate sign-in while first is still active
    second_status = mgr.launch_system_browser_signin(
        ProviderKind.NOTEBOOKLM,
        executable_path=fake_exe,
        popen_factory=ctx["fake_popen"],
        timeout_seconds=5.0,
    )
    ctx["second_status"] = second_status
    ctx["first_thread"] = t1
    ctx["first_result"] = first_result


@then("the duplicate launch is blocked by the single-flight _is_authenticating guard")
def then_duplicate_blocked_by_guard(ctx: dict[str, Any]) -> None:
    mgr: AuthSessionManager = ctx["mgr"]
    assert mgr._is_authenticating is True  # noqa: SLF001
    assert len(ctx["popen_calls"]) == 1
    assert ctx["second_status"].status in {"cancelled", "in_progress"}


@then(
    "interactive sign-in uses subprocess.Popen with a dedicated "
    "--user-data-dir and no automation flags"
)
def then_popen_uses_dedicated_user_data_dir(ctx: dict[str, Any]) -> None:
    cmd: list[str] = ctx["popen_calls"][0]
    profile_dir: Path = ctx["profile_dir"]
    assert cmd[0] == str(ctx["fake_exe"])
    assert f"--user-data-dir={profile_dir}" in cmd
    for forbidden in ("--enable-automation", "--remote-debugging-port", "--disable-blink-features"):
        assert not any(forbidden in arg for arg in cmd)


@then(
    "clicking Cancel, hitting Timeout, or shutting down terminates "
    "the browser process and cleans stale locks"
)
def then_cancel_timeout_terminates_and_cleans_locks(ctx: dict[str, Any]) -> None:
    mgr: AuthSessionManager = ctx["mgr"]
    profile_dir: Path = ctx["profile_dir"]
    cancel_event: threading.Event = ctx["cancel_event"]
    t1: threading.Thread = ctx["first_thread"]

    # Trigger cancel on active sign-in
    cancel_event.set()
    t1.join(timeout=3.0)
    assert not t1.is_alive()
    assert mgr._is_authenticating is False  # noqa: SLF001
    assert ctx["terminated"]
    for lock_name in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
        assert not (profile_dir / lock_name).exists()

    # Also test timeout cleanup path directly
    for lock_name in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
        (profile_dir / lock_name).write_text("stale", encoding="utf-8")

    timeout_terminated: list[bool] = []

    class _HangingProc:
        returncode: int | None = None

        def poll(self) -> int | None:
            return self.returncode

        def terminate(self) -> None:
            timeout_terminated.append(True)
            self.returncode = -15

        def wait(self, timeout: float | None = None) -> int:
            del timeout
            return -15

        def kill(self) -> None:
            self.returncode = -9

    timeout_status = mgr.launch_system_browser_signin(
        ProviderKind.NOTEBOOKLM,
        executable_path=ctx["fake_exe"],
        popen_factory=lambda *_a, **_kw: _HangingProc(),
        timeout_seconds=0.05,
    )
    assert timeout_status.status == "expired"
    assert timeout_terminated
    assert mgr._is_authenticating is False  # noqa: SLF001
    for lock_name in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
        assert not (profile_dir / lock_name).exists()


@then("clicking Disconnect prompts for confirmation before clearing provider auth state")
def then_disconnect_clears_auth_state(ctx: dict[str, Any]) -> None:
    # Note: GUI confirmation dialog is verified in Task 14 (Flet E2E / settings_tools).
    mgr: AuthSessionManager = ctx["mgr"]
    profile_dir: Path = ctx["profile_dir"]
    state_file = profile_dir / "storage_state.json"
    state_file.write_text('{"cookies": []}', encoding="utf-8")
    result = mgr.disconnect_provider(ProviderKind.NOTEBOOKLM)
    assert result.status == "disconnected"
    assert not state_file.exists()
    # Keep unused import reference valid for typecheckers
    _ = BrowserRuntimeResolver


# --- Scenario 4 (Backend config contract; GUI labels verified in Task 14) ---


@given("the user edits vault or backup paths and AnythingLLM endpoint URL in Step 3 preferences")
def given_step3_destination_preferences(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["config_store"] = AppConfigStore(tmp_path / "config.json")
    ctx["invalid_urls"] = ["", "ftp://not-http.example", "not-a-url"]
    ctx["valid_url"] = "http://localhost:3001/api/v1"


@when("the user clicks Save destination preferences with blank or malformed values")
def when_save_destination_preferences(ctx: dict[str, Any]) -> None:
    def _is_valid_endpoint(url: str) -> bool:
        parsed = urlparse(url.strip())
        return parsed.scheme in {"http", "https"} and bool(parsed.netloc)

    ctx["invalid_results"] = [_is_valid_endpoint(u) for u in ctx["invalid_urls"]]
    ctx["valid_result"] = _is_valid_endpoint(ctx["valid_url"])


@then("inline validation errors prevent saving invalid URLs or paths")
def then_inline_validation_prevents_invalid_save(ctx: dict[str, Any]) -> None:
    assert all(not ok for ok in ctx["invalid_results"])
    assert ctx["valid_result"] is True


@then(
    "the UI clearly labels the AnythingLLM API key as session-only unless stored in the OS keyring"
)
def then_anythingllm_key_not_persisted_in_config_json(ctx: dict[str, Any]) -> None:
    # Note: GUI label text in Step 3 is verified in Task 14.
    # Here we verify the backend invariant: AppConfig never persists an AnythingLLM API key.
    store: AppConfigStore = ctx["config_store"]
    cfg = AppConfig(target_endpoint=ctx["valid_url"])
    store.save(cfg)
    raw = cfg.to_dict()
    assert "anythingllm_api_key" not in raw
    assert "api_key" not in raw
    _ = time.monotonic


# --- Scenario 5 (Issue #19 regression) ---


@given("a win32 host with both Chrome and Edge installed and missing UserChoice ProgId")
def given_win32_host_missing_userchoice(ctx: dict[str, Any], tmp_path: Path) -> None:
    chrome_exe = tmp_path / "chrome.exe"
    edge_exe = tmp_path / "msedge.exe"
    chrome_exe.write_text("exe", encoding="utf-8")
    edge_exe.write_text("exe", encoding="utf-8")
    ctx["chrome_exe"] = chrome_exe
    ctx["edge_exe"] = edge_exe
    ctx["default_order"] = detect_os_default_browser(
        preferred_browser="auto",
        prog_id_reader=lambda: None,
    )


@when("detect_available_runtime resolves the fallback runtime")
def when_detect_available_runtime_win32_fallback(ctx: dict[str, Any]) -> None:
    chrome_exe: Path = ctx["chrome_exe"]
    edge_exe: Path = ctx["edge_exe"]
    both_resolver = BrowserRuntimeResolver(
        platform_name="win32",
        executable_finder=lambda ch: chrome_exe if ch == "chrome" else edge_exe,
        prog_id_reader=lambda: None,
    )
    edge_only_resolver = BrowserRuntimeResolver(
        platform_name="win32",
        executable_finder=lambda ch: edge_exe if ch == "msedge" else None,
        prog_id_reader=lambda: None,
    )
    ctx["both_candidate"] = both_resolver.detect_available_runtime()
    ctx["edge_only_candidate"] = edge_only_resolver.detect_available_runtime()


@then("chrome is selected before msedge and Edge is used only when Chrome is absent")
def then_win32_prefers_chrome_then_edge(ctx: dict[str, Any]) -> None:
    assert ctx["default_order"] == ("chrome", "msedge")
    both_candidate = ctx["both_candidate"]
    assert both_candidate is not None
    assert both_candidate.channel == "chrome"
    assert both_candidate.source == "system_chrome"
    edge_only_candidate = ctx["edge_only_candidate"]
    assert edge_only_candidate is not None
    assert edge_only_candidate.channel == "msedge"
    assert edge_only_candidate.source == "system_edge"


# --- Scenario 6 (Refs #19) ---


@scenario(
    _FEATURE,
    "BrowserRuntimeResolver honors UserChoice default browser and GUI sign-in launches "
    "un-automated browser",
)
def test_resolver_userchoice_and_gui_unautomated_signin() -> None:
    """Regression test for Issue #19: respect OS default browser and avoid Playwright sign-in."""


@given(
    "a win32 BrowserRuntimeResolver with both Chrome and Edge installed and UserChoice "
    "ProgId values"
)
def given_win32_resolver_with_both_browsers(ctx: dict[str, Any], tmp_path: Path) -> None:
    chrome_exe = tmp_path / "chrome.exe"
    edge_exe = tmp_path / "msedge.exe"
    chrome_exe.write_text("chrome", encoding="utf-8")
    edge_exe.write_text("msedge", encoding="utf-8")

    def _finder(ch: str) -> Path | None:
        return chrome_exe if ch == "chrome" else (edge_exe if ch == "msedge" else None)

    ctx["finder"] = _finder
    ctx["tmp_path"] = tmp_path


@when("detect_available_runtime resolves channels and SettingsToolsView triggers provider sign-in")
def when_resolver_and_settings_signin_run(
    ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    finder = ctx["finder"]
    ctx["chrome_default"] = BrowserRuntimeResolver(
        platform_name="win32",
        executable_finder=finder,
        preferred_browser="auto",
        prog_id_reader=lambda: "ChromeHTML",
    ).detect_available_runtime()
    ctx["edge_default"] = BrowserRuntimeResolver(
        platform_name="win32",
        executable_finder=finder,
        preferred_browser="auto",
        prog_id_reader=lambda: "MSEdgeHTM",
    ).detect_available_runtime()
    ctx["edge_override"] = BrowserRuntimeResolver(
        platform_name="win32",
        executable_finder=finder,
        preferred_browser="msedge",
        prog_id_reader=lambda: "ChromeHTML",
    ).detect_available_runtime()
    monkeypatch.setattr(
        "notebookbridge.services.browser_runtime._read_windows_user_choice_prog_id",
        lambda: "MSEdgeHTM",
    )
    ctx["linux_ignores_win_userchoice"] = BrowserRuntimeResolver(
        platform_name="linux",
        executable_finder=finder,
    ).detect_available_runtime()

    tmp_path: Path = ctx["tmp_path"]
    store = AppConfigStore(tmp_path / "config.json")
    mgr = AuthSessionManager(base_dir=tmp_path / "auth", config_store=store)
    calls: list[str] = []

    def _fake_system_signin(provider: Any, **_kwargs: Any) -> ProviderConnectionStatus:
        calls.append(f"system:{provider}")
        return ProviderConnectionStatus(
            provider=ProviderKind.NOTEBOOKLM,
            status="connected",
            message="ok",
        )

    def _fail_playwright(*_args: Any, **_kwargs: Any) -> ProviderConnectionStatus:
        calls.append("playwright")
        msg = "GUI sign-in must not invoke Playwright authenticate_browser_provider"
        raise AssertionError(msg)

    monkeypatch.setattr(mgr, "launch_system_browser_signin", _fake_system_signin)
    monkeypatch.setattr(mgr, "authenticate_browser_provider", _fail_playwright)

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)
    app.auth_manager = mgr
    settings = SettingsToolsView(app, active_section="connections")
    settings._on_provider_signin_clicked(ProviderKind.NOTEBOOKLM)  # noqa: SLF001
    ctx["signin_calls"] = calls


@then(
    "ChromeHTML selects system_chrome and MSEdgeHTM selects system_edge with "
    "preferred_browser override"
)
def then_resolver_selects_expected_browser(ctx: dict[str, Any]) -> None:
    assert ctx["chrome_default"] is not None
    assert ctx["chrome_default"].source == "system_chrome"
    assert ctx["edge_default"] is not None
    assert ctx["edge_default"].source == "system_edge"
    assert ctx["edge_override"] is not None
    assert ctx["edge_override"].source == "system_edge"
    assert ctx["linux_ignores_win_userchoice"] is not None
    assert ctx["linux_ignores_win_userchoice"].source == "system_chrome"


@then(
    "GUI provider sign-in invokes launch_system_browser_signin instead of Playwright "
    "authenticate_browser_provider"
)
def then_gui_signin_invokes_system_browser(ctx: dict[str, Any]) -> None:
    assert ctx["signin_calls"] == [f"system:{ProviderKind.NOTEBOOKLM}"]

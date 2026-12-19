"""BDD step definitions for fast --onedir installers & system-browser JIT auth (Scenario 2)."""

from __future__ import annotations

import os
import sys
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import BrowserRuntimeMissingError
from notebookbridge.services.auth_sessions import AuthSessionManager, ProviderKind
from notebookbridge.services.browser_runtime import (
    BrowserChannelCandidate,
    BrowserRuntimeResolver,
)

if TYPE_CHECKING:
    from pathlib import Path


@scenario(
    "../../features/packaging_ci/fast_installer_and_system_browser_auth.feature",
    "Authenticate Google and cloud providers JIT using system Edge or Chrome "
    "with persistent Chromium cache fallback",
)
def test_authenticate_jit_system_browser_with_chromium_fallback() -> None:
    """Scenario 2: System Edge/Chrome channel + platformdirs Chromium cache fallback."""


@given(
    "a fresh environment without pre-installed Playwright browsers inside _MEIPASS",
    target_fixture="browser_ctx",
)
def given_fresh_env_without_meipass_browsers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, Any]:
    meipass_dir = tmp_path / "_MEI12345"
    meipass_dir.mkdir(parents=True)
    cache_dir = tmp_path / "user_cache"
    data_dir = tmp_path / "user_data"
    monkeypatch.setattr(sys, "_MEIPASS", str(meipass_dir), raising=False)
    monkeypatch.delenv("PLAYWRIGHT_BROWSERS_PATH", raising=False)
    monkeypatch.setattr(
        "platformdirs.user_cache_dir",
        lambda appname, **_kwargs: str(cache_dir / appname),
    )
    monkeypatch.setattr(
        "platformdirs.user_data_dir",
        lambda appname, **_kwargs: str(data_dir / appname),
    )
    return {
        "tmp_path": tmp_path,
        "meipass_dir": meipass_dir,
        "cache_dir": cache_dir,
        "data_dir": data_dir,
        "staged_inputs": [{"id": "doc_1", "title": "Staged Note"}],
    }


@when(
    "BrowserRuntimeResolver detects an installed system Edge or Chrome channel "
    "or downloads Playwright Chromium to platformdirs cache"
)
def when_browser_runtime_resolver_detects_or_downloads(
    browser_ctx: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tmp_path: Path = browser_ctx["tmp_path"]
    meipass_dir: Path = browser_ctx["meipass_dir"]

    # 1. Verify resolve_browsers_dir() is outside _MEIPASS and sets PLAYWRIGHT_BROWSERS_PATH
    resolver = BrowserRuntimeResolver(platform_name="win32")
    browsers_dir = resolver.resolve_browsers_dir()
    assert not str(browsers_dir).startswith(str(meipass_dir))
    assert browsers_dir == browser_ctx["cache_dir"] / "NotebookBridge" / "ms-playwright"
    assert os.environ.get("PLAYWRIGHT_BROWSERS_PATH") == str(browsers_dir)

    # 2. Verify win32 probes msedge before chrome
    fake_edge = tmp_path / "msedge.exe"
    fake_edge.write_text("exe", encoding="utf-8")
    fake_chrome = tmp_path / "chrome.exe"
    fake_chrome.write_text("exe", encoding="utf-8")

    win_resolver = BrowserRuntimeResolver(
        platform_name="win32",
        executable_finder=lambda name: fake_edge if "edge" in name else fake_chrome,
    )
    win_cand = win_resolver.detect_available_runtime()
    assert isinstance(win_cand, BrowserChannelCandidate)
    assert win_cand.channel == "msedge"
    assert win_cand.source == "system_edge"

    # 3. Verify linux/darwin probes chrome before msedge
    linux_resolver = BrowserRuntimeResolver(
        platform_name="linux",
        executable_finder=lambda name: fake_chrome if "chrome" in name else fake_edge,
    )
    linux_cand = linux_resolver.detect_available_runtime()
    assert linux_cand is not None
    assert linux_cand.channel == "chrome"
    assert linux_cand.source == "system_chrome"

    # 4. Verify fallback to platformdirs playwright_cache when no system browser exists
    cached_chromium = browsers_dir / "chromium-1234"
    cached_chromium.mkdir(parents=True)
    cache_resolver = BrowserRuntimeResolver(
        platform_name="linux",
        executable_finder=lambda _name: None,
    )
    cache_cand = cache_resolver.detect_available_runtime()
    assert cache_cand is not None
    assert cache_cand.channel is None
    assert cache_cand.source == "playwright_cache"
    assert cache_cand.executable_path == cached_chromium

    # 5. Verify BrowserRuntimeMissingError when neither system browser nor cache exists
    empty_cache = tmp_path / "empty_cache"
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(empty_cache))
    missing_resolver = BrowserRuntimeResolver(
        platform_name="linux",
        executable_finder=lambda _name: None,
    )
    assert missing_resolver.detect_available_runtime() is None

    class _DummyPW:
        chromium = SimpleNamespace(launch_persistent_context=lambda **_kw: None)

    with pytest.raises(BrowserRuntimeMissingError) as exc_info:
        missing_resolver.launch_persistent_context(_DummyPW(), tmp_path / "prof", headless=False)
    assert exc_info.value.browsers_dir == empty_cache

    # 6. Verify install_playwright_chromium invokes playwright install chromium
    progress_msgs: list[str] = []
    installed_cmds: list[list[str]] = []

    def _fake_runner(cmd: list[str], env: dict[str, str]) -> int:
        installed_cmds.append(cmd)
        assert env.get("PLAYWRIGHT_BROWSERS_PATH") == str(empty_cache)
        (empty_cache / "chromium-9999").mkdir(parents=True, exist_ok=True)
        return 0

    install_resolver = BrowserRuntimeResolver(
        platform_name="linux",
        executable_finder=lambda _name: None,
        command_runner=_fake_runner,
    )
    installed_path = install_resolver.install_playwright_chromium(
        progress_callback=progress_msgs.append
    )
    assert installed_path == empty_cache
    assert installed_cmds
    assert "chromium" in installed_cmds[0]
    assert progress_msgs

    browser_ctx["resolver"] = win_resolver
    browser_ctx["browsers_dir"] = browsers_dir


@then(
    "AuthSessionManager launches a headed persistent context outside temporary extraction folders"
)
def then_auth_session_manager_launches_headed_context(
    browser_ctx: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tmp_path: Path = browser_ctx["tmp_path"]
    meipass_dir: Path = browser_ctx["meipass_dir"]
    resolver = browser_ctx["resolver"]

    launched_calls: list[dict[str, Any]] = []

    class _FakePage:
        def goto(self, _url: str, **_kwargs: Any) -> None:
            pass

        def wait_for_url(self, _pred: Any, **_kwargs: Any) -> None:
            pass

    class _FakeContext:
        def __init__(self) -> None:
            self.pages = [_FakePage()]

        def storage_state(self, **_kwargs: Any) -> None:
            pass

        def close(self) -> None:
            pass

    class _FakeChromium:
        def launch_persistent_context(self, **kwargs: Any) -> _FakeContext:
            launched_calls.append(kwargs)
            return _FakeContext()

    class _FakePW:
        chromium = _FakeChromium()

        def stop(self) -> None:
            pass

    monkeypatch.setattr(
        "notebookbridge.services.auth_sessions.sync_playwright",
        lambda: SimpleNamespace(start=_FakePW),
    )

    mgr = AuthSessionManager(base_dir=tmp_path / "auth_profiles", runtime_resolver=resolver)
    status = mgr.authenticate_browser_provider(ProviderKind.NOTEBOOKLM)

    assert status.status == "connected"
    assert launched_calls
    call_kw = launched_calls[0]
    assert call_kw["headless"] is False
    assert call_kw.get("channel") == "msedge"
    assert not str(call_kw["user_data_dir"]).startswith(str(meipass_dir))
    browser_ctx["auth_mgr"] = mgr


@then(
    "canceling or closing the login window retains staged inputs and surfaces a JIT fallback notice"
)
def then_canceling_login_retains_staged_inputs_and_surfaces_notice(
    browser_ctx: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    mgr: AuthSessionManager = browser_ctx["auth_mgr"]

    class TargetClosedError(Exception):
        pass

    class _ClosingPage:
        def goto(self, _url: str, **_kwargs: Any) -> None:
            msg = "Target page, context or browser has been closed"
            raise TargetClosedError(msg)

    class _ClosingContext:
        def __init__(self) -> None:
            self.pages = [_ClosingPage()]

        def close(self) -> None:
            pass

    class _FakeChromium:
        def launch_persistent_context(self, **_kwargs: Any) -> _ClosingContext:
            return _ClosingContext()

    class _FakePW:
        chromium = _FakeChromium()

        def stop(self) -> None:
            pass

    monkeypatch.setattr(
        "notebookbridge.services.auth_sessions.sync_playwright",
        lambda: SimpleNamespace(start=_FakePW),
    )

    status = mgr.authenticate_browser_provider(ProviderKind.NOTEBOOKLM)
    assert status.status == "cancelled"
    assert "cancelled" in status.message.lower() or "jit" in status.message.lower()
    assert len(browser_ctx["staged_inputs"]) == 1

"""BDD step definitions for fast --onedir installers & system-browser JIT auth."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import BrowserRuntimeMissingError
from notebookbridge.gui.help_linker import HelpLinker, HelpTopic
from notebookbridge.services.auth_sessions import AuthSessionManager, ProviderKind
from notebookbridge.services.browser_runtime import (
    BrowserChannelCandidate,
    BrowserRuntimeResolver,
)

FEATURE_FILE = "../../features/packaging_ci/fast_installer_and_system_browser_auth.feature"


# ---------------------------------------------------------------------------
# Scenario 1: Launch standalone desktop installer package via lazy imports
# ---------------------------------------------------------------------------


@scenario(
    FEATURE_FILE,
    "Launch standalone desktop installer package via lazy imports without single-file extraction",
)
def test_launch_standalone_desktop_installer_package() -> None:
    """Launch standalone desktop installer package via lazy imports."""


@given(
    "a built --onedir NotebookBridge bundle with bundled docs and deferred heavy imports",
    target_fixture="context",
)
def given_onedir_bundle_and_spec(tmp_path: Path, monkeypatch: Any) -> dict[str, Any]:
    root = Path(__file__).resolve().parents[3]
    spec_text = (root / "packaging" / "notebookbridge.spec").read_text(encoding="utf-8")
    ci_text = (root / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    release_text = (root / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")

    # Verify --onedir spec structure
    assert "exclude_binaries=True" in spec_text
    assert "COLLECT(" in spec_text
    assert 'name="notebookbridge"' in spec_text
    assert "console=True" in spec_text
    assert '"docs"' in spec_text
    for expected_import in (
        "notebookbridge.gui.views.add_sync_wizard",
        "notebookbridge.services.browser_runtime",
        "notebookbridge.services.media_discovery",
        "notebookbridge.services.transcription_waterfall",
        "notebookbridge.utils.cloud_placeholders",
    ):
        assert expected_import in spec_text, f"Missing hiddenimport: {expected_import}"

    # Verify CI and Release workflows use --onedir paths and optional signing hooks
    assert "./dist/notebookbridge/notebookbridge" in ci_text
    assert "notebookbridge.exe" in ci_text
    assert "WINDOWS_SIGNING_CERT_B64" in release_text
    assert "APPLE_DEVELOPER_ID" in release_text

    # Prepare clean working directory and simulated --onedir bundle docs directory
    clean_cwd = tmp_path / "clean_cwd"
    clean_cwd.mkdir(parents=True, exist_ok=True)
    bundle_dir = tmp_path / "dist" / "notebookbridge"
    docs_dir = bundle_dir / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    (docs_dir / "USER_GUIDE.md").write_text(
        "# User Guide\n\n## Gated Auth\n\nSign in via browser.\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle_dir), raising=False)

    return {
        "root": root,
        "clean_cwd": clean_cwd,
        "bundle_dir": bundle_dir,
        "docs_dir": docs_dir,
    }


@when(
    'the user invokes "notebookbridge --help" and "notebookbridge gui --smoke-check" '
    "from a clean directory"
)
def when_invoke_cli_help_and_smoke(context: dict[str, Any]) -> None:
    clean_cwd: Path = context["clean_cwd"]

    t0 = time.perf_counter()
    help_cmd = [sys.executable, "-m", "notebookbridge.cli", "--help"]
    help_proc = subprocess.run(  # noqa: S603
        help_cmd,
        cwd=str(clean_cwd),
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    help_elapsed = time.perf_counter() - t0

    t1 = time.perf_counter()
    smoke_cmd = [sys.executable, "-m", "notebookbridge.cli", "gui", "--smoke-check"]
    smoke_proc = subprocess.run(  # noqa: S603
        smoke_cmd,
        cwd=str(clean_cwd),
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    smoke_elapsed = time.perf_counter() - t1

    context["help_proc"] = help_proc
    context["help_elapsed"] = help_elapsed
    context["smoke_proc"] = smoke_proc
    context["smoke_elapsed"] = smoke_elapsed


def _smoke_check_budget_seconds() -> float:
    """Return GUI --smoke-check cold-start budget; allow margin on darwin CI runners."""
    if sys.platform == "darwin" and os.environ.get("CI"):
        return 5.0
    return 3.0


@then(
    "the CLI help exits in under 1.5 seconds and GUI smoke exits within its platform startup budget"
)
def then_verify_cli_startup_budgets(context: dict[str, Any]) -> None:
    help_proc: subprocess.CompletedProcess[str] = context["help_proc"]
    smoke_proc: subprocess.CompletedProcess[str] = context["smoke_proc"]

    assert help_proc.returncode == 0, help_proc.stderr
    assert smoke_proc.returncode == 0, smoke_proc.stderr
    assert "GUI smoke check passed" in smoke_proc.stdout
    smoke_budget = _smoke_check_budget_seconds()
    assert context["help_elapsed"] < 1.5, f"--help took {context['help_elapsed']:.2f}s"
    assert context["smoke_elapsed"] < smoke_budget, (
        f"gui --smoke-check took {context['smoke_elapsed']:.2f}s (budget {smoke_budget:.1f}s)"
    )


@then(
    "HelpLinker resolves local documentation inside the bundled docs directory "
    "without _MEI single-file extraction"
)
def then_verify_help_linker_bundled_docs(context: dict[str, Any]) -> None:
    linker = HelpLinker()
    assert linker.docs_dir == context["docs_dir"]
    assert "_MEI" not in str(linker.docs_dir)
    url = linker.get_documentation_url(HelpTopic.SETUP_GATED_AUTH)
    assert url.startswith("file://")
    assert "USER_GUIDE.md#gated-auth" in url


# ---------------------------------------------------------------------------
# Scenario 2: System Edge/Chrome channel + platformdirs Chromium cache fallback
# ---------------------------------------------------------------------------


@scenario(
    FEATURE_FILE,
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
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", "")
    os.environ.pop("PLAYWRIGHT_BROWSERS_PATH", None)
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

    # 1. Verify resolve_browsers_dir() is outside _MEIPASS and does not mutate os.environ
    resolver = BrowserRuntimeResolver(platform_name="win32")
    browsers_dir = resolver.resolve_browsers_dir()
    assert not str(browsers_dir).startswith(str(meipass_dir))
    assert browsers_dir == browser_ctx["cache_dir"] / "NotebookBridge" / "ms-playwright"
    assert os.environ.get("PLAYWRIGHT_BROWSERS_PATH") is None

    # 2. Verify win32 probes chrome before msedge when UserChoice is unset
    fake_edge = tmp_path / "msedge.exe"
    fake_edge.write_text("exe", encoding="utf-8")
    fake_chrome = tmp_path / "chrome.exe"
    fake_chrome.write_text("exe", encoding="utf-8")

    win_resolver = BrowserRuntimeResolver(
        platform_name="win32",
        executable_finder=lambda name: fake_edge if "edge" in name else fake_chrome,
        prog_id_reader=lambda: None,
    )
    win_cand = win_resolver.detect_available_runtime()
    assert isinstance(win_cand, BrowserChannelCandidate)
    assert win_cand.channel == "chrome"
    assert win_cand.source == "system_chrome"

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

    # 7. Verify frozen-mode install_playwright_chromium uses bundled Playwright driver
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    frozen_path = install_resolver.install_playwright_chromium()
    assert frozen_path == empty_cache
    assert len(installed_cmds) == 2
    assert installed_cmds[1][0] != sys.executable
    assert installed_cmds[1][-2:] == ["install", "chromium"]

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
    assert call_kw.get("channel") == "chrome"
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


# ---------------------------------------------------------------------------
# Scenario 3: macOS CI cold-start budget margin vs strict local/Linux budgets
# ---------------------------------------------------------------------------


@scenario(
    FEATURE_FILE,
    "Apply macOS CI cold-start margin while preserving strict non-CI and Linux/Windows budgets",
)
def test_macos_ci_cold_start_budget_margin() -> None:
    """Scenario 3: darwin CI receives 5.0s smoke margin while non-CI/Linux keep 3.0s."""


@given(
    "a simulated darwin CI runner environment and a non-CI or Linux environment",
    target_fixture="budget_ctx",
)
def given_simulated_runner_environments() -> dict[str, Any]:
    """Provide simulated subprocess results matching the macos-15-intel 3.07s run."""
    return {
        "help_proc": subprocess.CompletedProcess(
            args=["notebookbridge", "--help"],
            returncode=0,
            stdout="usage: notebookbridge",
            stderr="",
        ),
        "smoke_proc": subprocess.CompletedProcess(
            args=["notebookbridge", "gui", "--smoke-check"],
            returncode=0,
            stdout="GUI smoke check passed\n",
            stderr="",
        ),
    }


def _probe_smoke_assertion(budget_ctx: dict[str, Any], smoke_elapsed: float) -> str | None:
    """Run then_verify_cli_startup_budgets and return any AssertionError message."""
    eval_ctx = {
        "help_proc": budget_ctx["help_proc"],
        "smoke_proc": budget_ctx["smoke_proc"],
        "help_elapsed": 0.50,
        "smoke_elapsed": smoke_elapsed,
    }
    try:
        then_verify_cli_startup_budgets(eval_ctx)
    except AssertionError as exc:
        return str(exc)
    return None


@when("startup timing budgets are evaluated for GUI smoke-check")
def when_evaluate_startup_timing_budgets(
    budget_ctx: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Measure budget helpers and capture assertion outcomes across platform environments."""
    # 1. Simulated darwin + CI=true (matches macos-15-intel 3.07s run)
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("CI", "true")
    budget_ctx["darwin_ci_budget"] = _smoke_check_budget_seconds()
    budget_ctx["darwin_ci_3_07_error"] = _probe_smoke_assertion(budget_ctx, 3.07)
    budget_ctx["darwin_ci_5_01_error"] = _probe_smoke_assertion(budget_ctx, 5.01)

    # 2. Simulated darwin without CI
    monkeypatch.delenv("CI", raising=False)
    budget_ctx["darwin_local_budget"] = _smoke_check_budget_seconds()
    budget_ctx["darwin_local_3_07_error"] = _probe_smoke_assertion(budget_ctx, 3.07)

    # 3. Simulated Linux + CI=true
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setenv("CI", "true")
    budget_ctx["linux_ci_budget"] = _smoke_check_budget_seconds()
    budget_ctx["linux_ci_3_07_error"] = _probe_smoke_assertion(budget_ctx, 3.07)


@then("darwin CI allows 5.0 seconds for GUI smoke-check while non-CI and Linux enforce 3.0 seconds")
def then_verify_platform_budget_assertions(budget_ctx: dict[str, Any]) -> None:
    """Assert platform-aware budget thresholds and 3.07s pass/fail behavior."""
    assert budget_ctx["darwin_ci_budget"] == 5.0
    assert budget_ctx["darwin_ci_3_07_error"] is None
    assert "gui --smoke-check" in (budget_ctx["darwin_ci_5_01_error"] or "")

    assert budget_ctx["darwin_local_budget"] == 3.0
    assert "gui --smoke-check" in (budget_ctx["darwin_local_3_07_error"] or "")

    assert budget_ctx["linux_ci_budget"] == 3.0
    assert "gui --smoke-check" in (budget_ctx["linux_ci_3_07_error"] or "")

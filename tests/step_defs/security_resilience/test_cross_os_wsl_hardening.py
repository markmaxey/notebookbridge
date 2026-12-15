"""BDD step definitions for cross-platform, WSL, and Windows resilience hardening."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.ocr_engine import (
    OCREngineAdapter,
    resolve_windows_tesseract_cmd,
)
from notebookbridge.adapters.playwright_gateway import (
    PlaywrightNotebookLMGateway,
    resolve_default_playwright_profile_dir,
    validate_wsl_profile_path,
)
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.state import IngestionState
from notebookbridge.gui.universal_app import (
    run_universal_app,
    should_fallback_to_web_gui,
)
from notebookbridge.services.subprocess_guard import (
    SubprocessGuard,
    SubprocessTimeoutError,
)

FEATURE_FILE = "../../features/security_resilience/cross_os_wsl_hardening.feature"


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


# ---------------------------------------------------------------------------
# Scenario 1: Selecting OS-native Playwright profile directories with legacy fallback
# ---------------------------------------------------------------------------


@scenario(
    FEATURE_FILE,
    "Selecting OS-native Playwright profile directories with legacy fallback",
)
def test_selecting_os_native_playwright_profiles() -> None:
    """Scenario: Selecting OS-native Playwright profile directories with legacy fallback."""


@given("Windows, macOS, and Linux environment configurations", target_fixture="context")
def given_os_env_configs(tmp_path: Path) -> dict[str, Any]:
    win_home = tmp_path / "win_home"
    mac_home = tmp_path / "mac_home"
    linux_home = tmp_path / "linux_home"

    win_home.mkdir(parents=True)
    mac_home.mkdir(parents=True)
    linux_home.mkdir(parents=True)

    return {
        "win_home": win_home,
        "mac_home": mac_home,
        "linux_home": linux_home,
        "tmp_path": tmp_path,
    }


@when("resolve_default_playwright_profile_dir is invoked")
def when_resolve_profile_dirs(context: dict[str, Any]) -> None:
    win_home: Path = context["win_home"]
    mac_home: Path = context["mac_home"]
    linux_home: Path = context["linux_home"]

    win_env = {"LOCALAPPDATA": str(win_home / "AppData" / "Local")}
    context["win_native"] = resolve_default_playwright_profile_dir(
        platform_name="win32",
        env=win_env,
        home_dir=win_home,
    )
    context["mac_native"] = resolve_default_playwright_profile_dir(
        platform_name="darwin",
        env={},
        home_dir=mac_home,
    )
    context["linux_native"] = resolve_default_playwright_profile_dir(
        platform_name="linux",
        env={},
        home_dir=linux_home,
    )

    # Legacy directory fallback tests
    legacy_win_home: Path = context["tmp_path"] / "legacy_win_home"
    legacy_win_dir = legacy_win_home / ".config" / "notebooklm" / "playwright"
    legacy_win_dir.mkdir(parents=True)
    context["legacy_win"] = resolve_default_playwright_profile_dir(
        platform_name="win32",
        env={"LOCALAPPDATA": str(legacy_win_home / "AppData" / "Local")},
        home_dir=legacy_win_home,
    )
    context["legacy_win_expected"] = legacy_win_dir

    legacy_mac_home: Path = context["tmp_path"] / "legacy_mac_home"
    legacy_mac_dir = legacy_mac_home / ".config" / "notebooklm" / "playwright"
    legacy_mac_dir.mkdir(parents=True)
    context["legacy_mac"] = resolve_default_playwright_profile_dir(
        platform_name="darwin",
        env={},
        home_dir=legacy_mac_home,
    )
    context["legacy_mac_expected"] = legacy_mac_dir


@then(
    "each OS resolves its native app data directory "
    "while preserving existing legacy profile folders"
)
def then_verify_profile_dirs_and_wsl_validation(context: dict[str, Any]) -> None:
    win_home: Path = context["win_home"]
    mac_home: Path = context["mac_home"]
    linux_home: Path = context["linux_home"]

    expected_win = win_home / "AppData" / "Local" / "notebooklm" / "playwright"
    expected_mac = mac_home / "Library" / "Application Support" / "notebooklm" / "playwright"
    expected_linux = linux_home / ".config" / "notebooklm" / "playwright"

    assert context["win_native"] == expected_win
    assert context["mac_native"] == expected_mac
    assert context["linux_native"] == expected_linux

    # Verify legacy fallback
    assert context["legacy_win"] == context["legacy_win_expected"]
    assert context["legacy_mac"] == context["legacy_mac_expected"]

    # Verify WSL /mnt/<drive>/ rejection (Review Focus #5)
    with pytest.raises(ValidationError, match="WSL Playwright profile path"):
        validate_wsl_profile_path(
            "/mnt/c/Users/markm/.config/playwright",
            env={"WSL_DISTRO_NAME": "Ubuntu"},
        )

    with pytest.raises(ValidationError, match="WSL Playwright profile path"):
        validate_wsl_profile_path(
            "/mnt/d/profiles/playwright",
            env={"WSL_INTEROP": "/run/WSL/1_interop"},
        )

    # Clean native Linux path under WSL should not raise
    validate_wsl_profile_path(
        "/home/markm/.config/notebooklm/playwright",
        env={"WSL_DISTRO_NAME": "Ubuntu"},
    )

    # Windows mount path outside WSL should not raise
    validate_wsl_profile_path("/mnt/c/Users/markm", env={})

    # Gateway constructor rejection under WSL with /mnt path
    with (
        patch.dict(os.environ, {"WSL_DISTRO_NAME": "Ubuntu"}),
        pytest.raises(ValidationError, match="WSL Playwright profile path"),
    ):
        PlaywrightNotebookLMGateway(
            user_data_dir="/mnt/c/Users/markm/.config/playwright",
            page_factory=lambda: None,
        )

    # Outside WSL, /mnt path should not raise validation error
    non_wsl_env = {
        k: v for k, v in os.environ.items() if k not in ("WSL_DISTRO_NAME", "WSL_INTEROP")
    }
    with patch.dict(os.environ, non_wsl_env, clear=True):
        gw = PlaywrightNotebookLMGateway(
            user_data_dir="/mnt/c/Users/markm/.config/playwright",
            page_factory=lambda: None,
        )
        assert gw.user_data_dir == Path("/mnt/c/Users/markm/.config/playwright")


# ---------------------------------------------------------------------------
# Scenario 2: Falling back to web GUI mode automatically on WSL or headless displays
# ---------------------------------------------------------------------------


@scenario(
    FEATURE_FILE,
    "Falling back to web GUI mode automatically on WSL or headless displays",
)
def test_falling_back_to_web_gui_mode() -> None:
    """Scenario: Falling back to web GUI mode automatically on WSL or headless displays."""


@given(
    "a Linux or WSL environment without DISPLAY or WAYLAND_DISPLAY set",
    target_fixture="context",
)
def given_headless_or_wsl_env() -> dict[str, Any]:
    return {"headless_env": {"WSL_DISTRO_NAME": "Ubuntu"}}


@when("the Universal GUI launcher is invoked in default mode")
def when_universal_gui_invoked(context: dict[str, Any]) -> None:
    # Test should_fallback_to_web_gui resolution matrix
    wsl_fallback = should_fallback_to_web_gui(
        env={"WSL_DISTRO_NAME": "Ubuntu"},
        platform_name="linux",
    )
    linux_with_display = should_fallback_to_web_gui(
        env={"DISPLAY": ":0"},
        platform_name="linux",
    )
    linux_headless = should_fallback_to_web_gui(
        env={},
        platform_name="linux",
    )
    linux_wayland = should_fallback_to_web_gui(
        env={"WAYLAND_DISPLAY": "wayland-0"},
        platform_name="linux",
    )
    win_result = should_fallback_to_web_gui(
        env={},
        platform_name="win32",
    )
    mac_result = should_fallback_to_web_gui(
        env={},
        platform_name="darwin",
    )
    force_desktop_result = should_fallback_to_web_gui(
        env={"WSL_DISTRO_NAME": "Ubuntu"},
        platform_name="linux",
        force_desktop=True,
    )

    context["matrix"] = {
        "wsl_fallback": wsl_fallback,
        "linux_with_display": linux_with_display,
        "linux_headless": linux_headless,
        "linux_wayland": linux_wayland,
        "win_result": win_result,
        "mac_result": mac_result,
        "force_desktop_result": force_desktop_result,
    }

    # Simulate run_universal_app(desktop=True) switching to web mode when headless
    with (
        patch("notebookbridge.gui.universal_app.sys.platform", "linux"),
        patch.dict(os.environ, {"WSL_DISTRO_NAME": "Ubuntu"}, clear=True),
        patch("flet.app.run") as mock_flet_run,
    ):
        run_universal_app(desktop=True)
        context["flet_run_calls"] = mock_flet_run.call_args_list


@then("it automatically switches to web browser view instead of crashing")
def then_verify_web_fallback(context: dict[str, Any]) -> None:
    matrix = context["matrix"]
    assert matrix["wsl_fallback"] is True
    assert matrix["linux_with_display"] is False
    assert matrix["linux_headless"] is True
    assert matrix["linux_wayland"] is False
    assert matrix["win_result"] is False
    assert matrix["mac_result"] is False
    assert matrix["force_desktop_result"] is False

    # Check that run_universal_app called ft_app.run with web browser view
    calls = context["flet_run_calls"]
    assert len(calls) == 1
    _args, kwargs = calls[0]

    assert kwargs.get("view") in (ft.AppView.WEB_BROWSER, ft.AppView.FLET_APP_WEB)


# ---------------------------------------------------------------------------
# Scenario 3: Terminating child process trees on Windows subprocess timeout
# ---------------------------------------------------------------------------


@scenario(
    FEATURE_FILE,
    "Terminating child process trees on Windows subprocess timeout",
)
def test_terminating_child_process_trees_on_timeout() -> None:
    """Scenario: Terminating child process trees on Windows subprocess timeout."""


@given(
    "a guarded Windows subprocess invocation that exceeds its timeout",
    target_fixture="context",
)
def given_guarded_subprocess_timeout(tmp_path: Path) -> dict[str, Any]:
    guard = SubprocessGuard(default_timeout=0.05)
    return {"guard": guard, "tmp_path": tmp_path}


@when("SubprocessGuard handles the timeout")
def when_subprocess_guard_handles_timeout(context: dict[str, Any]) -> None:
    guard: SubprocessGuard = context["guard"]

    # 1. Windows mock: test taskkill tree kill
    mock_popen = MagicMock()
    mock_popen.pid = 9999
    mock_popen.communicate.side_effect = [
        subprocess.TimeoutExpired(cmd=["test.exe"], timeout=0.05),
        ("out", "err"),
    ]

    with (
        patch("sys.platform", "win32"),
        patch("subprocess.Popen", return_value=mock_popen) as mock_popen_ctor,
        patch("subprocess.run") as mock_run,
    ):
        with pytest.raises(SubprocessTimeoutError) as exc_info:
            guard.run(["test.exe"], timeout=0.05)

        context["win_timeout_exc"] = exc_info.value
        context["win_taskkill_calls"] = mock_run.call_args_list
        context["win_popen_kwargs"] = mock_popen_ctor.call_args[1]

    # 2. Real POSIX execution: test child process group termination via os.killpg
    if sys.platform != "win32":
        pid_file = context["tmp_path"] / "grandchild.pid"
        script = (
            "import subprocess, time, sys; "
            f"sub = subprocess.Popen(['sleep', '60']); "
            f"open({str(pid_file)!r}, 'w').write(str(sub.pid)); "
            "time.sleep(60)"
        )
        posix_guard = SubprocessGuard(default_timeout=0.3)
        with pytest.raises(SubprocessTimeoutError) as posix_exc_info:
            posix_guard.run([sys.executable, "-c", script], timeout=0.3)
        context["posix_timeout_exc"] = posix_exc_info.value
        context["grandchild_pid_file"] = pid_file

        # Test POSIX timeout with start_new_session=False (same process group)
        # to verify safe fallback to os.kill without self-terminating caller process
        with pytest.raises(SubprocessTimeoutError) as same_pgrp_exc_info:
            posix_guard.run(
                [sys.executable, "-c", "import time; time.sleep(60)"],
                timeout=0.1,
                start_new_session=False,
            )
        context["posix_same_pgrp_exc"] = same_pgrp_exc_info.value


@then("it invokes tree termination for the process PID and raises a domain timeout error")
def then_verify_process_tree_killed(context: dict[str, Any]) -> None:
    assert isinstance(context["win_timeout_exc"], SubprocessTimeoutError)
    expected_flag = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
    assert context["win_popen_kwargs"].get("creationflags") == expected_flag

    # Assert taskkill /F /T /PID 9999 was invoked
    taskkill_calls = context["win_taskkill_calls"]
    assert len(taskkill_calls) >= 1
    cmd = taskkill_calls[0][0][0]
    assert cmd == ["taskkill", "/F", "/T", "/PID", "9999"]

    if sys.platform != "win32":
        assert isinstance(context["posix_timeout_exc"], SubprocessTimeoutError)
        assert isinstance(context["posix_same_pgrp_exc"], SubprocessTimeoutError)
        pid_file: Path = context["grandchild_pid_file"]
        if pid_file.exists():
            grandchild_pid = int(pid_file.read_text().strip())
            # Verify process group kill terminated the grandchild
            terminated = False
            for _ in range(20):
                try:
                    os.kill(grandchild_pid, 0)
                    threading.Event().wait(0.05)
                except OSError:
                    terminated = True
                    break
            assert terminated, f"Grandchild process {grandchild_pid} remained alive after timeout"


# ---------------------------------------------------------------------------
# Scenario 4: Auto-discovering Windows Tesseract binaries and normalizing cross-OS source paths
# ---------------------------------------------------------------------------


@scenario(
    FEATURE_FILE,
    "Auto-discovering Windows Tesseract binaries and normalizing cross-OS source paths",
)
def test_auto_discovering_windows_tesseract_and_normalizing_paths() -> None:
    """Scenario: Auto-discovering Windows Tesseract binaries and normalizing cross-OS paths."""


@given(
    "a Windows environment with Tesseract installed in Program Files and backslash source paths",
    target_fixture="context",
)
def given_windows_env_with_tesseract(tmp_path: Path) -> dict[str, Any]:
    # Set up simulated Program Files directory with tesseract.exe
    prog_files = tmp_path / "Program Files"
    tess_dir = prog_files / "Tesseract-OCR"
    tess_dir.mkdir(parents=True)
    tess_exe = tess_dir / "tesseract.exe"
    tess_exe.write_text("binary", encoding="ascii")

    return {
        "prog_files": prog_files,
        "tess_exe": tess_exe,
        "tmp_path": tmp_path,
    }


@when("OCREngineAdapter and IngestionState initialize")
def when_ocr_and_ingestion_state_init(context: dict[str, Any]) -> None:
    prog_files: Path = context["prog_files"]

    win_env = {
        "ProgramFiles": str(prog_files),
        "ProgramFiles(x86)": str(context["tmp_path"] / "Program Files (x86)"),
        "LOCALAPPDATA": str(context["tmp_path"] / "AppData" / "Local"),
    }

    # Resolve tesseract command when shutil.which is None
    with (
        patch("shutil.which", return_value=None),
        patch("sys.platform", "win32"),
        patch.dict(os.environ, win_env),
    ):
        resolved_cmd = resolve_windows_tesseract_cmd(
            env=win_env,
            platform_name="win32",
        )
        context["resolved_cmd"] = resolved_cmd

        # Initialize OCREngineAdapter without explicit tesseract_cmd
        adapter = OCREngineAdapter()
        context["adapter_tess_cmd"] = adapter.tesseract_cmd

        # Test Program Files (x86) fallback
        p86 = context["tmp_path"] / "Program Files (x86)" / "Tesseract-OCR" / "tesseract.exe"
        p86.parent.mkdir(parents=True, exist_ok=True)
        p86.write_text("x86", encoding="ascii")
        context["resolved_x86"] = resolve_windows_tesseract_cmd(
            env={
                "ProgramFiles": str(context["tmp_path"] / "nonexistent"),
                "ProgramFiles(x86)": str(context["tmp_path"] / "Program Files (x86)"),
            },
            platform_name="win32",
        )
        context["expected_x86"] = str(p86)

        # Test LOCALAPPDATA fallback
        plocal = context["tmp_path"] / "LocalApp" / "Programs" / "Tesseract-OCR" / "tesseract.exe"
        plocal.parent.mkdir(parents=True, exist_ok=True)
        plocal.write_text("local", encoding="ascii")
        context["resolved_local"] = resolve_windows_tesseract_cmd(
            env={
                "ProgramFiles": str(context["tmp_path"] / "nonexistent1"),
                "ProgramFiles(x86)": str(context["tmp_path"] / "nonexistent2"),
                "LOCALAPPDATA": str(context["tmp_path"] / "LocalApp"),
            },
            platform_name="win32",
        )
        context["expected_local"] = str(plocal)

        # Test non-windows returns None
        context["resolved_linux"] = resolve_windows_tesseract_cmd(
            platform_name="linux",
        )

    # IngestionState initialization and cross-OS normalization
    state = IngestionState()
    state.register_source(
        source_id=r"C:\Users\markm\docs\report.md",
        content_hash="hash123",
        notebooklm_id="nb-123",
    )
    context["state"] = state


@then("Tesseract is discovered automatically and source_id paths normalize consistently")
def then_verify_tesseract_and_path_normalization(context: dict[str, Any]) -> None:
    tess_exe: Path = context["tess_exe"]
    assert context["resolved_cmd"] == str(tess_exe)
    assert context["adapter_tess_cmd"] == str(tess_exe)
    assert context["resolved_x86"] == context["expected_x86"]
    assert context["resolved_local"] == context["expected_local"]
    assert context["resolved_linux"] is None

    # IngestionState cross-OS path normalization verification
    state: IngestionState = context["state"]
    # Check forward-slash access for backslash-inserted entry
    assert "C:/Users/markm/docs/report.md" in state
    assert state.has_source("C:/Users/markm/docs/report.md")
    retrieved = state.get_entry("C:/Users/markm/docs/report.md")
    assert retrieved is not None
    assert str(retrieved.content_hash) == str(retrieved.logical_hash)
    assert retrieved.notebooklm_id == "nb-123"

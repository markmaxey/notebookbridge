"""BDD step definitions for Feature 31.4: Cross-Platform OS Background Scheduling."""

from __future__ import annotations

import plistlib
import shlex
import subprocess
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

if TYPE_CHECKING:
    from pathlib import Path

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.os_scheduler import (
    CRON_BEGIN_MARKER,
    CRON_END_MARKER,
    OSSchedulerAdapter,
    ScheduleFrequency,
    ScheduleStatus,
)
from notebookbridge.cli import main
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.workspaces.monitor_extract import MonitorExtractWorkspace
from notebookbridge.services.subprocess_guard import SubprocessExecutionError, SubprocessGuard

scenarios("../../features/monitoring_diagnostics/os_scheduled_background_sync.feature")


@pytest.fixture
def bdd_context() -> dict[str, Any]:
    return {}


# ---------------------------------------------------------------------------
# Scenario 1: Linux crontab schedule via CLI
# ---------------------------------------------------------------------------


@dataclass
class FakeCompletedProcess:
    args: list[str]
    returncode: int
    stdout: str
    stderr: str = ""


class CrontabMockGuard:
    def __init__(self, initial_crontab: str) -> None:
        self.crontab_content = initial_crontab
        self.calls: list[dict[str, Any]] = []

    def run(
        self,
        cmd: list[str] | str,
        input: str | bytes | None = None,  # noqa: A002
        check: bool = True,  # noqa: FBT001, FBT002, ARG002
        text: bool = False,  # noqa: FBT001, FBT002, ARG002
        capture_output: bool = True,  # noqa: FBT001, FBT002, ARG002
        **kwargs: Any,
    ) -> FakeCompletedProcess:
        cmd_list = cmd if isinstance(cmd, list) else [cmd]
        self.calls.append({"cmd": cmd_list, "input": input, "kwargs": kwargs})

        if cmd_list == ["crontab", "-l"]:
            if not self.crontab_content:
                return FakeCompletedProcess(
                    args=cmd_list,
                    returncode=1,
                    stdout="",
                    stderr="no crontab for user",
                )
            return FakeCompletedProcess(args=cmd_list, returncode=0, stdout=self.crontab_content)

        if cmd_list == ["crontab", "-"]:
            self.crontab_content = str(input or "")
            return FakeCompletedProcess(args=cmd_list, returncode=0, stdout="")

        if cmd_list == ["crontab", "-r"]:
            self.crontab_content = ""
            return FakeCompletedProcess(args=cmd_list, returncode=0, stdout="")

        return FakeCompletedProcess(args=cmd_list, returncode=0, stdout="")


@given("a user with existing unrelated crontab entries on Linux", target_fixture="bdd_context")
def given_existing_crontab_on_linux(bdd_context: dict[str, Any]) -> dict[str, Any]:
    existing_entry = "0 2 * * * /usr/local/bin/backup.sh\n"
    mock_guard = CrontabMockGuard(initial_crontab=existing_entry)
    bdd_context["initial_entry"] = existing_entry
    bdd_context["mock_guard"] = mock_guard
    return bdd_context


@when("the user runs notebookbridge watch --install-schedule --schedule-frequency daily")
def when_run_watch_install_schedule(bdd_context: dict[str, Any]) -> None:
    mock_guard: CrontabMockGuard = bdd_context["mock_guard"]
    with (
        patch("sys.platform", "linux"),
        patch("notebookbridge.adapters.os_scheduler.SubprocessGuard", return_value=mock_guard),
        patch(
            "notebookbridge.adapters.os_scheduler.OSSchedulerAdapter",
            lambda *_args, **_kwargs: OSSchedulerAdapter(
                subprocess_guard=mock_guard, platform_name="linux"
            ),
        ),
    ):
        exit_code = main(["watch", "--install-schedule", "--schedule-frequency", "daily"])
        assert exit_code == 0
    bdd_context["installed_crontab"] = mock_guard.crontab_content


@then(
    "a marker-scoped NotebookBridge cron job is installed without altering "
    "existing entries and can be removed via --uninstall-schedule"
)
def then_marker_scoped_cron_job(
    bdd_context: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    mock_guard: CrontabMockGuard = bdd_context["mock_guard"]
    installed = bdd_context["installed_crontab"]

    # 1. Verify existing unrelated entries were preserved untouched
    assert "0 2 * * * /usr/local/bin/backup.sh" in installed

    # 2. Verify marker-scoped block is present
    assert CRON_BEGIN_MARKER in installed
    assert CRON_END_MARKER in installed
    assert "0 9 * * *" in installed
    assert "notebookbridge watch --run-once" in installed

    # 3. Test CLI --schedule-status when installed
    with (
        patch("sys.platform", "linux"),
        patch(
            "notebookbridge.adapters.os_scheduler.OSSchedulerAdapter",
            lambda *_args, **_kwargs: OSSchedulerAdapter(
                subprocess_guard=mock_guard, platform_name="linux"
            ),
        ),
    ):
        exit_code = main(["watch", "--schedule-status"])
        assert exit_code == 0
        captured = capsys.readouterr()
        assert "OS schedule is active" in captured.out
        assert "daily" in captured.out

    # 4. Test re-install idempotency with hourly frequency (no duplicate marker blocks)
    with (
        patch("sys.platform", "linux"),
        patch(
            "notebookbridge.adapters.os_scheduler.OSSchedulerAdapter",
            lambda *_args, **_kwargs: OSSchedulerAdapter(
                subprocess_guard=mock_guard, platform_name="linux"
            ),
        ),
    ):
        exit_code = main(["watch", "--install-schedule", "--schedule-frequency", "hourly"])
        assert exit_code == 0
        updated = mock_guard.crontab_content
        assert updated.count(CRON_BEGIN_MARKER) == 1
        assert updated.count(CRON_END_MARKER) == 1
        assert "0 * * * *" in updated
        assert "0 2 * * * /usr/local/bin/backup.sh" in updated

    # 5. Test weekly frequency mapping
    adapter = OSSchedulerAdapter(subprocess_guard=mock_guard, platform_name="linux")
    weekly_status = adapter.install_schedule(ScheduleFrequency.WEEKLY)
    assert weekly_status.frequency == "weekly"
    assert "0 9 * * 1" in mock_guard.crontab_content

    # 6. Test uninstalling schedule
    with (
        patch("sys.platform", "linux"),
        patch(
            "notebookbridge.adapters.os_scheduler.OSSchedulerAdapter",
            lambda *_args, **_kwargs: OSSchedulerAdapter(
                subprocess_guard=mock_guard, platform_name="linux"
            ),
        ),
    ):
        exit_code = main(["watch", "--uninstall-schedule"])
        assert exit_code == 0

    uninstalled = mock_guard.crontab_content
    # The markers and notebookbridge command should be completely gone
    assert CRON_BEGIN_MARKER not in uninstalled
    assert CRON_END_MARKER not in uninstalled
    assert "notebookbridge watch" not in uninstalled
    # The unrelated backup job MUST still remain untouched
    assert "0 2 * * * /usr/local/bin/backup.sh" in uninstalled

    # 7. Test uninstall when no marker exists (no-op, never runs crontab -r)
    mock_guard.calls.clear()
    uninstall_res = adapter.uninstall_schedule()
    assert uninstall_res.installed is False
    assert not any(c["cmd"] == ["crontab", "-r"] for c in mock_guard.calls)

    # 8. Test crontab -l error preservation (non-"no crontab" error raises SubprocessExecutionError)
    err_guard = MagicMock(spec=SubprocessGuard)
    err_guard.run.return_value = FakeCompletedProcess(
        args=["crontab", "-l"],
        returncode=1,
        stdout="",
        stderr="crontab: permission denied",
    )
    failing_adapter = OSSchedulerAdapter(subprocess_guard=err_guard, platform_name="linux")
    with pytest.raises(SubprocessExecutionError, match="Failed to read user crontab"):
        failing_adapter.install_schedule("daily")

    # 9. Test CLI handles SubprocessExecutionError cleanly (exit 1 with ASCII stderr)
    with (
        patch("sys.platform", "linux"),
        patch(
            "notebookbridge.adapters.os_scheduler.OSSchedulerAdapter",
            lambda *_args, **_kwargs: failing_adapter,
        ),
    ):
        exit_code = main(["watch", "--install-schedule"])
        assert exit_code == 1
        err_out = capsys.readouterr()
        assert "Schedule operation failed:" in err_out.err

    # 10. Test notebook and command injection validation
    with pytest.raises(ValueError, match="newlines or null bytes"):
        adapter.install_schedule("daily", notebook="bad\nnotebook")
    with pytest.raises(ValueError, match="newlines or null bytes"):
        adapter.install_schedule("daily", command="bad\rcommand")

    # 11. Test notebook quoting with spaces
    quoted_adapter = OSSchedulerAdapter(subprocess_guard=mock_guard, platform_name="linux")
    q_status = quoted_adapter.install_schedule("daily", notebook="Research Notes")
    assert shlex.quote("Research Notes") in q_status.command


# ---------------------------------------------------------------------------
# Scenario 2: GUI background schedule controls
# ---------------------------------------------------------------------------


class DummyGuiApp:
    def __init__(self, tmp_path: Path) -> None:
        self.workspace_state = GuiWorkspaceState(state_dir=tmp_path / "gui_state")
        self.workspace_state.state_dir.mkdir(parents=True, exist_ok=True)
        self.coordinator: PipelineCoordinator = PipelineCoordinator()
        self._target_gateway = None
        self._page = None

    def get_runtime_mode(self) -> str:
        return "LOCAL_ENGINE"

    def get_server_endpoint(self) -> str:
        return "http://localhost:8000"

    def get_job_progress(self) -> int:
        return 0

    def get_stage_status_label(self) -> str:
        return "Idle"


@given(
    "a user in the Monitor & Extract workspace selecting a target notebook and Daily frequency",
    target_fixture="bdd_context",
)
def given_user_in_monitor_extract_workspace(
    bdd_context: dict[str, Any], tmp_path: Path
) -> dict[str, Any]:
    app = DummyGuiApp(tmp_path)
    workspace = MonitorExtractWorkspace(app)
    _control_tree = workspace.build()

    # Pre-select target notebook and Daily frequency
    workspace._os_schedule_freq_dropdown.value = "Daily"  # noqa: SLF001
    workspace._os_schedule_notebook_field.value = "research-notes"  # noqa: SLF001

    mock_scheduler = MagicMock(spec=OSSchedulerAdapter)
    mock_scheduler.get_status.return_value = ScheduleStatus(
        installed=False,
        backend="crontab",
        frequency="",
        command="",
    )
    mock_scheduler.install_schedule.return_value = ScheduleStatus(
        installed=True,
        backend="crontab",
        frequency="daily",
        command="notebookbridge watch --run-once --notebook research-notes",
    )
    mock_scheduler.uninstall_schedule.return_value = ScheduleStatus(
        installed=False,
        backend="crontab",
        frequency="",
        command="",
    )
    workspace._os_scheduler = mock_scheduler  # noqa: SLF001

    bdd_context["workspace"] = workspace
    bdd_context["mock_scheduler"] = mock_scheduler
    bdd_context["app"] = app
    return bdd_context


@when("the user enables Background OS Schedule in the GUI")
def when_user_enables_schedule_gui(bdd_context: dict[str, Any]) -> None:
    workspace: MonitorExtractWorkspace = bdd_context["workspace"]
    workspace._on_toggle_os_schedule(None)  # noqa: SLF001


@then(
    "OSSchedulerAdapter installs the scheduled sync job and displays a "
    "human-readable schedule status"
)
def then_adapter_installs_and_displays_status(bdd_context: dict[str, Any]) -> None:
    workspace: MonitorExtractWorkspace = bdd_context["workspace"]
    mock_scheduler: MagicMock = bdd_context["mock_scheduler"]

    # 1. Verify install schedule call
    mock_scheduler.install_schedule.assert_called_once_with(
        frequency=ScheduleFrequency.DAILY,
        notebook="research-notes",
    )
    status_text = str(workspace._os_schedule_status_text.value)  # noqa: SLF001
    assert "Active" in status_text or "daily" in status_text
    assert "crontab" in status_text.lower() or "active" in status_text.lower()
    # Ensure raw cron expressions are NEVER exposed in GUI status text
    assert "0 9 * * *" not in status_text
    assert "* * * * *" not in status_text
    assert workspace._os_schedule_toggle_btn.content == "Disable OS Schedule"  # noqa: SLF001

    # 2. Test toggle off (disabling schedule)
    mock_scheduler.get_status.return_value = ScheduleStatus(
        installed=True,
        backend="crontab",
        frequency="daily",
        command="notebookbridge watch --run-once",
    )
    workspace._on_toggle_os_schedule(None)  # noqa: SLF001
    mock_scheduler.uninstall_schedule.assert_called_once()
    assert workspace._os_schedule_toggle_btn.content == "Enable OS Schedule"  # noqa: SLF001
    assert "Disabled" in str(workspace._os_schedule_status_text.value)  # noqa: SLF001

    # 3. Test whitespace notebook field falls back to 'default'
    mock_scheduler.get_status.return_value = ScheduleStatus(
        installed=False, backend="crontab", frequency="", command=""
    )
    mock_scheduler.install_schedule.reset_mock()
    workspace._os_schedule_notebook_field.value = "   "  # noqa: SLF001
    workspace._on_toggle_os_schedule(None)  # noqa: SLF001
    mock_scheduler.install_schedule.assert_called_once_with(
        frequency=ScheduleFrequency.DAILY,
        notebook="default",
    )

    # 4. Test GUI error handling in _on_toggle_os_schedule
    mock_scheduler.get_status.return_value = ScheduleStatus(
        installed=False, backend="crontab", frequency="", command=""
    )
    mock_scheduler.install_schedule.side_effect = RuntimeError("Storage write failed")
    workspace._on_toggle_os_schedule(None)  # noqa: SLF001
    warning_val = str(workspace._os_schedule_warning_text.value)  # noqa: SLF001
    assert "Schedule error:" in warning_val

    # 5. Test initial GUI state synchronization with existing active schedule
    app: DummyGuiApp = bdd_context["app"]
    with patch(
        "notebookbridge.gui.workspaces.monitor_extract.OSSchedulerAdapter.get_status",
        return_value=ScheduleStatus(
            installed=True,
            backend="crontab",
            frequency="hourly",
            command="notebookbridge watch",
            warning="WSL warning",
        ),
    ):
        active_ws = MonitorExtractWorkspace(app)
        assert active_ws._os_schedule_toggle_btn.content == "Disable OS Schedule"  # noqa: SLF001
        assert "Active (hourly)" in str(active_ws._os_schedule_status_text.value)  # noqa: SLF001
        assert "WSL warning" in str(active_ws._os_schedule_warning_text.value)  # noqa: SLF001


# ---------------------------------------------------------------------------
# Scenario 3: Windows schtasks, macOS launchd, and WSL daemon guidance
# ---------------------------------------------------------------------------


@given("Windows, macOS, and WSL platform environments", target_fixture="bdd_context")
def given_multi_os_environments(bdd_context: dict[str, Any], tmp_path: Path) -> dict[str, Any]:
    bdd_context["tmp_path"] = tmp_path
    return bdd_context


@when("OSSchedulerAdapter builds or installs a scheduled background sync job")
def when_adapter_builds_schedules(bdd_context: dict[str, Any]) -> None:
    tmp_path: Path = bdd_context["tmp_path"]

    # 1. Windows test (including hourly, weekly, and quoting with spaces)
    win_guard = MagicMock(spec=SubprocessGuard)
    win_guard.run.return_value = FakeCompletedProcess(args=[], returncode=0, stdout="SUCCESS")
    win_adapter = OSSchedulerAdapter(
        subprocess_guard=win_guard,
        platform_name="win32",
        env={},
    )
    win_status = win_adapter.install_schedule(ScheduleFrequency.DAILY, notebook="finance")
    win_adapter.install_schedule(ScheduleFrequency.HOURLY, notebook="hourly notebook")
    win_adapter.install_schedule(ScheduleFrequency.WEEKLY, notebook="weekly notebook")
    win_adapter.uninstall_schedule()

    # 2. macOS test (including plistlib serialization and intervals)
    mac_guard = MagicMock(spec=SubprocessGuard)
    mac_guard.run.return_value = FakeCompletedProcess(args=[], returncode=0, stdout="")
    mac_home = tmp_path / "mac_home"
    mac_adapter = OSSchedulerAdapter(
        subprocess_guard=mac_guard,
        platform_name="darwin",
        home_dir=mac_home,
        env={},
    )
    # Special characters to verify XML injection safety via plistlib
    mac_status = mac_adapter.install_schedule(
        ScheduleFrequency.DAILY, command="echo 'foo & <bar> > /dev/null'"
    )

    # 3. WSL test with inactive cron daemon and active cron daemon
    wsl_guard = MagicMock(spec=SubprocessGuard)

    def wsl_run(cmd: list[str] | str, **_kwargs: Any) -> FakeCompletedProcess:
        cmd_list = cmd if isinstance(cmd, list) else [cmd]
        if "service" in cmd_list and "cron" in cmd_list:
            return FakeCompletedProcess(
                args=cmd_list,
                returncode=1,
                stdout="cron is not running",
                stderr="",
            )
        if "crontab" in cmd_list:
            return FakeCompletedProcess(args=cmd_list, returncode=0, stdout="")
        return FakeCompletedProcess(args=cmd_list, returncode=0, stdout="")

    wsl_guard.run.side_effect = wsl_run
    wsl_adapter = OSSchedulerAdapter(
        subprocess_guard=wsl_guard,
        platform_name="linux",
        env={"WSL_DISTRO_NAME": "Ubuntu"},
    )
    wsl_status = wsl_adapter.install_schedule(ScheduleFrequency.DAILY, notebook="default")

    bdd_context["win_guard"] = win_guard
    bdd_context["win_status"] = win_status
    bdd_context["win_adapter"] = win_adapter
    bdd_context["mac_guard"] = mac_guard
    bdd_context["mac_status"] = mac_status
    bdd_context["mac_home"] = mac_home
    bdd_context["mac_adapter"] = mac_adapter
    bdd_context["wsl_status"] = wsl_status
    bdd_context["wsl_adapter"] = wsl_adapter


@then(
    "it selects schtasks on Windows, a LaunchAgents plist on macOS, and crontab "
    "with daemon-status guidance on WSL"
)
def then_verifies_os_specific_scheduling(bdd_context: dict[str, Any]) -> None:
    # 1. Windows verification
    win_guard: MagicMock = bdd_context["win_guard"]
    win_status: ScheduleStatus = bdd_context["win_status"]
    win_adapter: OSSchedulerAdapter = bdd_context["win_adapter"]
    assert win_status.backend == "schtasks"
    assert win_status.installed is True

    # Verify schtasks /Create daily
    create_call = win_guard.run.call_args_list[0]
    create_cmd = create_call[0][0]
    assert create_cmd[0] == "schtasks"
    assert "/Create" in create_cmd
    assert "/SC" in create_cmd
    assert "DAILY" in create_cmd
    assert "/TN" in create_cmd
    assert "NotebookBridgeWatch" in create_cmd
    assert "/TR" in create_cmd

    # Verify hourly and weekly schtasks calls
    hourly_cmd = win_guard.run.call_args_list[1][0][0]
    assert "HOURLY" in hourly_cmd
    assert subprocess.list2cmdline(["hourly notebook"]) in hourly_cmd[hourly_cmd.index("/TR") + 1]

    weekly_cmd = win_guard.run.call_args_list[2][0][0]
    assert "WEEKLY" in weekly_cmd

    # Verify schtasks /Delete call
    delete_call = win_guard.run.call_args_list[3]
    delete_cmd = delete_call[0][0]
    assert delete_cmd[0] == "schtasks"
    assert "/Delete" in delete_cmd
    assert "NotebookBridgeWatch" in delete_cmd

    # Verify _status_windows parsing with /FO LIST /V
    win_guard.run.return_value = FakeCompletedProcess(
        args=[],
        returncode=0,
        stdout=(
            "Folder: \\\n"
            "HostName: WIN-HOST\n"
            "TaskName: \\NotebookBridgeWatch\n"
            "Task To Run: C:\\bin\\notebookbridge.exe watch\n"
            "Schedule Type: Weekly\n"
        ),
    )
    q_status = win_adapter.get_status()
    assert q_status.installed is True
    assert q_status.frequency == "weekly"
    assert q_status.command == "C:\\bin\\notebookbridge.exe watch"

    # 2. macOS verification
    mac_guard: MagicMock = bdd_context["mac_guard"]
    mac_status: ScheduleStatus = bdd_context["mac_status"]
    mac_home: Path = bdd_context["mac_home"]
    mac_adapter: OSSchedulerAdapter = bdd_context["mac_adapter"]
    assert mac_status.backend == "launchd"
    assert mac_status.installed is True

    plist_path = mac_home / "Library" / "LaunchAgents" / "com.notebookbridge.watch.plist"
    assert plist_path.exists()

    # Parse with plistlib to verify valid XML and content integrity
    plist_dict = plistlib.loads(plist_path.read_bytes())
    assert plist_dict["Label"] == "com.notebookbridge.watch"
    assert plist_dict["ProgramArguments"] == ["/bin/sh", "-c", "echo 'foo & <bar> > /dev/null'"]
    assert plist_dict["StartInterval"] == 86400
    assert plist_dict["RunAtLoad"] is True

    # Test hourly (3600) and weekly (604800) intervals
    h_status = mac_adapter.install_schedule(ScheduleFrequency.HOURLY)
    assert plistlib.loads(plist_path.read_bytes())["StartInterval"] == 3600
    assert h_status.frequency == "hourly"

    w_status = mac_adapter.install_schedule(ScheduleFrequency.WEEKLY)
    assert plistlib.loads(plist_path.read_bytes())["StartInterval"] == 604800
    assert w_status.frequency == "weekly"

    # Verify reload conflict handling: launchctl unload was called prior to re-writing
    calls = [c[0][0] for c in mac_guard.run.call_args_list]
    assert any(c[:2] == ["launchctl", "unload"] for c in calls)

    # Test status macOS parsing
    status_mac = mac_adapter.get_status()
    assert status_mac.installed is True
    assert status_mac.frequency == "weekly"

    # Test launchctl load failure populates warning
    mac_guard.run.return_value = FakeCompletedProcess(
        args=["launchctl", "load"], returncode=1, stdout="", stderr="service already loaded"
    )
    warn_status = mac_adapter.install_schedule(ScheduleFrequency.DAILY)
    assert "launchctl load failed" in warn_status.warning

    # Uninstall removes plist and unloads
    mac_adapter.uninstall_schedule()
    assert not plist_path.exists()

    # 3. WSL verification
    wsl_status: ScheduleStatus = bdd_context["wsl_status"]
    assert wsl_status.backend == "crontab"
    assert wsl_status.installed is True
    assert "cron" in wsl_status.warning.lower()
    assert "sudo service cron start" in wsl_status.warning

    # Test WSL when cron daemon is active (no false warning)
    active_guard = MagicMock(spec=SubprocessGuard)
    active_guard.run.return_value = FakeCompletedProcess(
        args=["service", "cron", "status"], returncode=0, stdout="cron is running"
    )
    active_wsl = OSSchedulerAdapter(
        subprocess_guard=active_guard,
        platform_name="linux",
        env={"WSL_DISTRO_NAME": "Ubuntu"},
    )
    active_status = active_wsl.install_schedule(ScheduleFrequency.DAILY)
    assert active_status.warning == ""

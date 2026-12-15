"""Cross-platform OS background scheduling adapter (crontab, launchd, schtasks)."""

from __future__ import annotations

import os
import re
import sys
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from notebookbridge.services.subprocess_guard import SubprocessGuard

CRON_BEGIN_MARKER = "# BEGIN NOTEBOOKBRIDGE SCHEDULE"
CRON_END_MARKER = "# END NOTEBOOKBRIDGE SCHEDULE"
_MIN_CRON_FIELDS = 6


class ScheduleFrequency(StrEnum):
    """Supported frequency intervals for OS-level background sync."""

    HOURLY = "hourly"
    DAILY = "daily"
    WEEKLY = "weekly"


@dataclass
class ScheduleStatus:
    """Status of an OS-level background sync job."""

    installed: bool
    backend: str
    frequency: str
    command: str
    warning: str = ""


class OSSchedulerAdapter:
    """Adapter for scheduling background sync via native OS facilities."""

    def __init__(
        self,
        subprocess_guard: SubprocessGuard | None = None,
        platform_name: str | None = None,
        env: dict[str, str] | None = None,
        home_dir: Path | str | None = None,
    ) -> None:
        self.guard = (
            subprocess_guard
            if subprocess_guard is not None
            else SubprocessGuard(default_timeout=15.0)
        )
        self.platform = platform_name if platform_name is not None else sys.platform
        self.env = env if env is not None else dict(os.environ)
        self.home_dir = Path(home_dir) if home_dir is not None else Path.home()

    @property
    def is_wsl(self) -> bool:
        """Return True if running in Windows Subsystem for Linux (WSL)."""
        return bool(self.env.get("WSL_DISTRO_NAME") or self.env.get("WSL_INTEROP"))

    @property
    def backend_name(self) -> str:
        """Return canonical backend name for current OS platform."""
        if self.platform == "win32":
            return "schtasks"
        if self.platform == "darwin":
            return "launchd"
        return "crontab"

    def install_schedule(
        self,
        frequency: ScheduleFrequency | str,
        command: str | None = None,
        *,
        notebook: str = "default",
    ) -> ScheduleStatus:
        """Install or update an OS background sync job."""
        freq_str = (
            frequency.value if isinstance(frequency, ScheduleFrequency) else str(frequency).lower()
        )
        if freq_str not in {f.value for f in ScheduleFrequency}:
            msg = f"Unsupported frequency '{frequency}'. Must be one of: hourly, daily, weekly"
            raise ValueError(msg)

        cmd = (
            command
            if command is not None
            else f"notebookbridge watch --run-once --notebook {notebook}"
        )

        if self.platform == "win32":
            return self._install_windows(freq_str, cmd)
        if self.platform == "darwin":
            return self._install_macos(freq_str, cmd)
        return self._install_linux_crontab(freq_str, cmd)

    def uninstall_schedule(self) -> ScheduleStatus:
        """Remove an existing OS background sync job."""
        if self.platform == "win32":
            return self._uninstall_windows()
        if self.platform == "darwin":
            return self._uninstall_macos()
        return self._uninstall_linux_crontab()

    def get_status(self) -> ScheduleStatus:
        """Query the status of the OS background sync job."""
        if self.platform == "win32":
            return self._status_windows()
        if self.platform == "darwin":
            return self._status_macos()
        return self._status_linux_crontab()

    # -----------------------------------------------------------------------
    # Linux / WSL crontab implementation
    # -----------------------------------------------------------------------

    def _check_wsl_cron_status(self) -> str:
        """Probe cron daemon status on WSL and return warning if inactive."""
        if not self.is_wsl:
            return ""
        warning_msg = (
            "WSL detected: cron daemon is inactive. "
            "Run 'sudo service cron start' to enable background sync."
        )
        try:
            res = self.guard.run(
                ["service", "cron", "status"],
                check=False,
                text=True,
                capture_output=True,
            )
            output = f"{res.stdout} {res.stderr}".lower()
            if (
                res.returncode != 0
                or "not running" in output
                or "stopped" in output
                or "inactive" in output
            ):
                return warning_msg
        except Exception:  # noqa: BLE001
            return warning_msg
        return ""

    def _get_crontab_content(self) -> str:
        try:
            res = self.guard.run(["crontab", "-l"], check=False, text=True, capture_output=True)
            if res.returncode == 0:
                return res.stdout or ""
        except Exception:  # noqa: BLE001
            return ""
        return ""

    def _install_linux_crontab(self, frequency: str, cmd: str) -> ScheduleStatus:
        cron_expr_map = {
            "hourly": "0 * * * *",
            "daily": "0 9 * * *",
            "weekly": "0 9 * * 1",
        }
        cron_expr = cron_expr_map.get(frequency, "0 9 * * *")
        block = f"{CRON_BEGIN_MARKER}\n{cron_expr} {cmd}\n{CRON_END_MARKER}\n"

        existing = self._get_crontab_content()
        cleaned = self._strip_crontab_block(existing).strip("\n")
        new_crontab = f"{cleaned}\n{block}" if cleaned else block

        self.guard.run(["crontab", "-"], input=new_crontab, text=True, check=True)
        warning = self._check_wsl_cron_status()
        return ScheduleStatus(
            installed=True,
            backend="crontab",
            frequency=frequency,
            command=cmd,
            warning=warning,
        )

    def _uninstall_linux_crontab(self) -> ScheduleStatus:
        existing = self._get_crontab_content()
        cleaned = self._strip_crontab_block(existing).strip("\n")
        if cleaned:
            self.guard.run(["crontab", "-"], input=f"{cleaned}\n", text=True, check=True)
        else:
            self.guard.run(["crontab", "-r"], check=False, text=True, capture_output=True)
        return ScheduleStatus(
            installed=False,
            backend="crontab",
            frequency="",
            command="",
        )

    def _status_linux_crontab(self) -> ScheduleStatus:
        content = self._get_crontab_content()
        warning = self._check_wsl_cron_status()
        if CRON_BEGIN_MARKER not in content or CRON_END_MARKER not in content:
            return ScheduleStatus(
                installed=False,
                backend="crontab",
                frequency="",
                command="",
                warning=warning,
            )

        match = re.search(
            rf"{re.escape(CRON_BEGIN_MARKER)}\s*\n([^\n]+)\s*\n{re.escape(CRON_END_MARKER)}",
            content,
            re.DOTALL,
        )
        if not match:
            return ScheduleStatus(
                installed=True,
                backend="crontab",
                frequency="daily",
                command="",
                warning=warning,
            )

        line = match.group(1).strip()
        parts = line.split(maxsplit=5)
        if len(parts) >= _MIN_CRON_FIELDS:
            cron_expr = " ".join(parts[:5])
            command = parts[5]
            freq_reverse = {
                "0 * * * *": "hourly",
                "0 9 * * *": "daily",
                "0 9 * * 1": "weekly",
            }
            freq = freq_reverse.get(cron_expr, "custom")
            return ScheduleStatus(
                installed=True,
                backend="crontab",
                frequency=freq,
                command=command,
                warning=warning,
            )

        return ScheduleStatus(
            installed=True,
            backend="crontab",
            frequency="daily",
            command=line,
            warning=warning,
        )

    @staticmethod
    def _strip_crontab_block(content: str) -> str:
        pattern = rf"\n?{re.escape(CRON_BEGIN_MARKER)}.*?{re.escape(CRON_END_MARKER)}\n?"
        return re.sub(pattern, "\n", content, flags=re.DOTALL)

    # -----------------------------------------------------------------------
    # macOS launchd implementation
    # -----------------------------------------------------------------------

    def _get_plist_path(self) -> Path:
        return self.home_dir / "Library" / "LaunchAgents" / "com.notebookbridge.watch.plist"

    def _install_macos(self, frequency: str, cmd: str) -> ScheduleStatus:
        interval_map = {
            "hourly": 3600,
            "daily": 86400,
            "weekly": 604800,
        }
        interval_seconds = interval_map.get(frequency, 86400)
        plist_path = self._get_plist_path()
        plist_path.parent.mkdir(parents=True, exist_ok=True)

        plist_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>com.notebookbridge.watch</string>
    <key>ProgramArguments</key>
    <array>
        <string>/bin/sh</string>
        <string>-c</string>
        <string>{cmd}</string>
    </array>
    <key>StartInterval</key>
    <integer>{interval_seconds}</integer>
    <key>RunAtLoad</key>
    <true/>
</dict>
</plist>
"""
        plist_path.write_text(plist_content, encoding="utf-8")
        self.guard.run(
            ["launchctl", "load", str(plist_path)],
            check=False,
            text=True,
            capture_output=True,
        )
        return ScheduleStatus(
            installed=True,
            backend="launchd",
            frequency=frequency,
            command=cmd,
        )

    def _uninstall_macos(self) -> ScheduleStatus:
        plist_path = self._get_plist_path()
        self.guard.run(
            ["launchctl", "unload", str(plist_path)],
            check=False,
            text=True,
            capture_output=True,
        )
        if plist_path.exists():
            plist_path.unlink(missing_ok=True)
        return ScheduleStatus(
            installed=False,
            backend="launchd",
            frequency="",
            command="",
        )

    def _status_macos(self) -> ScheduleStatus:
        plist_path = self._get_plist_path()
        if not plist_path.exists():
            return ScheduleStatus(
                installed=False,
                backend="launchd",
                frequency="",
                command="",
            )
        try:
            content = plist_path.read_text(encoding="utf-8")
            interval_match = re.search(
                r"<key>StartInterval</key>\s*<integer>(\d+)</integer>", content
            )
            seconds = int(interval_match.group(1)) if interval_match else 86400
            reverse_map = {3600: "hourly", 86400: "daily", 604800: "weekly"}
            freq = reverse_map.get(seconds, "custom")
            cmd_match = re.search(r"<string>-c</string>\s*<string>(.*?)</string>", content)
            cmd = cmd_match.group(1) if cmd_match else ""
            return ScheduleStatus(
                installed=True,
                backend="launchd",
                frequency=freq,
                command=cmd,
            )
        except Exception:  # noqa: BLE001
            return ScheduleStatus(
                installed=True,
                backend="launchd",
                frequency="daily",
                command="",
            )

    # -----------------------------------------------------------------------
    # Windows schtasks implementation
    # -----------------------------------------------------------------------

    def _install_windows(self, frequency: str, cmd: str) -> ScheduleStatus:
        sc_map = {
            "hourly": "HOURLY",
            "daily": "DAILY",
            "weekly": "WEEKLY",
        }
        sc = sc_map.get(frequency, "DAILY")
        self.guard.run(
            ["schtasks", "/Create", "/F", "/SC", sc, "/TN", "NotebookBridgeWatch", "/TR", cmd],
            check=True,
            text=True,
            capture_output=True,
        )
        return ScheduleStatus(
            installed=True,
            backend="schtasks",
            frequency=frequency,
            command=cmd,
        )

    def _uninstall_windows(self) -> ScheduleStatus:
        self.guard.run(
            ["schtasks", "/Delete", "/F", "/TN", "NotebookBridgeWatch"],
            check=False,
            text=True,
            capture_output=True,
        )
        return ScheduleStatus(
            installed=False,
            backend="schtasks",
            frequency="",
            command="",
        )

    def _status_windows(self) -> ScheduleStatus:
        try:
            res = self.guard.run(
                ["schtasks", "/Query", "/TN", "NotebookBridgeWatch"],
                check=False,
                text=True,
                capture_output=True,
            )
            installed = res.returncode == 0
            return ScheduleStatus(
                installed=installed,
                backend="schtasks",
                frequency="daily" if installed else "",
                command="NotebookBridgeWatch" if installed else "",
            )
        except Exception:  # noqa: BLE001
            return ScheduleStatus(
                installed=False,
                backend="schtasks",
                frequency="",
                command="",
            )

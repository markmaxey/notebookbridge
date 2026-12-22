"""Cross-platform OS background scheduling adapter (crontab, launchd, schtasks)."""

from __future__ import annotations

import os
import plistlib
import re
import shlex
import subprocess
import sys
import tempfile
from contextlib import suppress
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from notebookbridge.adapters.atomic_json_state import atomic_replace_with_retry
from notebookbridge.services.subprocess_guard import SubprocessExecutionError, SubprocessGuard

CRON_BEGIN_MARKER = "# BEGIN NOTEBOOKBRIDGE SCHEDULE"
CRON_END_MARKER = "# END NOTEBOOKBRIDGE SCHEDULE"
_MIN_CRON_FIELDS = 6
_MIN_PROG_ARGS = 3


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
        if any(c in notebook for c in ("\r", "\n", "\x00")):
            msg = "Notebook name cannot contain newlines or null bytes"
            raise ValueError(msg)

        if command is not None and (
            any(c in command for c in ("\r", "\n", "\x00")) or not command.strip()
        ):
            msg = "Command cannot be empty or contain newlines or null bytes"
            raise ValueError(msg)

        freq_str = (
            frequency.value if isinstance(frequency, ScheduleFrequency) else str(frequency).lower()
        )
        if freq_str not in {f.value for f in ScheduleFrequency}:
            msg = f"Unsupported frequency '{frequency}'. Must be one of: hourly, daily, weekly"
            raise ValueError(msg)

        if command is not None:
            cmd = command
        else:
            quoted_nb = (
                subprocess.list2cmdline([notebook])
                if self.platform == "win32"
                else shlex.quote(notebook)
            )
            cmd = f"notebookbridge watch --run-once --notebook {quoted_nb}"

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
        res = self.guard.run(["crontab", "-l"], check=False, text=True, capture_output=True)
        if res.returncode == 0:
            return res.stdout or ""
        stderr = (res.stderr or "").lower()
        if "no crontab" in stderr:
            return ""
        raise SubprocessExecutionError(
            message=f"Failed to read user crontab: {(res.stderr or '').strip()}",
            cmd=["crontab", "-l"],
            returncode=res.returncode,
            stdout=res.stdout,
            stderr=res.stderr,
        )

    def _install_linux_crontab(self, frequency: str, cmd: str) -> ScheduleStatus:
        cron_expr_map = {
            "hourly": "0 * * * *",
            "daily": "0 9 * * *",
            "weekly": "0 9 * * 1",
        }
        cron_expr = cron_expr_map.get(frequency, "0 9 * * *")
        cron_cmd = re.sub(
            r"(\\*)%",
            lambda m: m.group(1) + (r"\%" if len(m.group(1)) % 2 == 0 else "%"),
            cmd,
        )
        block = f"{CRON_BEGIN_MARKER}\n{cron_expr} {cron_cmd}\n{CRON_END_MARKER}\n"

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
        if CRON_BEGIN_MARKER not in existing:
            return ScheduleStatus(
                installed=False,
                backend="crontab",
                frequency="",
                command="",
            )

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

        if plist_path.exists():
            self.guard.run(
                ["launchctl", "unload", str(plist_path)],
                check=False,
                text=True,
                capture_output=True,
            )

        plist_data = {
            "Label": "com.notebookbridge.watch",
            "ProgramArguments": ["/bin/sh", "-c", cmd],
            "StartInterval": interval_seconds,
            "RunAtLoad": True,
        }
        plist_bytes = plistlib.dumps(plist_data)
        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                dir=plist_path.parent,
                prefix=".com.notebookbridge.watch.",
                suffix=".tmp",
                delete=False,
            ) as tmp_file:
                tmp_path = Path(tmp_file.name)
                tmp_file.write(plist_bytes)
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            atomic_replace_with_retry(tmp_path, plist_path)
            tmp_path = None
        finally:
            if tmp_path is not None:
                with suppress(OSError):
                    tmp_path.unlink(missing_ok=True)

        load_res = self.guard.run(
            ["launchctl", "load", str(plist_path)],
            check=False,
            text=True,
            capture_output=True,
        )
        warning = ""
        if load_res.returncode != 0:
            err_msg = (load_res.stderr or "").strip()
            warning = f"launchctl load failed (code {load_res.returncode}): {err_msg}"

        return ScheduleStatus(
            installed=True,
            backend="launchd",
            frequency=frequency,
            command=cmd,
            warning=warning,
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
            plist_data = plistlib.loads(plist_path.read_bytes())
            seconds = int(plist_data.get("StartInterval", 86400))
            reverse_map = {3600: "hourly", 86400: "daily", 604800: "weekly"}
            freq = reverse_map.get(seconds, "custom")
            prog_args = plist_data.get("ProgramArguments", [])
            cmd = prog_args[2] if len(prog_args) >= _MIN_PROG_ARGS else ""
            return ScheduleStatus(
                installed=True,
                backend="launchd",
                frequency=freq,
                command=cmd,
            )
        except Exception as err:  # noqa: BLE001
            return ScheduleStatus(
                installed=True,
                backend="launchd",
                frequency="daily",
                command="",
                warning=f"Failed to parse launchd plist: {err}",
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

    @staticmethod
    def _parse_schtasks_line(line: str) -> tuple[str | None, str | None]:
        if ":" not in line:
            return None, None
        key, _, val = line.partition(":")
        key_lower = key.strip().lower()
        val_clean = val.strip()
        if "task to run" in key_lower:
            return val_clean, None
        if "schedule type" in key_lower or key_lower == "schedule":
            v_upper = val_clean.upper()
            for token, f in (("HOURLY", "hourly"), ("WEEKLY", "weekly"), ("DAILY", "daily")):
                if token in v_upper:
                    return None, f
            return None, "custom"
        return None, None

    def _status_windows(self) -> ScheduleStatus:
        try:
            res = self.guard.run(
                ["schtasks", "/Query", "/TN", "NotebookBridgeWatch", "/FO", "LIST", "/V"],
                check=False,
                text=True,
                capture_output=True,
            )
            if res.returncode != 0:
                res = self.guard.run(
                    ["schtasks", "/Query", "/TN", "NotebookBridgeWatch"],
                    check=False,
                    text=True,
                    capture_output=True,
                )
            if res.returncode != 0:
                return ScheduleStatus(
                    installed=False,
                    backend="schtasks",
                    frequency="",
                    command="",
                )

            cmd = ""
            freq = "daily"
            for line in (res.stdout or "").splitlines():
                c, f = self._parse_schtasks_line(line.strip())
                if c is not None:
                    cmd = c
                if f is not None:
                    freq = f

            return ScheduleStatus(
                installed=True,
                backend="schtasks",
                frequency=freq,
                command=cmd or "NotebookBridgeWatch",
            )
        except Exception:  # noqa: BLE001
            return ScheduleStatus(
                installed=False,
                backend="schtasks",
                frequency="",
                command="",
            )

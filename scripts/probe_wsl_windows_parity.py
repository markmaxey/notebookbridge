#!/usr/bin/env python3
"""Read-only WSL2-to-Windows local parity diagnostic probe.

Auto-skips cleanly (exit 0) on pure Linux CI where WSL_DISTRO_NAME or
powershell.exe is unavailable. On WSL2, queries Windows default HTTPS browser
UserChoice ProgId and OneDrive cloud-attribute flags without modifying host
settings, writing results to /tmp/opencode/wsl-windows-parity.log (with
fallback to /tmp/opencode-$USER/wsl-windows-parity.log).
"""

from __future__ import annotations

import getpass
import json
import os
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

_DEFAULT_LOG_PATH = Path("/tmp/opencode/wsl-windows-parity.log")  # noqa: S108
_FALLBACK_LOG_PATH = (
    Path(tempfile.gettempdir()) / f"opencode-{getpass.getuser()}" / "wsl-windows-parity.log"
)

_BROWSER_PROGID_CMD = (
    "(Get-ItemProperty -Path "
    "'HKCU:\\Software\\Microsoft\\Windows\\Shell\\Associations\\"
    "UrlAssociations\\https\\UserChoice' "
    "-ErrorAction SilentlyContinue).ProgId"
)
_ONEDRIVE_ATTR_CMD = (
    "$p = $env:OneDrive; "
    "if (-not $p) { 'ONEDRIVE_ENV_UNSET' } "
    "elseif (-not (Test-Path -LiteralPath $p)) { 'ONEDRIVE_PATH_MISSING' } "
    "else { (Get-Item -LiteralPath $p -Force).Attributes.ToString() }"
)


def resolve_log_path(requested: Path | None = None) -> Path:
    """Return a writable log path, preferring /tmp/opencode/wsl-windows-parity.log."""
    candidates = [requested] if requested is not None else [_DEFAULT_LOG_PATH, _FALLBACK_LOG_PATH]
    for candidate in candidates:
        try:
            candidate.parent.mkdir(parents=True, exist_ok=True)
            probe = candidate.parent / ".write_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
        except OSError:
            continue
        else:
            return candidate
    msg = "Unable to find a writable log directory for WSL-Windows parity probe."
    raise OSError(msg)


def _run_powershell_readonly(powershell_exe: str, script: str, timeout: int = 15) -> str:
    """Execute a read-only PowerShell command and return stripped stdout."""
    proc = subprocess.run(
        [powershell_exe, "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or f"exit={proc.returncode}").strip()
        return f"ERROR: {err}"
    return (proc.stdout or "").strip() or "EMPTY"


def run_probe(*, log_path: Path | None = None) -> dict[str, object]:
    """Run the read-only WSL2-to-Windows parity probe and write structured results."""
    wsl_distro = os.environ.get("WSL_DISTRO_NAME", "").strip()
    powershell_exe = shutil.which("powershell.exe")
    target_log = resolve_log_path(log_path)

    if not wsl_distro or not powershell_exe:
        result: dict[str, object] = {
            "timestamp": datetime.now(tz=UTC).isoformat(),
            "status": "SKIPPED",
            "reason": "Not running under WSL2 with powershell.exe available",
            "wsl_distro": wsl_distro or None,
            "powershell_exe": powershell_exe,
        }
        target_log.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(f"[SKIP] WSL2-to-Windows parity probe skipped ({result['reason']}).")
        print(f"[LOG] {target_log}")
        return result

    prog_id = _run_powershell_readonly(powershell_exe, _BROWSER_PROGID_CMD)
    onedrive_attrs = _run_powershell_readonly(powershell_exe, _ONEDRIVE_ATTR_CMD)

    result = {
        "timestamp": datetime.now(tz=UTC).isoformat(),
        "status": "OK",
        "wsl_distro": wsl_distro,
        "powershell_exe": powershell_exe,
        "windows_https_userchoice_progid": prog_id,
        "onedrive_root_attributes": onedrive_attrs,
    }
    target_log.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print("[OK] WSL2-to-Windows parity probe completed.")
    print(f"[BROWSER] UserChoice ProgId: {prog_id}")
    print(f"[ONEDRIVE] Root Attributes: {onedrive_attrs}")
    print(f"[LOG] {target_log}")
    return result


def main() -> int:
    """CLI entrypoint for the WSL2-to-Windows parity probe."""
    run_probe()
    return 0


if __name__ == "__main__":
    sys.exit(main())

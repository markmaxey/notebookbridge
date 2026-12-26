"""System-browser and persistent Playwright Chromium runtime resolver.

Resolves browser runtimes outside PyInstaller ``_MEIPASS`` temporary extraction
directories by probing OS-native Edge/Chrome channels first and falling back to
a persistent ``platformdirs`` Playwright Chromium cache.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import platformdirs

from notebookbridge.domain.exceptions import BrowserRuntimeMissingError

if TYPE_CHECKING:
    from collections.abc import Callable, Generator

    from playwright.sync_api import BrowserContext

__all__ = [
    "BrowserChannelCandidate",
    "BrowserRuntimeResolver",
    "build_default_launch_args",
    "detect_os_default_browser",
]

_LINUX_SANDBOX_FLAGS: tuple[str, ...] = (
    "--no-sandbox",
    "--disable-setuid-sandbox",
)
_SHARED_LAUNCH_ARGS: tuple[str, ...] = ("--disable-dev-shm-usage",)
_DEFAULT_LAUNCH_ARGS: list[str] = [
    *_LINUX_SANDBOX_FLAGS,
    *_SHARED_LAUNCH_ARGS,
]
_VALID_BROWSER_PREFERENCES: frozenset[str] = frozenset({"auto", "chrome", "msedge"})
_AUTOMATION_EVASION_ARGS: tuple[str, ...] = ("--disable-blink-features=AutomationControlled",)
_IGNORED_DEFAULT_ARGS: tuple[str, ...] = ("--enable-automation",)


def build_default_launch_args(platform_name: str | None = None) -> list[str]:
    """Return Chromium launch flags appropriate for the target platform.

    Strips Linux-only sandbox compatibility flags (``--no-sandbox`` and
    ``--disable-setuid-sandbox``) on Windows and macOS while retaining them
    on Linux.
    """
    target = sys.platform if platform_name is None else platform_name
    if target in ("win32", "darwin"):
        return list(_SHARED_LAUNCH_ARGS)
    return [*_LINUX_SANDBOX_FLAGS, *_SHARED_LAUNCH_ARGS]


def _read_windows_user_choice_prog_id() -> str | None:
    """Read the default HTTPS browser ProgId from Windows HKCU UserChoice."""
    if sys.platform != "win32":
        return None
    try:
        import winreg

        key_path = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
            value, _ = winreg.QueryValueEx(key, "ProgId")
            return str(value) if value is not None else None
    except OSError:
        return None


def detect_os_default_browser(
    preferred_browser: str = "auto",
    prog_id_reader: Callable[[], str | None] | None = None,
) -> tuple[str, str]:
    """Resolve ``(primary, fallback)`` Chromium browser channel order.

    Explicit ``preferred_browser`` (``"chrome"`` or ``"msedge"``) overrides OS
    detection. When set to ``"auto"``, inspects ``prog_id_reader`` (defaulting
    to the Windows HKCU ``UserChoice`` ProgId on ``win32``): ``ChromeHTML``
    selects ``("chrome", "msedge")``, ``MSEdgeHTM`` selects
    ``("msedge", "chrome")``, and unknown/non-Chromium/``None`` values fall
    back safely to ``("chrome", "msedge")``.
    """
    pref = (preferred_browser or "auto").strip().lower()
    if pref not in _VALID_BROWSER_PREFERENCES:
        pref = "auto"

    if pref == "msedge":
        return ("msedge", "chrome")
    if pref == "chrome":
        return ("chrome", "msedge")

    reader = _read_windows_user_choice_prog_id if prog_id_reader is None else prog_id_reader
    prog_id = reader()
    if prog_id:
        normalized = prog_id.strip().lower()
        if normalized.startswith("msedgehtm"):
            return ("msedge", "chrome")
        if normalized.startswith("chromehtml"):
            return ("chrome", "msedge")
    return ("chrome", "msedge")


@dataclass(frozen=True)
class BrowserChannelCandidate:
    """Resolved browser runtime candidate for Playwright persistent context launch."""

    channel: str | None
    executable_path: Path | None
    source: Literal["system_edge", "system_chrome", "playwright_cache"]


def _is_inside_meipass(path: Path) -> bool:
    """Return True if path resides inside a PyInstaller _MEIPASS directory."""
    meipass = getattr(sys, "_MEIPASS", None)
    if not meipass:
        return False
    try:
        return path.resolve().is_relative_to(Path(meipass).resolve())
    except OSError:
        return str(path).startswith(str(meipass))


_CHANNEL_BINARIES: dict[tuple[str, str], tuple[str, ...]] = {
    ("msedge", "win32"): ("msedge.exe", "msedge"),
    ("chrome", "win32"): ("chrome.exe", "chrome"),
}


def _os_browser_paths(channel: str, platform_name: str) -> tuple[tuple[str, ...], list[Path]]:
    if channel == "msedge":
        binaries = _CHANNEL_BINARIES.get(
            (channel, platform_name),
            ("microsoft-edge", "microsoft-edge-stable", "msedge"),
        )
        sub_parts = ("Microsoft", "Edge", "Application", "msedge.exe")
        mac_path = Path("/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge")
    else:
        binaries = _CHANNEL_BINARIES.get(
            (channel, platform_name),
            ("google-chrome", "google-chrome-stable", "chromium", "chrome"),
        )
        sub_parts = ("Google", "Chrome", "Application", "chrome.exe")
        mac_path = Path("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

    os_paths: list[Path] = []
    if platform_name == "win32":
        for env_key in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
            base = os.environ.get(env_key)
            if base:
                os_paths.append(Path(base).joinpath(*sub_parts))
    elif platform_name == "darwin":
        os_paths.append(mac_path)
    return binaries, os_paths


def _default_executable_finder(channel: str, platform_name: str) -> Path | None:
    """Locate an installed system Edge or Chrome executable for the host OS."""
    binary_names, os_paths = _os_browser_paths(channel, platform_name)
    for name in binary_names:
        found = shutil.which(name)
        if found:
            return Path(found)
    return next((c for c in os_paths if c.is_file()), None)


def _default_command_runner(cmd: list[str], env: dict[str, str]) -> int:
    """Execute a subprocess command and return its exit code."""
    proc = subprocess.run(cmd, env=env, check=False)  # noqa: S603
    return int(proc.returncode)


@contextmanager
def _scoped_playwright_browsers_path(browsers_dir: Path) -> Generator[None]:
    """Temporarily set PLAYWRIGHT_BROWSERS_PATH and restore its prior value or absence."""
    had_prev = "PLAYWRIGHT_BROWSERS_PATH" in os.environ
    prev_value = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers_dir)
    try:
        yield
    finally:
        if had_prev and prev_value is not None:
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = prev_value
        else:
            os.environ.pop("PLAYWRIGHT_BROWSERS_PATH", None)


class BrowserRuntimeResolver:
    """Resolves system Edge/Chrome channels and persistent platformdirs Chromium cache."""

    def __init__(
        self,
        *,
        platform_name: str | None = None,
        executable_finder: Callable[[str], Path | None] | None = None,
        command_runner: Callable[[list[str], dict[str, str]], int] | None = None,
        preferred_browser: str = "auto",
        prog_id_reader: Callable[[], str | None] | None = None,
    ) -> None:
        self._platform_name = platform_name or sys.platform
        self._executable_finder = executable_finder
        self._command_runner = command_runner or _default_command_runner
        self._preferred_browser = preferred_browser
        self._prog_id_reader = prog_id_reader

    def _default_playwright_cache_dirs(self) -> tuple[Path, ...]:
        """Return standard OS Playwright cache directories for fallback lookup."""
        home = Path.home()
        if self._platform_name == "win32":
            local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
            candidates: list[Path] = []
            if local_app_data:
                candidates.append(Path(local_app_data) / "ms-playwright")
            candidates.append(home / "AppData" / "Local" / "ms-playwright")
            return tuple(candidates)
        if self._platform_name == "darwin":
            return (home / "Library" / "Caches" / "ms-playwright",)
        return (home / ".cache" / "ms-playwright",)

    def resolve_browsers_dir(self) -> Path:
        """Return persistent Playwright browsers cache path outside _MEIPASS."""
        pinned = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "").strip()
        if pinned:
            pinned_path = Path(pinned)
            if not _is_inside_meipass(pinned_path):
                return pinned_path

        return Path(platformdirs.user_cache_dir("NotebookBridge")) / "ms-playwright"

    def _probe_channel(self, channel: str) -> Path | None:
        if self._executable_finder is not None:
            return self._executable_finder(channel)
        return _default_executable_finder(channel, self._platform_name)

    def _find_cached_chromium(self, browsers_dir: Path) -> Path | None:
        if not browsers_dir.is_dir():
            return None
        for entry in sorted(browsers_dir.iterdir()):
            if entry.is_dir() and entry.name.startswith("chromium-"):
                return entry
        return None

    def detect_available_runtime(self) -> BrowserChannelCandidate | None:
        """Probe system Chrome/Edge channels by OS default/preference, then platformdirs cache."""
        reader = self._prog_id_reader
        if reader is None and self._platform_name != "win32":

            def _no_prog_id() -> None:
                return None

            reader = _no_prog_id
        channel_order: tuple[str, ...] = detect_os_default_browser(
            preferred_browser=self._preferred_browser,
            prog_id_reader=reader,
        )
        for channel in channel_order:
            exe_path = self._probe_channel(channel)
            if exe_path is not None:
                source: Literal["system_edge", "system_chrome"] = (
                    "system_edge" if channel == "msedge" else "system_chrome"
                )
                return BrowserChannelCandidate(
                    channel=channel,
                    executable_path=exe_path,
                    source=source,
                )

        browsers_dir = self.resolve_browsers_dir()
        cached = self._find_cached_chromium(browsers_dir)
        if cached is not None:
            return BrowserChannelCandidate(
                channel=None,
                executable_path=cached,
                source="playwright_cache",
            )
        return None

    def install_playwright_chromium(
        self,
        progress_callback: Callable[[str], None] | None = None,
    ) -> Path:
        """Download Playwright Chromium into the persistent platformdirs cache."""
        browsers_dir = self.resolve_browsers_dir()
        browsers_dir.mkdir(parents=True, exist_ok=True)
        env = dict(os.environ)
        env["PLAYWRIGHT_BROWSERS_PATH"] = str(browsers_dir)

        if progress_callback is not None:
            progress_callback(f"Installing Chromium browser runtime into {browsers_dir}...")

        cmd = [sys.executable, "-m", "playwright", "install", "chromium"]
        if getattr(sys, "frozen", False):
            try:
                from playwright._impl._driver import (
                    compute_driver_executable,
                )

                driver_exec, driver_cli = compute_driver_executable()
                cmd = [str(driver_exec), str(driver_cli), "install", "chromium"]
            except ImportError:
                pass
        rc = self._command_runner(cmd, env)
        if rc != 0:
            msg = f"Failed to install Playwright Chromium runtime into {browsers_dir} (exit {rc})"
            raise BrowserRuntimeMissingError(browsers_dir=browsers_dir, message=msg)

        if progress_callback is not None:
            progress_callback("Chromium browser runtime installed.")
        return browsers_dir

    def _resolve_playwright_binary(self, base: Path) -> Path | None:
        if base.is_file():
            return base
        rel_candidates = (
            "chrome-linux64/chrome",
            "chrome-linux/chrome",
            "chrome-win64/chrome.exe",
            "chrome-win/chrome.exe",
            (
                "chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/"
                "Google Chrome for Testing"
            ),
            "chrome-mac-x64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
            "chrome-mac/Chromium.app/Contents/MacOS/Chromium",
        )
        for rel in rel_candidates:
            exe = base / rel
            if exe.is_file():
                return exe
        return None

    def resolve_executable_path(self) -> Path | None:
        """Return the concrete browser executable binary for un-automated launch."""
        candidate = self.detect_available_runtime()
        if candidate is not None and candidate.executable_path is not None:
            if candidate.source != "playwright_cache":
                return candidate.executable_path
            return self._resolve_playwright_binary(candidate.executable_path)

        for fallback_dir in self._default_playwright_cache_dirs():
            if not _is_inside_meipass(fallback_dir):
                fallback_cached = self._find_cached_chromium(fallback_dir)
                if fallback_cached is not None:
                    return self._resolve_playwright_binary(fallback_cached)
        return None

    def launch_unautomated_browser(
        self,
        url: str,
        user_data_dir: Path,
        *,
        popen_fn: Callable[..., subprocess.Popen[bytes]] = subprocess.Popen,
    ) -> subprocess.Popen[bytes]:
        """Launch a plain browser subprocess with no Playwright/CDP automation flags."""
        browsers_dir = self.resolve_browsers_dir()
        exe_path = self.resolve_executable_path()
        if exe_path is None:
            raise BrowserRuntimeMissingError(browsers_dir=browsers_dir)

        user_data_dir.mkdir(parents=True, exist_ok=True)
        cmd = [
            str(exe_path),
            f"--user-data-dir={user_data_dir}",
            "--no-first-run",
            "--no-default-browser-check",
            url,
        ]
        return popen_fn(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def launch_persistent_context(
        self,
        playwright_obj: Any,  # noqa: ANN401
        user_data_dir: Path,
        *,
        headless: bool,
        timeout_ms: int = 30_000,
        args: list[str] | None = None,
    ) -> BrowserContext:
        """Launch a persistent BrowserContext using system Edge/Chrome or cached Chromium."""
        browsers_dir = self.resolve_browsers_dir()
        candidate = self.detect_available_runtime()
        if candidate is None:
            raise BrowserRuntimeMissingError(browsers_dir=browsers_dir)

        base_args = build_default_launch_args(self._platform_name) if args is None else list(args)
        launch_args = [
            *base_args,
            *(flag for flag in _AUTOMATION_EVASION_ARGS if flag not in base_args),
        ]
        launch_kwargs: dict[str, Any] = {
            "user_data_dir": str(user_data_dir),
            "headless": headless,
            "args": launch_args,
            "ignore_default_args": list(_IGNORED_DEFAULT_ARGS),
            "timeout": timeout_ms,
        }
        with _scoped_playwright_browsers_path(browsers_dir):
            if candidate.channel is not None:
                launch_kwargs["channel"] = candidate.channel
                try:
                    return playwright_obj.chromium.launch_persistent_context(**launch_kwargs)
                except Exception:
                    cached = self._find_cached_chromium(browsers_dir)
                    if cached is None:
                        raise
                    launch_kwargs.pop("channel", None)

            return playwright_obj.chromium.launch_persistent_context(**launch_kwargs)

"""Unified Connections & Authentication Service for NotebookBridge.

Provides:
- ProviderKind enumeration for all authenticated and configured external integrations
- ProviderConnectionStatus aggregate
- AuthSessionManager for OS cloud folder detection, isolated browser profiles,
  interactive headed sign-in, IMAP verification, and provider disconnection.
"""

from __future__ import annotations

import contextlib
import functools
import imaplib
import logging
import os
import subprocess
import sys
import threading
import time
import urllib.parse
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any

import flet as ft
import platformdirs
from playwright.sync_api import sync_playwright

from notebookbridge.adapters.playwright_gateway import (
    _SESSION_ARTIFACT_NAMES,
    resolve_default_playwright_profile_dir,
    validate_wsl_profile_path,
)
from notebookbridge.domain.exceptions import BrowserRuntimeMissingError
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.services.browser_runtime import (
    BrowserRuntimeResolver,
    _default_executable_finder,
    detect_os_default_browser,
)
from notebookbridge.utils.diagnostics import sanitize_pii

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping

logger = logging.getLogger(__name__)

__all__ = [
    "IMAP_PRESET_HOSTS",
    "PROVIDER_DISPLAY_NAMES",
    "PROVIDER_LOGIN_URLS",
    "AuthSessionManager",
    "ProviderConnectionStatus",
    "ProviderKind",
    "build_inline_signin_card",
    "is_authenticated_provider_url",
    "normalize_provider",
]


class ProviderKind(StrEnum):
    """Enumeration of external integration providers requiring auth or setup."""

    NOTEBOOKLM = "notebooklm"
    GDRIVE = "gdrive"
    ONEDRIVE = "onedrive"
    DROPBOX = "dropbox"
    OBSIDIAN = "obsidian"
    ANYTHINGLLM = "anythingllm"
    IMAP = "imap"


PROVIDER_DISPLAY_NAMES: dict[ProviderKind, str] = {
    ProviderKind.NOTEBOOKLM: "Google NotebookLM",
    ProviderKind.GDRIVE: "Google Drive",
    ProviderKind.ONEDRIVE: "Microsoft OneDrive",
    ProviderKind.DROPBOX: "Dropbox",
    ProviderKind.OBSIDIAN: "Obsidian",
    ProviderKind.ANYTHINGLLM: "AnythingLLM",
    ProviderKind.IMAP: "IMAP Email",
}

PROVIDER_LOGIN_URLS: dict[ProviderKind, str] = {
    ProviderKind.NOTEBOOKLM: "https://notebooklm.google.com",
    ProviderKind.GDRIVE: "https://drive.google.com",
    ProviderKind.ONEDRIVE: "https://onedrive.live.com",
    ProviderKind.DROPBOX: "https://www.dropbox.com/login",
}

IMAP_PRESET_HOSTS: dict[str, str] = {
    "gmail": "imap.gmail.com",
    "outlook": "outlook.office365.com",
    "yahoo": "imap.mail.yahoo.com",
    "aol": "imap.aol.com",
}


def normalize_provider(provider: ProviderKind | str) -> ProviderKind:
    """Normalize input into canonical ProviderKind."""
    if isinstance(provider, ProviderKind):
        return provider
    val = str(provider).strip().lower()
    for p in ProviderKind:
        if p.value == val or p.name.lower() == val:
            return p
    if val in ("google drive", "google_drive", "google-drive"):
        return ProviderKind.GDRIVE
    if val in ("microsoft onedrive", "one_drive", "one-drive"):
        return ProviderKind.ONEDRIVE
    if val in ("anything_llm", "anything-llm"):
        return ProviderKind.ANYTHINGLLM
    return ProviderKind(val)


def _host_matches(host: str, domain: str) -> bool:
    return host == domain or host.endswith(f".{domain}")


def is_authenticated_provider_url(url: str, provider: ProviderKind | str) -> bool:
    """Return True if url indicates an authenticated session for provider."""
    if not url:
        return False
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path.lower()
    if not host:
        return False
    p_kind = normalize_provider(provider)
    result = False
    if p_kind == ProviderKind.NOTEBOOKLM:
        result = _host_matches(host, "notebooklm.google.com") and not _host_matches(
            host, "accounts.google.com"
        )
    elif p_kind == ProviderKind.GDRIVE:
        result = _host_matches(host, "drive.google.com") and not _host_matches(
            host, "accounts.google.com"
        )
    elif p_kind == ProviderKind.ONEDRIVE:
        is_ms = _host_matches(host, "onedrive.live.com") or _host_matches(host, "sharepoint.com")
        is_login = _host_matches(host, "login.live.com") or _host_matches(
            host, "login.microsoftonline.com"
        )
        result = is_ms and not is_login
    elif p_kind == ProviderKind.DROPBOX:
        result = (
            _host_matches(host, "dropbox.com")
            and not path.startswith("/login")
            and "/oauth2" not in path
        )
    return result


@dataclass
class ProviderConnectionStatus:
    """Connection status record for an integration provider."""

    provider: ProviderKind | str
    status: str
    message: str = ""
    profile_dir: Path | None = None
    local_folder: Path | None = None

    @property
    def is_connected(self) -> bool:
        """Return True if provider is connected or locally detected."""
        return self.status in ("connected", "local_detected")

    def __bool__(self) -> bool:
        """Truthiness matches connection success."""
        return self.is_connected

    def __iter__(self) -> Iterator[bool | str]:
        """Allow tuple unpacking (is_connected, message)."""
        yield self.is_connected
        yield self.message


def _detect_gdrive_folder(home_dir: Path, env: Mapping[str, str], mac_cloud: Path) -> Path | None:
    candidates: list[Path] = []
    if env.get("GOOGLE_DRIVE_PATH"):
        candidates.append(Path(env["GOOGLE_DRIVE_PATH"]))
    candidates.extend(
        [
            home_dir / "Google Drive",
            home_dir / "GoogleDrive",
            home_dir / "My Drive",
        ]
    )
    if env.get("USERPROFILE"):
        candidates.append(Path(env["USERPROFILE"]) / "Google Drive")
    if mac_cloud.is_dir():
        with contextlib.suppress(OSError):
            candidates.extend(p for p in mac_cloud.iterdir() if p.name.startswith("GoogleDrive"))
    return next((c for c in candidates if c.is_dir()), None)


def _detect_onedrive_folder(home_dir: Path, env: Mapping[str, str], mac_cloud: Path) -> Path | None:
    candidates: list[Path] = [
        Path(env[k])
        for k in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial", "ONEDRIVE_PATH")
        if env.get(k)
    ]
    candidates.append(home_dir / "OneDrive")
    if env.get("USERPROFILE"):
        candidates.append(Path(env["USERPROFILE"]) / "OneDrive")
    if mac_cloud.is_dir():
        with contextlib.suppress(OSError):
            candidates.extend(p for p in mac_cloud.iterdir() if p.name.startswith("OneDrive"))
    return next((c for c in candidates if c.is_dir()), None)


def _detect_dropbox_folder(home_dir: Path, env: Mapping[str, str], mac_cloud: Path) -> Path | None:
    candidates: list[Path] = []
    if env.get("DROPBOX_PATH"):
        candidates.append(Path(env["DROPBOX_PATH"]))
    candidates.append(home_dir / "Dropbox")
    if env.get("USERPROFILE"):
        candidates.append(Path(env["USERPROFILE"]) / "Dropbox")
    if mac_cloud.is_dir():
        candidates.append(mac_cloud / "Dropbox")
    return next((c for c in candidates if c.is_dir()), None)


class AuthSessionManager:
    """Manager for multi-provider authentication, cloud folder discovery, and session isolation."""

    def __init__(
        self,
        base_dir: Path | None = None,
        config: AppConfig | None = None,
        config_store: AppConfigStore | None = None,
        runtime_resolver: BrowserRuntimeResolver | None = None,
    ) -> None:
        self.base_dir = base_dir
        self._config = config
        self._config_store = config_store
        self._runtime_resolver = runtime_resolver
        self._connected_providers: dict[ProviderKind, ProviderConnectionStatus] = {}
        self._is_authenticating: bool = False
        self._auth_lock = threading.Lock()
        self._active_browser_process: Any = None
        self._active_cancel_event: threading.Event | None = None

    def _try_acquire_auth_slot(self) -> bool:
        with self._auth_lock:
            if self._is_authenticating:
                return False
            self._is_authenticating = True
            return True

    def _release_auth_slot(self) -> None:
        with self._auth_lock:
            self._is_authenticating = False
            self._active_browser_process = None
            self._active_cancel_event = None

    @staticmethod
    def _terminate_process(proc: Any) -> None:  # noqa: ANN401
        if proc is None:
            return
        with contextlib.suppress(Exception):
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=3.0)
                except Exception:  # noqa: BLE001
                    proc.kill()
                    proc.wait(timeout=1.0)

    def cancel_active_auth(self) -> None:
        """Terminate any active non-automated sign-in browser process."""
        with self._auth_lock:
            proc = self._active_browser_process
            cancel_evt = self._active_cancel_event
            if cancel_evt is not None:
                cancel_evt.set()
        self._terminate_process(proc)

    @property
    def config(self) -> AppConfig:
        """Return loaded AppConfig instance."""
        if self._config is not None:
            return self._config
        if self._config_store is not None:
            return self._config_store.load()
        return AppConfig()

    @property
    def config_store(self) -> AppConfigStore | None:
        """Return configured AppConfigStore if available."""
        return self._config_store

    def _display_name(self, provider: ProviderKind) -> str:
        return PROVIDER_DISPLAY_NAMES.get(provider, provider.value.capitalize())

    def get_profile_dir(self, provider: ProviderKind | str) -> Path:
        """Resolve OS-isolated Chromium profile root for a provider with legacy fallback."""
        p_kind = normalize_provider(provider)

        # Legacy fallback for notebooklm if base_dir is not explicitly customized
        if p_kind == ProviderKind.NOTEBOOKLM and self.base_dir is None:
            legacy_dir = resolve_default_playwright_profile_dir()
            user_dir = Path(platformdirs.user_data_dir("NotebookBridge"))
            standard_dir = user_dir / "profiles" / "notebooklm"
            if legacy_dir.exists() and not standard_dir.exists():
                validate_wsl_profile_path(legacy_dir)
                return legacy_dir

        if self.base_dir is not None:
            profile_dir = self.base_dir / "profiles" / p_kind.value
        else:
            user_dir = Path(platformdirs.user_data_dir("NotebookBridge"))
            profile_dir = user_dir / "profiles" / p_kind.value

        validate_wsl_profile_path(profile_dir)
        return profile_dir

    @staticmethod
    def clean_stale_locks(profile_dir: Path) -> None:
        """Remove stale SingletonLock and Chromium lock files before browser launch."""
        if not profile_dir.is_dir():
            return
        for lock_name in ("SingletonLock", "SingletonSocket", "SingletonCookie"):
            lock_path = profile_dir / lock_name
            try:
                if lock_path.is_symlink() or lock_path.exists():
                    lock_path.unlink(missing_ok=True)
            except OSError:
                pass

    @staticmethod
    def detect_local_cloud_folders(
        home_dir: Path | None = None,
        env: Mapping[str, str] | None = None,
    ) -> dict[str, Path]:
        """Discover mounted desktop sync folders (Google Drive, OneDrive, Dropbox)."""
        h_dir = Path.home() if home_dir is None else home_dir
        e_map = os.environ if env is None else env
        mac_cloud = h_dir / "Library" / "CloudStorage"

        results: dict[str, Path] = {}

        gdrive = _detect_gdrive_folder(h_dir, e_map, mac_cloud)
        if gdrive is not None:
            results["gdrive"] = gdrive
            results["Google Drive"] = gdrive

        onedrive = _detect_onedrive_folder(h_dir, e_map, mac_cloud)
        if onedrive is not None:
            results["onedrive"] = onedrive
            results["OneDrive"] = onedrive

        dropbox = _detect_dropbox_folder(h_dir, e_map, mac_cloud)
        if dropbox is not None:
            results["dropbox"] = dropbox
            results["Dropbox"] = dropbox

        return results

    @staticmethod
    def _has_saved_session(profile_dir: Path) -> bool:
        """Check if persistent Chromium session artifacts exist in profile directory."""
        if not profile_dir.is_dir():
            return False
        return any(
            (profile_dir / rel_path).is_file() and (profile_dir / rel_path).stat().st_size > 0
            for rel_path in _SESSION_ARTIFACT_NAMES
        )

    def _eval_cloud_status(self, p_kind: ProviderKind) -> ProviderConnectionStatus | None:
        cloud_folders = self.detect_local_cloud_folders()
        if p_kind.value in cloud_folders:
            folder = cloud_folders[p_kind.value]
            return ProviderConnectionStatus(
                provider=p_kind,
                status="local_detected",
                message=f"Local sync folder detected at {folder}",
                local_folder=folder,
            )
        return None

    def _eval_browser_status(self, p_kind: ProviderKind) -> ProviderConnectionStatus:
        prof_dir = self.get_profile_dir(p_kind)
        if self._has_saved_session(prof_dir):
            return ProviderConnectionStatus(
                provider=p_kind,
                status="connected",
                message=f"Authenticated browser session active ({self._display_name(p_kind)}).",
                profile_dir=prof_dir,
            )
        return ProviderConnectionStatus(
            provider=p_kind,
            status="sign_in_required",
            message=f"Sign in to {self._display_name(p_kind)} to continue.",
            profile_dir=prof_dir,
        )

    def _eval_other_provider_status(self, p_kind: ProviderKind) -> ProviderConnectionStatus:
        if p_kind == ProviderKind.OBSIDIAN:
            vault_dir = self.config.obsidian_vault_dir
            if vault_dir and Path(vault_dir).is_dir():
                return ProviderConnectionStatus(
                    provider=p_kind,
                    status="connected",
                    message=f"Obsidian vault linked at {vault_dir}",
                    local_folder=Path(vault_dir),
                )
            return ProviderConnectionStatus(
                provider=p_kind,
                status="sign_in_required",
                message="Obsidian vault directory not configured.",
            )

        if p_kind == ProviderKind.ANYTHINGLLM:
            endpoint = self.config.target_endpoint
            if endpoint:
                return ProviderConnectionStatus(
                    provider=p_kind,
                    status="connected",
                    message=f"AnythingLLM endpoint configured ({endpoint}).",
                )
            return ProviderConnectionStatus(
                provider=p_kind,
                status="sign_in_required",
                message="AnythingLLM endpoint not configured.",
            )

        return ProviderConnectionStatus(
            provider=p_kind,
            status="sign_in_required",
            message="IMAP credentials not verified.",
        )

    def get_status(self, provider: ProviderKind | str) -> ProviderConnectionStatus:
        """Evaluate and return connection status for the specified provider."""
        p_kind = normalize_provider(provider)

        with self._auth_lock:
            if p_kind in self._connected_providers:
                return self._connected_providers[p_kind]

        if p_kind in (ProviderKind.GDRIVE, ProviderKind.ONEDRIVE, ProviderKind.DROPBOX):
            cloud_status = self._eval_cloud_status(p_kind)
            if cloud_status is not None:
                return cloud_status

        if p_kind in (
            ProviderKind.NOTEBOOKLM,
            ProviderKind.GDRIVE,
            ProviderKind.ONEDRIVE,
            ProviderKind.DROPBOX,
        ):
            return self._eval_browser_status(p_kind)

        return self._eval_other_provider_status(p_kind)

    def list_all_statuses(self) -> list[ProviderConnectionStatus]:
        """Return connection status across all 7 providers."""
        return [self.get_status(p) for p in ProviderKind]

    def _handle_auth_exception(
        self, exc: Exception, p_kind: ProviderKind, profile_dir: Path
    ) -> ProviderConnectionStatus:
        err_type = type(exc).__name__
        err_msg = str(exc)
        if (
            isinstance(exc, TimeoutError)
            or "TimeoutError" in err_type
            or "Timeout" in err_type
            or "timed out" in err_msg.lower()
        ):
            return ProviderConnectionStatus(
                provider=p_kind,
                status="expired",
                message=f"Authentication for {self._display_name(p_kind)} timed out.",
                profile_dir=profile_dir,
            )
        if (
            "TargetClosedError" in err_type
            or "Target page, context or browser has been closed" in err_msg
            or "target closed" in err_msg.lower()
            or "closed" in err_msg.lower()
        ):
            return ProviderConnectionStatus(
                provider=p_kind,
                status="cancelled",
                message=(
                    f"Authentication for {self._display_name(p_kind)} cancelled by user "
                    "(staged inputs retained; JIT fallback available)."
                ),
                profile_dir=profile_dir,
            )
        return ProviderConnectionStatus(
            provider=p_kind,
            status="cancelled",
            message=f"Authentication error: {sanitize_pii(err_msg)}",
            profile_dir=profile_dir,
        )

    def _start_auth_context(
        self,
        profile_dir: Path,
        timeout_ms: int,
        context_factory: Callable[..., Any] | None,
    ) -> tuple[Any, Any]:
        if context_factory is not None:
            ctx = context_factory(
                profile_dir=profile_dir,
                headless=False,
                timeout_ms=timeout_ms,
            )
            return None, ctx
        # Background-only: callers must dispatch off any active asyncio/Flet UI loop.
        playwright_obj = sync_playwright().start()
        preferred = getattr(self.config, "preferred_browser", "auto")
        resolver = self._runtime_resolver or BrowserRuntimeResolver(preferred_browser=preferred)
        ctx = resolver.launch_persistent_context(
            playwright_obj,
            profile_dir,
            headless=False,
            timeout_ms=timeout_ms,
        )
        return playwright_obj, ctx

    def _in_progress_status(
        self, p_kind: ProviderKind, profile_dir: Path
    ) -> ProviderConnectionStatus:
        return ProviderConnectionStatus(
            provider=p_kind,
            status="cancelled",
            message=(
                f"Sign-in for {self._display_name(p_kind)} is already in progress. "
                "Please finish or cancel the active browser window."
            ),
            profile_dir=profile_dir,
        )

    def _run_authenticated_navigation(
        self,
        context: Any,  # noqa: ANN401
        p_kind: ProviderKind,
        profile_dir: Path,
        url: str,
        timeout_ms: int,
    ) -> None:
        pages = getattr(context, "pages", None)
        page = pages[0] if (isinstance(pages, list) and pages) else context.new_page()
        if hasattr(page, "goto") and callable(page.goto):
            page.goto(url, timeout=timeout_ms)

        # Wait for authenticated post-login URL condition without fixed sleeps
        predicate = functools.partial(is_authenticated_provider_url, provider=p_kind)
        if hasattr(page, "wait_for_url") and callable(page.wait_for_url):
            page.wait_for_url(predicate, timeout=timeout_ms)
        elif hasattr(page, "wait_for_function") and callable(page.wait_for_function):
            page.wait_for_function(
                "() => !window.location.href.includes('accounts.google.com') && "
                "!window.location.href.includes('login.live.com') && "
                "!window.location.href.includes('dropbox.com/login')",
                timeout=timeout_ms,
            )

        if hasattr(context, "storage_state") and callable(context.storage_state):
            state_path = profile_dir / "storage_state.json"
            with contextlib.suppress(Exception):
                context.storage_state(path=str(state_path))
                if os.name != "nt" and state_path.exists():
                    with contextlib.suppress(OSError):
                        state_path.chmod(0o600)

    def authenticate_browser_provider(
        self,
        provider: ProviderKind | str,
        *,
        timeout_ms: int = 180_000,
        context_factory: Callable[..., Any] | None = None,
    ) -> ProviderConnectionStatus:
        """Launch interactive headed Chromium session for provider authentication.

        Forces headless=False, clears stale SingletonLock, catches TargetClosedError
        and TimeoutError, and cleans up context in finally block.
        """
        p_kind = normalize_provider(provider)
        profile_dir = self.get_profile_dir(p_kind)
        if not self._try_acquire_auth_slot():
            return self._in_progress_status(p_kind, profile_dir)

        profile_dir.mkdir(parents=True, exist_ok=True)
        self.clean_stale_locks(profile_dir)

        url = PROVIDER_LOGIN_URLS.get(p_kind, "https://accounts.google.com")
        playwright_obj: Any = None
        context: Any = None

        try:
            playwright_obj, context = self._start_auth_context(
                profile_dir, timeout_ms, context_factory
            )
            self._run_authenticated_navigation(context, p_kind, profile_dir, url, timeout_ms)
        except BrowserRuntimeMissingError:
            raise
        except Exception as exc:  # noqa: BLE001
            return self._handle_auth_exception(exc, p_kind, profile_dir)
        else:
            status = ProviderConnectionStatus(
                provider=p_kind,
                status="connected",
                message=f"Successfully authenticated {self._display_name(p_kind)}.",
                profile_dir=profile_dir,
            )
            with self._auth_lock:
                self._connected_providers[p_kind] = status
            return status
        finally:
            if context is not None:
                with contextlib.suppress(Exception):
                    context.close()
            if playwright_obj is not None:
                with contextlib.suppress(Exception):
                    playwright_obj.stop()
            self.clean_stale_locks(profile_dir)
            self._release_auth_slot()

    def _resolve_system_browser_executable(self) -> Path | None:
        preferred = getattr(self.config, "preferred_browser", "auto")
        for channel in detect_os_default_browser(preferred_browser=preferred):
            exe = _default_executable_finder(channel, sys.platform)
            if exe is not None:
                return exe
        resolver = self._runtime_resolver or BrowserRuntimeResolver(preferred_browser=preferred)
        return resolver.resolve_executable_path()

    def launch_system_browser_signin(
        self,
        provider: ProviderKind | str,
        *,
        executable_path: Path | None = None,
        popen_factory: Callable[..., Any] | None = None,
        timeout_seconds: float = 180.0,
        cancel_event: threading.Event | None = None,
    ) -> ProviderConnectionStatus:
        """Launch a non-automated system browser via subprocess.Popen for sign-in.

        Uses a dedicated ``--user-data-dir`` with no Playwright automation flags,
        enforces a single-flight ``_is_authenticating`` guard, and deterministically
        terminates the process and clears stale locks in ``try/finally``.
        """
        p_kind = normalize_provider(provider)
        profile_dir = self.get_profile_dir(p_kind)
        if not self._try_acquire_auth_slot():
            return self._in_progress_status(p_kind, profile_dir)

        proc: Any = None
        wait_event = cancel_event if cancel_event is not None else threading.Event()
        try:
            exe = executable_path or self._resolve_system_browser_executable()
            if exe is None:
                browsers_dir = (
                    self._runtime_resolver.resolve_browsers_dir()
                    if self._runtime_resolver is not None
                    else BrowserRuntimeResolver().resolve_browsers_dir()
                )
                return self._handle_missing_runtime(browsers_dir)

            profile_dir.mkdir(parents=True, exist_ok=True)
            self.clean_stale_locks(profile_dir)

            url = PROVIDER_LOGIN_URLS.get(p_kind, "https://accounts.google.com")
            cmd = [
                str(exe),
                f"--user-data-dir={profile_dir}",
                "--no-first-run",
                "--no-default-browser-check",
                url,
            ]
            launcher = subprocess.Popen if popen_factory is None else popen_factory
            proc = launcher(cmd)
            with self._auth_lock:
                self._active_browser_process = proc
                self._active_cancel_event = wait_event

            outcome = self._wait_for_browser_process(proc, wait_event, timeout_seconds)
        except BrowserRuntimeMissingError:
            raise
        except Exception as exc:  # noqa: BLE001
            return self._handle_auth_exception(exc, p_kind, profile_dir)
        else:
            if outcome == "cancelled":
                return ProviderConnectionStatus(
                    provider=p_kind,
                    status="cancelled",
                    message=f"Authentication for {self._display_name(p_kind)} cancelled by user.",
                    profile_dir=profile_dir,
                )
            if outcome == "expired":
                return ProviderConnectionStatus(
                    provider=p_kind,
                    status="expired",
                    message=f"Authentication for {self._display_name(p_kind)} timed out.",
                    profile_dir=profile_dir,
                )
            status = ProviderConnectionStatus(
                provider=p_kind,
                status="connected",
                message=f"Completed browser sign-in for {self._display_name(p_kind)}.",
                profile_dir=profile_dir,
            )
            with self._auth_lock:
                self._connected_providers[p_kind] = status
            return status
        finally:
            self._terminate_process(proc)
            self.clean_stale_locks(profile_dir)
            self._release_auth_slot()

    @staticmethod
    def _handle_missing_runtime(browsers_dir: Path) -> ProviderConnectionStatus:
        raise BrowserRuntimeMissingError(browsers_dir=browsers_dir)

    @staticmethod
    def _wait_for_browser_process(
        proc: Any,  # noqa: ANN401
        wait_event: threading.Event,
        timeout_seconds: float,
    ) -> str:
        deadline = time.monotonic() + max(timeout_seconds, 0.0)
        while proc.poll() is None:
            if wait_event.is_set():
                return "cancelled"
            if time.monotonic() >= deadline:
                return "expired"
            wait_event.wait(0.05)
        if wait_event.is_set():
            return "cancelled"
        return "connected"

    def test_imap_connection(  # noqa: PLR0913
        self,
        host: str,
        username: str,
        password: str,
        *,
        port: int = 993,
        ssl: bool = True,
        timeout_seconds: float = 10.0,
        client_factory: Callable[..., Any] | None = None,
    ) -> ProviderConnectionStatus:
        """Test IMAP connection without persisting plaintext credentials to config.json."""
        preset_key = host.strip().lower()
        resolved_host = IMAP_PRESET_HOSTS.get(preset_key, host.strip())

        try:
            if client_factory is not None:
                client = client_factory(resolved_host, port, timeout=timeout_seconds)
            elif ssl:
                client = imaplib.IMAP4_SSL(resolved_host, port, timeout=timeout_seconds)
            else:
                client = imaplib.IMAP4(resolved_host, port, timeout=timeout_seconds)

            client.login(username, password)
            with contextlib.suppress(Exception):
                client.logout()
        except Exception as exc:  # noqa: BLE001
            err_text = str(exc)
            if password:
                err_text = err_text.replace(password, "***")
            err_text = sanitize_pii(err_text)
            return ProviderConnectionStatus(
                provider=ProviderKind.IMAP,
                status="failed",
                message=f"IMAP authentication failed for {resolved_host}:{port} - {err_text}",
            )
        else:
            status = ProviderConnectionStatus(
                provider=ProviderKind.IMAP,
                status="connected",
                message=f"IMAP connection verified for {resolved_host}:{port} ({username}).",
            )
            with self._auth_lock:
                self._connected_providers[ProviderKind.IMAP] = status
            return status

    def disconnect_provider(self, provider: ProviderKind | str) -> ProviderConnectionStatus:
        """Disconnect provider and remove saved profile session artifacts."""
        p_kind = normalize_provider(provider)
        with self._auth_lock:
            self._connected_providers.pop(p_kind, None)

        profile_dir = self.get_profile_dir(p_kind)
        if profile_dir.is_dir():
            for artifact in _SESSION_ARTIFACT_NAMES:
                candidate = profile_dir / artifact
                if candidate.is_file():
                    with contextlib.suppress(OSError):
                        candidate.unlink(missing_ok=True)
            self.clean_stale_locks(profile_dir)

        return ProviderConnectionStatus(
            provider=p_kind,
            status="disconnected",
            message=f"{self._display_name(p_kind)} disconnected.",
            profile_dir=profile_dir,
        )


def _safe_update_controls(*controls: Any) -> None:  # noqa: ANN401
    for ctrl in controls:
        with contextlib.suppress(RuntimeError, AttributeError):
            if getattr(ctrl, "page", None) is not None:
                ctrl.update()


def _invoke_interactive_signin(
    mgr: AuthSessionManager, p_kind: ProviderKind
) -> ProviderConnectionStatus:
    if isinstance(mgr, AuthSessionManager):
        return mgr.launch_system_browser_signin(p_kind)
    return mgr.authenticate_browser_provider(p_kind)


def _execute_signin_flow(  # noqa: PLR0913
    mgr: AuthSessionManager,
    p_kind: ProviderKind,
    sign_in_btn: ft.FilledButton,
    progress_bar: ft.ProgressBar,
    status_label: ft.Text,
    on_success: Callable[[], None] | None,
    on_cancel: Callable[[], None] | None,
    coordinator: Any = None,  # noqa: ANN401
    page: Any = None,  # noqa: ANN401
) -> None:
    if getattr(sign_in_btn, "disabled", False):
        return
    sign_in_btn.disabled = True
    progress_bar.value = None
    progress_bar.visible = True
    status_label.value = "Launching browser login..."
    _safe_update_controls(sign_in_btn, progress_bar, status_label)

    def _on_complete(status: ProviderConnectionStatus) -> None:
        sign_in_btn.disabled = False
        progress_bar.value = 0.0
        progress_bar.visible = False
        status_label.value = status.message
        _safe_update_controls(sign_in_btn, progress_bar, status_label)
        if status.is_connected and on_success is not None:
            on_success()
        elif not status.is_connected and on_cancel is not None:
            on_cancel()

    def _on_error(exc: BaseException) -> None:
        sign_in_btn.disabled = False
        progress_bar.value = 0.0
        progress_bar.visible = False
        status_label.value = f"Sign-in error: {sanitize_pii(str(exc))}"
        _safe_update_controls(sign_in_btn, progress_bar, status_label)
        if on_cancel is not None:
            on_cancel()

    if coordinator is not None and hasattr(coordinator, "run_background_task"):
        target_page = page if page is not None else getattr(sign_in_btn, "page", None)
        coordinator.run_background_task(
            lambda: _invoke_interactive_signin(mgr, p_kind),
            page=target_page,
            on_complete=_on_complete,
            on_error=_on_error,
        )
        return

    try:
        status = _invoke_interactive_signin(mgr, p_kind)
    except Exception as exc:  # noqa: BLE001
        _on_error(exc)
        return
    _on_complete(status)


def build_inline_signin_card(  # noqa: PLR0913
    provider: ProviderKind | str,
    on_success: Callable[[], None] | None = None,
    on_cancel: Callable[[], None] | None = None,
    auth_manager: AuthSessionManager | None = None,
    coordinator: Any = None,  # noqa: ANN401
    page: Any = None,  # noqa: ANN401
) -> ft.Card:
    """Build an inline JIT sign-in prompt card with 1-click headed authentication."""
    p_kind = normalize_provider(provider)
    mgr = auth_manager or AuthSessionManager()
    display_name = PROVIDER_DISPLAY_NAMES.get(p_kind, p_kind.value.capitalize())

    prompt_text = ft.Text(
        f"Sign in to {display_name} to continue",
        size=14,
        weight=ft.FontWeight.W_600,
    )
    progress_bar = ft.ProgressBar(value=0.0, visible=False)
    status_label = ft.Text("", size=12, color=ft.Colors.ON_SURFACE_VARIANT)

    sign_in_btn = ft.FilledButton(
        "Sign In",
        icon=ft.Icons.LOGIN,
        tooltip=f"Sign in to {display_name}",
        on_click=lambda _e: _execute_signin_flow(
            mgr,
            p_kind,
            sign_in_btn,
            progress_bar,
            status_label,
            on_success,
            on_cancel,
            coordinator=coordinator,
            page=page,
        ),
    )

    helper_msg = (
        f"Connect your {display_name} account via interactive login without developer API keys."
    )

    return ft.Card(
        content=ft.Container(
            content=ft.Column(
                controls=[
                    ft.Row(
                        controls=[
                            ft.Icon(ft.Icons.LOCK_OUTLINE, size=20, color=ft.Colors.PRIMARY),
                            prompt_text,
                        ],
                        spacing=8,
                    ),
                    ft.Text(
                        helper_msg,
                        size=12,
                        color=ft.Colors.ON_SURFACE_VARIANT,
                    ),
                    progress_bar,
                    status_label,
                    ft.Row(
                        controls=[sign_in_btn],
                        wrap=True,
                        spacing=8,
                    ),
                ],
                spacing=8,
            ),
            padding=12,
            border_radius=8,
        ),
    )

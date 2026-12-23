"""Daily GitHub Releases update checker with SHA-256 verification."""

from __future__ import annotations

import hashlib
import json
import re
import time
from contextlib import suppress
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from notebookbridge.adapters.atomic_json_state import atomic_replace_with_retry

if TYPE_CHECKING:
    from collections.abc import Callable

SECONDS_PER_DAY = 86_400.0
HTTP_OK = 200
HTTP_FORBIDDEN = 403
_SEMVER_RE = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:[-+].*)?$")


class UpdateVerificationError(RuntimeError):
    """Raised when an installer fails SHA-256 verification or is unverified."""


@dataclass(frozen=True)
class HttpResponse:
    """Minimal HTTP response contract for injectable update checker clients."""

    status_code: int
    body: bytes


class HttpClientProtocol(Protocol):
    """Minimal HTTP client protocol supporting GET requests."""

    def get(self, url: str) -> HttpResponse: ...


@dataclass(frozen=True)
class UpdateCheckResult:
    """Result of a daily update check."""

    status: str  # "update_available" | "up_to_date" | "rate_limited" | "error"
    current_version: str
    available_version: str | None = None
    download_url: str | None = None
    expected_sha256: str | None = None
    checked_at: float = 0.0
    message: str = ""


def _parse_semver(version: str) -> tuple[int, int, int] | None:
    match = _SEMVER_RE.match(version.strip())
    if not match:
        return None
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)))


def _normalize_version(version: str) -> str:
    return version.strip().lstrip("v")


class DailyUpdateChecker:
    """Checks GitHub Releases at most once per 24h and verifies installer SHA-256."""

    def __init__(
        self,
        *,
        current_version: str,
        state_path: Path,
        http_client: HttpClientProtocol,
        clock: Callable[[], float] = time.time,
        repo: str = "markmaxey/notebookbridge",
    ) -> None:
        self.current_version = _normalize_version(current_version)
        self.state_path = Path(state_path)
        self.http_client = http_client
        self.clock = clock
        self.repo = repo
        self._verified_paths: set[Path] = set()

    def _release_api_url(self) -> str:
        return f"https://api.github.com/repos/{self.repo}/releases/latest"

    def _load_state(self) -> dict[str, object]:
        if not self.state_path.exists():
            return {}
        try:
            raw = self.state_path.read_text(encoding="utf-8")
            parsed = json.loads(raw)
        except (OSError, json.JSONDecodeError, UnicodeDecodeError):
            return {}
        return parsed if isinstance(parsed, dict) else {}

    def _save_state(self, state: dict[str, object]) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.state_path.with_suffix(self.state_path.suffix + ".tmp")
        try:
            tmp_path.write_text(
                json.dumps(state, indent=2, sort_keys=True, ensure_ascii=True),
                encoding="utf-8",
            )
            atomic_replace_with_retry(tmp_path, self.state_path)
        finally:
            if tmp_path.exists():
                with suppress(OSError):
                    tmp_path.unlink()

    def _interpret_release_response(  # noqa: PLR0911
        self,
        response: HttpResponse,
        now: float,
    ) -> UpdateCheckResult:
        if response.status_code == HTTP_FORBIDDEN:
            return UpdateCheckResult(
                status="rate_limited",
                current_version=self.current_version,
                checked_at=now,
                message="GitHub Releases API rate limit reached (HTTP 403).",
            )
        if response.status_code != HTTP_OK:
            return UpdateCheckResult(
                status="error",
                current_version=self.current_version,
                checked_at=now,
                message=f"Unexpected HTTP status {response.status_code}.",
            )
        try:
            payload = json.loads(response.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return UpdateCheckResult(
                status="error",
                current_version=self.current_version,
                checked_at=now,
                message="Invalid JSON in GitHub Releases response.",
            )
        if not isinstance(payload, dict):
            return UpdateCheckResult(
                status="error",
                current_version=self.current_version,
                checked_at=now,
                message="Unexpected release payload structure.",
            )
        tag = str(payload.get("tag_name") or "")
        latest_tuple = _parse_semver(tag)
        current_tuple = _parse_semver(self.current_version)
        if latest_tuple is None or current_tuple is None:
            return UpdateCheckResult(
                status="error",
                current_version=self.current_version,
                checked_at=now,
                message=f"Unparseable release tag: {tag!r}.",
            )
        if latest_tuple <= current_tuple:
            return UpdateCheckResult(
                status="up_to_date",
                current_version=self.current_version,
                checked_at=now,
                message=f"Already up to date ({self.current_version}).",
            )
        download_url: str | None = None
        assets = payload.get("assets")
        if isinstance(assets, list):
            for asset in assets:
                if (
                    isinstance(asset, dict)
                    and str(asset.get("name", "")).endswith(".msi")
                    and isinstance(asset.get("browser_download_url"), str)
                ):
                    download_url = str(asset["browser_download_url"])
                    break
        normalized_latest = _normalize_version(tag)
        return UpdateCheckResult(
            status="update_available",
            current_version=self.current_version,
            available_version=normalized_latest,
            download_url=download_url,
            checked_at=now,
            message=f"Update {normalized_latest} is available.",
        )

    def check_for_updates(self) -> UpdateCheckResult:
        """Query GitHub Releases once per 24h using cached update_state.json."""
        now = float(self.clock())
        cached = self._load_state()
        last_checked = cached.get("checked_at")
        if (
            isinstance(last_checked, int | float)
            and (now - float(last_checked)) < SECONDS_PER_DAY
            and isinstance(cached.get("status"), str)
        ):
            avail = cached.get("available_version")
            dl_url = cached.get("download_url")
            sha = cached.get("expected_sha256")
            return UpdateCheckResult(
                status=str(cached["status"]),
                current_version=self.current_version,
                available_version=str(avail) if isinstance(avail, str) else None,
                download_url=str(dl_url) if isinstance(dl_url, str) else None,
                expected_sha256=str(sha) if isinstance(sha, str) else None,
                checked_at=float(last_checked),
                message=str(cached.get("message") or ""),
            )

        try:
            response = self.http_client.get(self._release_api_url())
        except OSError as exc:
            return self._record_result(
                UpdateCheckResult(
                    status="error",
                    current_version=self.current_version,
                    checked_at=now,
                    message=f"Network error checking updates: {exc}",
                )
            )
        return self._record_result(self._interpret_release_response(response, now))

    def _record_result(self, result: UpdateCheckResult) -> UpdateCheckResult:
        self._save_state(
            {
                "status": result.status,
                "current_version": result.current_version,
                "available_version": result.available_version,
                "download_url": result.download_url,
                "expected_sha256": result.expected_sha256,
                "checked_at": result.checked_at,
                "message": result.message,
            }
        )
        return result

    def download_and_verify(
        self,
        download_url: str,
        expected_sha256: str,
        dest_path: Path,
    ) -> Path:
        """Download release artifact and verify SHA-256; delete file on mismatch."""
        target = Path(dest_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        expected = expected_sha256.strip().lower()
        response = self.http_client.get(download_url)
        if response.status_code != HTTP_OK:
            msg = f"Failed to download update (HTTP {response.status_code})."
            raise UpdateVerificationError(msg)
        actual = hashlib.sha256(response.body).hexdigest().lower()
        if actual != expected:
            with suppress(OSError):
                target.unlink()
            msg = f"SHA-256 mismatch for downloaded update: expected {expected}, got {actual}."
            raise UpdateVerificationError(msg)
        target.write_bytes(response.body)
        resolved = target.resolve()
        self._verified_paths.add(resolved)
        return target

    def build_windows_upgrade_command(
        self,
        artifact_path: Path,
        *,
        verified_paths: set[Path] | None = None,
    ) -> list[str]:
        """Return msiexec /passive command tokens only for a SHA-256-verified installer."""
        target = Path(artifact_path)
        allowed = verified_paths if verified_paths is not None else self._verified_paths
        if target.resolve() not in {p.resolve() for p in allowed}:
            msg = f"Refusing to construct upgrade command for unverified artifact: {target}"
            raise UpdateVerificationError(msg)
        return ["msiexec", "/i", str(target), "/passive"]

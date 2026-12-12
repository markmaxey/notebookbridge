"""Pre-flight system health and PII validation service."""

import contextlib
import json
import shutil
import sqlite3
from dataclasses import dataclass, field
from http import HTTPStatus
from pathlib import Path
from typing import Any

import httpx

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import EMAIL_REGEX, GatedRegistrationProfile


def _extract_cookies_from_json(user_data_dir: Path) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for json_name in ("storage_state.json", "cookies.json"):
        json_path = user_data_dir / json_name
        if json_path.is_file():
            with contextlib.suppress(Exception):
                data = json.loads(json_path.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    cookie_list = data.get("cookies", [])
                elif isinstance(data, list):
                    cookie_list = data
                else:
                    cookie_list = []

                if isinstance(cookie_list, list):
                    for c in cookie_list:
                        if isinstance(c, dict) and "name" in c and "value" in c:
                            cookies[str(c["name"])] = str(c["value"])
    return cookies


def _extract_cookies_from_sqlite(user_data_dir: Path) -> dict[str, str]:
    cookies: dict[str, str] = {}
    for db_rel_path in (
        Path("Cookies"),
        Path("Default") / "Cookies",
        Path("Default") / "Network" / "Cookies",
    ):
        db_path = user_data_dir / db_rel_path
        if db_path.is_file():
            with contextlib.suppress(Exception):
                conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
                cursor = conn.cursor()
                cursor.execute("SELECT name, value FROM cookies WHERE host_key LIKE '%google%'")
                for row in cursor.fetchall():
                    if row[0] and row[1]:
                        cookies[str(row[0])] = str(row[1])
                conn.close()
    return cookies


def _extract_cookies(user_data_dir: Path) -> dict[str, str]:
    if not user_data_dir.is_dir():
        return {}
    cookies = _extract_cookies_from_json(user_data_dir)
    cookies.update(_extract_cookies_from_sqlite(user_data_dir))
    return cookies


@dataclass(frozen=True)
class ValidationResult:
    """Immutable result of pre-flight system health and PII profile validation."""

    is_valid: bool
    errors: tuple[str, ...] = field(default_factory=tuple)
    warnings: tuple[str, ...] = field(default_factory=tuple)
    metrics: dict[str, Any] = field(default_factory=dict)

    @property
    def success(self) -> bool:
        """Alias for is_valid to indicate validation success status."""
        return self.is_valid


class PreflightValidator:
    """Validates local environment health (disk space, environment readiness) and PII profiles."""

    def __init__(self, min_disk_gb: float = 1.0) -> None:
        if min_disk_gb <= 0:
            msg = f"min_disk_gb must be greater than 0, got {min_disk_gb}"
            raise ValidationError(msg)
        self.min_disk_gb = min_disk_gb

    def validate_profile(self, profile: GatedRegistrationProfile) -> ValidationResult:
        """Validate user registration profile PII data format and constraints.

        Args:
            profile: The GatedRegistrationProfile instance to check.

        Returns:
            ValidationResult indicating whether the profile PII is valid.
        """
        errors: list[str] = []
        warnings: list[str] = []

        if not profile.name or not profile.name.strip():
            errors.append("Profile name cannot be empty.")

        if not profile.primary_email or not EMAIL_REGEX.match(profile.primary_email):
            errors.append(f"Invalid primary email format: {profile.primary_email!r}")

        if profile.secondary_email and not EMAIL_REGEX.match(profile.secondary_email):
            errors.append(f"Invalid secondary email format: {profile.secondary_email!r}")

        is_valid = len(errors) == 0
        metrics = {
            "name": profile.name,
            "primary_email": profile.primary_email,
            "secondary_email": profile.secondary_email,
        }
        return ValidationResult(
            is_valid=is_valid,
            errors=tuple(errors),
            warnings=tuple(warnings),
            metrics=metrics,
        )

    def check_environment_health(
        self,
        path: str | Path = ".",
        min_disk_gb: float | None = None,
    ) -> ValidationResult:
        """Check system environment health including available free disk space.

        Args:
            path: File system path to query for disk space. Defaults to current directory.
            min_disk_gb: Optional override for minimum free disk space in GB.

        Returns:
            ValidationResult containing health status and disk metrics.
        """
        threshold = min_disk_gb if min_disk_gb is not None else self.min_disk_gb
        if threshold <= 0:
            msg = f"min_disk_gb must be greater than 0, got {threshold}"
            raise ValidationError(msg)

        errors: list[str] = []
        warnings: list[str] = []

        target_path = Path(path).resolve()
        try:
            usage = shutil.disk_usage(target_path)
            free_gb = usage.free / (1024**3)
            total_gb = usage.total / (1024**3)
        except OSError as exc:
            errors.append(f"Failed to inspect disk usage for path {target_path}: {exc}")
            return ValidationResult(
                is_valid=False,
                errors=tuple(errors),
                warnings=tuple(warnings),
            )

        metrics = {
            "free_disk_gb": round(free_gb, 3),
            "total_disk_gb": round(total_gb, 3),
            "min_disk_gb": threshold,
            "path": str(target_path),
        }

        if free_gb < threshold:
            errors.append(
                f"Disk space is below minimum threshold: {free_gb:.2f} GB free, "
                f"{threshold:.2f} GB required."
            )

        is_valid = len(errors) == 0
        return ValidationResult(
            is_valid=is_valid,
            errors=tuple(errors),
            warnings=tuple(warnings),
            metrics=metrics,
        )

    def validate_all(
        self,
        profile: GatedRegistrationProfile | None = None,
        path: str | Path = ".",
        min_disk_gb: float | None = None,
    ) -> ValidationResult:
        """Perform comprehensive validation including health checks and profile validation.

        Args:
            profile: Optional registration profile to validate.
            path: Target directory path for disk health check.
            min_disk_gb: Optional disk space threshold.

        Returns:
            Combined ValidationResult.
        """
        errors: list[str] = []
        warnings: list[str] = []
        metrics: dict[str, Any] = {}

        health_res = self.check_environment_health(path=path, min_disk_gb=min_disk_gb)
        errors.extend(health_res.errors)
        warnings.extend(health_res.warnings)
        metrics.update(health_res.metrics)

        if profile is not None:
            profile_res = self.validate_profile(profile)
            errors.extend(profile_res.errors)
            warnings.extend(profile_res.warnings)
            metrics["profile"] = profile_res.metrics

        return ValidationResult(
            is_valid=len(errors) == 0,
            errors=tuple(errors),
            warnings=tuple(warnings),
            metrics=metrics,
        )

    def check_google_session(
        self,
        user_data_dir: str | Path = "~/.config/notebooklm/playwright",
        timeout: float = 0.5,
    ) -> bool:
        """Perform fast HTTP preflight check (<500ms) for Google NotebookLM session validity.

        Args:
            user_data_dir: Path to persistent Chromium profile directory containing session cookies.
            timeout: Maximum timeout in seconds for HTTP preflight check (default: 0.5s).

        Returns:
            bool: True if Google NotebookLM session is authenticated (HTTP 200),
                  False if session is expired, redirected (302/301), or unavailable.
        """
        user_path = Path(user_data_dir).expanduser()
        cookies = _extract_cookies(user_path)

        try:
            with httpx.Client(timeout=timeout, follow_redirects=False) as client:
                response = client.get("https://notebooklm.google.com", cookies=cookies)
                if response.status_code in (
                    HTTPStatus.MOVED_PERMANENTLY,
                    HTTPStatus.FOUND,
                    HTTPStatus.SEE_OTHER,
                    HTTPStatus.TEMPORARY_REDIRECT,
                    HTTPStatus.PERMANENT_REDIRECT,
                ):
                    return False
                return response.status_code == HTTPStatus.OK
        except Exception:  # noqa: BLE001
            return False

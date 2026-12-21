"""Pre-flight system health and PII validation service."""

from __future__ import annotations

import contextlib
import json
import math
import shutil
import sqlite3
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from http import HTTPStatus
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

import httpx

from notebookbridge.adapters.playwright_gateway import resolve_default_playwright_profile_dir
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import EMAIL_REGEX, GatedRegistrationProfile


@dataclass(frozen=True)
class HealthCheckProbe:
    """Bounded preflight probe result."""

    probe_id: str
    name: str
    status: Literal["PASS", "WARN", "FAIL"]
    message: str
    latency_ms: float


@dataclass(frozen=True)
class SystemHealthReport:
    """Comprehensive system preflight health report."""

    probes: list[HealthCheckProbe]
    overall_status: Literal["PASS", "WARN", "FAIL"]
    passed: bool
    timestamp: str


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
                        if isinstance(c, dict):
                            name = c.get("name")
                            value = c.get("value")
                            if (
                                name is not None
                                and str(name).strip()
                                and value is not None
                                and str(value) != ""
                            ):
                                cookies[str(name)] = str(value)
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
            with (
                contextlib.suppress(Exception),
                contextlib.closing(
                    sqlite3.connect(f"{db_path.resolve().as_uri()}?mode=ro", uri=True)
                ) as conn,
            ):
                cursor = conn.cursor()
                cursor.execute("SELECT name, value FROM cookies WHERE host_key LIKE '%google%'")
                for row in cursor.fetchall():
                    if row[0] and row[1]:
                        cookies[str(row[0])] = str(row[1])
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
        if isinstance(min_disk_gb, bool) or not math.isfinite(min_disk_gb) or min_disk_gb <= 0:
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
        if isinstance(threshold, bool) or not math.isfinite(threshold) or threshold <= 0:
            msg = f"min_disk_gb must be greater than 0, got {threshold}"
            raise ValidationError(msg)

        errors: list[str] = []
        warnings: list[str] = []

        try:
            target_path = Path(path).resolve()
        except (OSError, ValueError) as exc:
            errors.append(f"Invalid path for disk health check {path!r}: {exc}")
            return ValidationResult(
                is_valid=False,
                errors=tuple(errors),
                warnings=tuple(warnings),
            )
        probe_path = target_path
        while not probe_path.exists() and probe_path.parent != probe_path:
            probe_path = probe_path.parent
        try:
            usage = shutil.disk_usage(probe_path)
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

    def check_session_health(
        self,
        endpoint: str = "https://notebooklm.google.com",
        user_data_dir: str | Path | None = None,
        timeout: float = 0.5,
    ) -> ValidationResult:
        """Perform fast HTTP session health preflight check with latency and redirect metrics."""
        if isinstance(timeout, bool) or not math.isfinite(timeout) or timeout <= 0:
            msg = f"timeout must be a positive finite number, got {timeout!r}"
            raise ValidationError(msg)
        user_path = (
            resolve_default_playwright_profile_dir()
            if user_data_dir is None
            else Path(user_data_dir).expanduser()
        )
        cookies = _extract_cookies(user_path)
        warnings: list[str] = []
        if not cookies:
            warnings.append(f"No session cookies found under {user_path}.")

        redirect_codes = (
            HTTPStatus.MOVED_PERMANENTLY,
            HTTPStatus.FOUND,
            HTTPStatus.SEE_OTHER,
            HTTPStatus.TEMPORARY_REDIRECT,
            HTTPStatus.PERMANENT_REDIRECT,
        )
        start = time.perf_counter()
        try:
            with httpx.Client(timeout=timeout, follow_redirects=False) as client:
                response = client.get(endpoint, cookies=cookies)
        except Exception as exc:  # noqa: BLE001
            latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
            return ValidationResult(
                is_valid=False,
                errors=(f"Session health check failed for {endpoint}: {exc}",),
                warnings=tuple(warnings),
                metrics={
                    "endpoint": endpoint,
                    "user_data_dir": str(user_path),
                    "status_code": None,
                    "latency_ms": latency_ms,
                    "redirected": False,
                    "redirect_location": "",
                    "cookies_count": len(cookies),
                },
            )

        latency_ms = round((time.perf_counter() - start) * 1000.0, 2)
        redirected = response.status_code in redirect_codes
        redirect_location = str(response.headers.get("location", ""))
        errors: list[str] = []
        if redirected:
            errors.append(
                f"Session check redirected (HTTP {response.status_code}) to "
                f"{redirect_location or 'login'}."
            )
        elif response.status_code != HTTPStatus.OK:
            errors.append(f"Session check returned HTTP {response.status_code}.")

        is_valid = (not redirected) and (response.status_code == HTTPStatus.OK)
        return ValidationResult(
            is_valid=is_valid,
            errors=tuple(errors),
            warnings=tuple(warnings),
            metrics={
                "endpoint": endpoint,
                "user_data_dir": str(user_path),
                "status_code": int(response.status_code),
                "latency_ms": latency_ms,
                "redirected": redirected,
                "redirect_location": redirect_location,
                "cookies_count": len(cookies),
            },
        )

    def check_google_session(
        self,
        user_data_dir: str | Path | None = None,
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
        result = self.check_session_health(
            endpoint="https://notebooklm.google.com",
            user_data_dir=user_data_dir,
            timeout=timeout,
        )
        return result.is_valid

    def _probe_disk_space(self, workspace_dir: Path | str | None) -> HealthCheckProbe:
        start = time.perf_counter()
        target_ws = Path(workspace_dir).resolve() if workspace_dir else Path.cwd()
        probe_path = target_ws
        while not probe_path.exists() and probe_path.parent != probe_path:
            probe_path = probe_path.parent
        try:
            usage = shutil.disk_usage(probe_path)
            free_gb = usage.free / (1024**3)
            if free_gb >= self.min_disk_gb:
                disk_status: Literal["PASS", "WARN", "FAIL"] = "PASS"
                disk_msg = (
                    f"Available disk space: {free_gb:.2f} GB (minimum: {self.min_disk_gb:.1f} GB)"
                )
            else:
                disk_status = "FAIL"
                disk_msg = (
                    f"Insufficient disk space: {free_gb:.2f} GB free "
                    f"(minimum: {self.min_disk_gb:.1f} GB)"
                )
        except OSError as exc:
            disk_status = "FAIL"
            disk_msg = f"Failed to check disk usage at {target_ws}: {exc}"
        disk_lat = round((time.perf_counter() - start) * 1000.0, 2)
        return HealthCheckProbe(
            probe_id="disk_space",
            name="Disk Space",
            status=disk_status,
            message=disk_msg,
            latency_ms=disk_lat,
        )

    def _probe_writable_paths(
        self,
        workspace_dir: Path | str | None,
        state_dir: Path | str | None,
        downloads_dir: Path | str | None,
    ) -> HealthCheckProbe:
        start = time.perf_counter()
        paths_to_test = [
            Path(workspace_dir).resolve() if workspace_dir else Path.cwd() / "workspace",
            Path(state_dir).resolve() if state_dir else Path.cwd() / "state",
            Path(downloads_dir).resolve() if downloads_dir else Path.cwd() / "downloads",
        ]
        unwritable: list[str] = []
        created_dirs: set[Path] = set()
        for p in paths_to_test:
            missing_dirs: list[Path] = []
            current = p
            while not current.exists() and current != current.parent:
                missing_dirs.append(current)
                current = current.parent
            try:
                p.mkdir(parents=True, exist_ok=True)
                probe_file = p / f".probe_write_{uuid4().hex[:8]}"
                probe_file.write_text("probe", encoding="utf-8")
                probe_file.unlink(missing_ok=True)
            except Exception as exc:  # noqa: BLE001
                unwritable.append(f"{p.name} ({exc})")
            finally:
                created_dirs.update(d for d in missing_dirs if d.exists())

        for created_dir in sorted(created_dirs, key=lambda d: len(d.parts), reverse=True):
            with contextlib.suppress(OSError):
                created_dir.rmdir()

        if unwritable:
            write_status: Literal["PASS", "WARN", "FAIL"] = "FAIL"
            write_msg = f"Unwritable directories: {', '.join(unwritable)}"
        else:
            write_status = "PASS"
            write_msg = f"All {len(paths_to_test)} required storage directories are writable"
        write_lat = round((time.perf_counter() - start) * 1000.0, 2)
        return HealthCheckProbe(
            probe_id="writable_paths",
            name="Writable Paths",
            status=write_status,
            message=write_msg,
            latency_ms=write_lat,
        )

    def _probe_playwright_profile(self, user_data_dir: Path | str | None) -> HealthCheckProbe:
        start = time.perf_counter()
        effective_profile_dir = (
            Path(user_data_dir).expanduser().resolve()
            if user_data_dir is not None
            else resolve_default_playwright_profile_dir()
        )
        if effective_profile_dir.is_dir():
            pw_status: Literal["PASS", "WARN", "FAIL"] = "PASS"
            pw_msg = f"Playwright profile directory found at {effective_profile_dir}"
        else:
            try:
                effective_profile_dir.mkdir(parents=True, exist_ok=True)
                pw_status = "PASS"
                pw_msg = f"Playwright profile initialized at {effective_profile_dir}"
            except Exception as exc:  # noqa: BLE001
                pw_status = "WARN"
                pw_msg = f"Playwright profile directory not initialized: {exc}"
        pw_lat = round((time.perf_counter() - start) * 1000.0, 2)
        return HealthCheckProbe(
            probe_id="playwright_profile",
            name="Playwright Profile",
            status=pw_status,
            message=pw_msg,
            latency_ms=pw_lat,
        )

    def _probe_session_health(
        self, user_data_dir: Path | str | None, timeout: float
    ) -> HealthCheckProbe:
        start = time.perf_counter()
        effective_profile_dir = (
            Path(user_data_dir).expanduser().resolve()
            if user_data_dir is not None
            else resolve_default_playwright_profile_dir()
        )
        session_res = self.check_session_health(
            endpoint="https://notebooklm.google.com",
            user_data_dir=effective_profile_dir,
            timeout=timeout,
        )
        if session_res.is_valid:
            sess_status: Literal["PASS", "WARN", "FAIL"] = "PASS"
            sess_msg = "Google NotebookLM authenticated session active"
        elif any("No session cookies" in w for w in session_res.warnings):
            sess_status = "WARN"
            sess_msg = "No Google NotebookLM session cookies found; sign-in recommended"
        elif session_res.metrics.get("redirected"):
            sess_status = "WARN"
            loc = session_res.metrics.get("redirect_location") or "login"
            sess_msg = f"Session redirected to {loc}"
        else:
            sess_status = "WARN" if not session_res.errors else "FAIL"
            errs = "; ".join(session_res.errors) if session_res.errors else "Unknown session error"
            sess_msg = f"Session check failed: {errs}"
        sess_lat = round((time.perf_counter() - start) * 1000.0, 2)
        return HealthCheckProbe(
            probe_id="session_health",
            name="Session Health",
            status=sess_status,
            message=sess_msg,
            latency_ms=sess_lat,
        )

    def _probe_tesseract_ocr(self) -> HealthCheckProbe:
        start = time.perf_counter()
        tess_bin = shutil.which("tesseract")
        if tess_bin:
            tess_status: Literal["PASS", "WARN", "FAIL"] = "PASS"
            tess_msg = f"Tesseract OCR binary found: {tess_bin}"
        else:
            tess_status = "WARN"  # Missing Tesseract is WARN, never FAIL
            tess_msg = "Tesseract OCR binary not found on PATH (optional for image extraction)"
        tess_lat = round((time.perf_counter() - start) * 1000.0, 2)
        return HealthCheckProbe(
            probe_id="tesseract_ocr",
            name="Tesseract OCR",
            status=tess_status,
            message=tess_msg,
            latency_ms=tess_lat,
        )

    def _probe_network(self, timeout: float) -> HealthCheckProbe:
        start = time.perf_counter()
        try:
            with httpx.Client(timeout=timeout, follow_redirects=True) as client:
                net_resp = client.get("https://notebooklm.google.com")
                if net_resp.status_code < HTTPStatus.INTERNAL_SERVER_ERROR:
                    net_status: Literal["PASS", "WARN", "FAIL"] = "PASS"
                    net_msg = f"NotebookLM service reachable (HTTP {net_resp.status_code})"
                else:
                    net_status = "FAIL"
                    net_msg = f"NotebookLM returned server error HTTP {net_resp.status_code}"
        except Exception as exc:  # noqa: BLE001
            net_status = "FAIL"
            net_msg = f"Network connectivity failed to https://notebooklm.google.com: {exc}"
        net_lat = round((time.perf_counter() - start) * 1000.0, 2)
        return HealthCheckProbe(
            probe_id="network",
            name="Network Connectivity",
            status=net_status,
            message=net_msg,
            latency_ms=net_lat,
        )

    def run_health_check(
        self,
        workspace_dir: Path | str | None = None,
        state_dir: Path | str | None = None,
        downloads_dir: Path | str | None = None,
        user_data_dir: Path | str | None = None,
        network_timeout: float = 1.0,
    ) -> SystemHealthReport:
        """Execute 6 synchronous bounded health check probes."""
        effective_timeout = (
            1.0 if not math.isfinite(network_timeout) else min(max(network_timeout, 0.1), 1.0)
        )
        probes: list[HealthCheckProbe] = [
            self._probe_disk_space(workspace_dir),
            self._probe_writable_paths(workspace_dir, state_dir, downloads_dir),
            self._probe_playwright_profile(user_data_dir),
            self._probe_session_health(user_data_dir, effective_timeout),
            self._probe_tesseract_ocr(),
            self._probe_network(effective_timeout),
        ]

        if any(p.status == "FAIL" for p in probes):
            overall_status: Literal["PASS", "WARN", "FAIL"] = "FAIL"
            passed = False
        elif any(p.status == "WARN" for p in probes):
            overall_status = "WARN"
            passed = True
        else:
            overall_status = "PASS"
            passed = True

        return SystemHealthReport(
            probes=probes,
            overall_status=overall_status,
            passed=passed,
            timestamp=datetime.now(UTC).isoformat(),
        )

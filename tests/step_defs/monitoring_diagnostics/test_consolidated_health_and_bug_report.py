"""BDD step definitions for System Health Check and Non-gh GitHub Bug Reporting."""

from __future__ import annotations

import json
import os
import zipfile
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.cli.bug_reporter import GitHubBugReporter
from notebookbridge.services.validation import (
    HealthCheckProbe,
    PreflightValidator,
    SystemHealthReport,
)
from notebookbridge.utils.diagnostics import DiagnosticExporter

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/monitoring_diagnostics/consolidated_health_and_bug_report.feature"


@pytest.fixture
def health_bug_ctx() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE_FILE,
    "System Health Check validates disk, writable paths, Playwright, session, OCR, and network",
)
def test_system_health_check_probes() -> None:
    """Scenario 1: 6-probe bounded system health validation."""


@scenario(
    FEATURE_FILE,
    "Create a GitHub Bug Report generates diagnostics zip, copies report, reveals folder, "
    "and opens browser without gh",
)
def test_create_github_bug_report() -> None:
    """Scenario 2: PII-scrubbed, size-capped diagnostics and 1800-char bug report URL."""


@given("the application is running on Windows, macOS, or Linux")
def given_application_running(health_bug_ctx: dict[str, Any], tmp_path: Path) -> None:
    workspace_dir = tmp_path / "workspace"
    state_dir = tmp_path / "state"
    downloads_dir = tmp_path / "downloads"
    user_data_dir = tmp_path / "playwright_profile"

    for d in (workspace_dir, state_dir, downloads_dir, user_data_dir):
        d.mkdir(parents=True, exist_ok=True)

    validator = PreflightValidator()
    health_bug_ctx["validator"] = validator
    health_bug_ctx["workspace_dir"] = workspace_dir
    health_bug_ctx["state_dir"] = state_dir
    health_bug_ctx["downloads_dir"] = downloads_dir
    health_bug_ctx["user_data_dir"] = user_data_dir


@when("the user initiates System Health Check from Settings & Tools")
def when_user_initiates_health_check(health_bug_ctx: dict[str, Any]) -> None:
    validator: PreflightValidator = health_bug_ctx["validator"]
    report: SystemHealthReport = validator.run_health_check(
        workspace_dir=health_bug_ctx["workspace_dir"],
        state_dir=health_bug_ctx["state_dir"],
        downloads_dir=health_bug_ctx["downloads_dir"],
        user_data_dir=health_bug_ctx["user_data_dir"],
        network_timeout=1.0,
    )
    health_bug_ctx["report"] = report


@then(
    "bounded probes validate disk space, writable paths, Playwright profile, "
    "session health, Tesseract OCR, and network connectivity"
)
def then_verify_bounded_probes(health_bug_ctx: dict[str, Any]) -> None:
    report: SystemHealthReport = health_bug_ctx["report"]
    assert isinstance(report, SystemHealthReport)
    assert len(report.probes) == 6

    probe_map: dict[str, HealthCheckProbe] = {p.probe_id: p for p in report.probes}
    expected_ids = {
        "disk_space",
        "writable_paths",
        "playwright_profile",
        "session_health",
        "tesseract_ocr",
        "network",
    }
    assert set(probe_map.keys()) == expected_ids

    for p in report.probes:
        assert isinstance(p.latency_ms, int | float)
        assert p.latency_ms >= 0.0
        assert p.status in ("PASS", "WARN", "FAIL")

    # Missing Tesseract OCR must be WARN, never FAIL
    tess_probe = probe_map["tesseract_ocr"]
    assert tess_probe.status in ("PASS", "WARN")


@then("status indicators display pass, warning, or failure results with actionable guidance")
def then_verify_status_indicators(health_bug_ctx: dict[str, Any]) -> None:
    report: SystemHealthReport = health_bug_ctx["report"]
    assert report.overall_status in ("PASS", "WARN", "FAIL")
    assert isinstance(report.passed, bool)
    assert bool(report.timestamp)

    for probe in report.probes:
        assert len(probe.message.strip()) > 0
        assert probe.name


@given("diagnostic logs and configuration state exist")
def given_diagnostic_logs_and_state(health_bug_ctx: dict[str, Any], tmp_path: Path) -> None:
    log_dir = tmp_path / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "errors.log"

    user_home = os.environ.get("HOME", "/home/testuser")
    # Create 6000 lines (> 5000 lines cap and large enough body)
    lines = [
        f"2026-12-16 12:00:{i % 60:02d} ERROR [worker-{i % 4}] Failed connection for "
        f"user_leak_{i}@example.com token Bearer secret_token_xyz_{i} "
        f"at {user_home}/secret_project/source_{i}.py with api_key: secret_key_{i} "
        f"from IP 192.168.1.10{i % 10}\n"
        for i in range(6000)
    ]
    log_file.write_text("".join(lines), encoding="utf-8")

    health_bug_ctx["log_file"] = log_file
    health_bug_ctx["output_zip"] = tmp_path / "diagnostics-test.zip"
    health_bug_ctx["user_home"] = user_home

    # 50 KB traceback string
    tb_lines = ["Traceback (most recent call last):\n"]
    tb_lines.extend(
        f'  File "{user_home}/notebookbridge/pipeline_{i}.py", line {i}, in execute_step\n'
        f"    raise RuntimeError('Simulated deep crash in pipeline step {i}')\n"
        for i in range(500)
    )
    health_bug_ctx["traceback_str"] = "".join(tb_lines)
    assert len(health_bug_ctx["traceback_str"]) >= 50 * 1024


@when("the user clicks Create a GitHub Bug Report in Settings & Tools")
def when_user_clicks_create_bug_report(health_bug_ctx: dict[str, Any]) -> None:
    exporter = DiagnosticExporter()
    output_zip = exporter.export_bundle(
        output_zip_path=health_bug_ctx["output_zip"],
        log_file_path=health_bug_ctx["log_file"],
    )
    health_bug_ctx["exported_zip"] = output_zip

    reporter = GitHubBugReporter()
    error_msg = f"Crash in {health_bug_ctx['user_home']}/pipeline for alice@example.com"
    report_md = reporter.generate_report_markdown(
        error_message=error_msg,
        traceback_str=health_bug_ctx["traceback_str"],
        extra_context={
            "user_email": "alice@example.com",
            "secret_token": "Bearer token123",  # pragma: allowlist secret
        },
    )
    health_bug_ctx["report_md"] = report_md

    issue_url = reporter.build_github_issue_url(
        title="Bug: Pipeline Execution Failure",
        body=report_md,
    )
    health_bug_ctx["issue_url"] = issue_url


@then(
    "a PII-scrubbed size-capped diagnostics zip archive is generated and revealed "
    "in the system file manager"
)
def then_verify_diagnostics_zip(health_bug_ctx: dict[str, Any]) -> None:
    zip_path: Path = health_bug_ctx["exported_zip"]
    assert zip_path.exists()
    assert zipfile.is_zipfile(zip_path)

    with zipfile.ZipFile(zip_path, "r") as zf:
        namelist = zf.namelist()
        assert "system_info.json" in namelist
        assert "errors.log" in namelist

        sys_info = json.loads(zf.read("system_info.json").decode("utf-8"))
        assert sys_info["package"] == "notebookbridge"

        log_bytes = zf.read("errors.log")
        # Trailing 2 MB cap
        assert len(log_bytes) <= 2 * 1024 * 1024

        log_text = log_bytes.decode("utf-8", errors="replace")
        log_lines = log_text.splitlines()
        # Trailing 5,000 lines cap
        assert len(log_lines) <= 5000

        # PII scrubbed
        assert "@example.com" not in log_text
        assert "secret_token_xyz" not in log_text
        assert "secret_key_" not in log_text
        assert "192.168.1." not in log_text
        user_home: str = health_bug_ctx["user_home"]
        assert user_home not in log_text


@then("sanitized markdown diagnostics are copied to the clipboard")
def then_verify_sanitized_markdown(health_bug_ctx: dict[str, Any]) -> None:
    report_md: str = health_bug_ctx["report_md"]
    user_home: str = health_bug_ctx["user_home"]
    assert user_home not in report_md
    assert "alice@example.com" not in report_md
    assert "Bearer token123" not in report_md


@then(
    "a pre-populated GitHub issue URL opens in the default web browser "
    "without requiring the gh command-line tool"
)
def then_verify_issue_url_capped(health_bug_ctx: dict[str, Any]) -> None:
    issue_url: str = health_bug_ctx["issue_url"]
    assert issue_url.startswith("https://github.com/markmaxey/notebookbridge/issues/new?")
    assert len(issue_url) <= 1800
    assert GitHubBugReporter.MAX_ISSUE_URL_CHARS == 1800

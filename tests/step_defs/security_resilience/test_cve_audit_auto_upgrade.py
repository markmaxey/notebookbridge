"""Step definitions for Feature 22.1: Automated Dependency CVE Audit & Auto-Upgrade Build Step."""

from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.services.cve_audit_service import CVEAuditResult, CVEAuditService

scenarios("../../features/security_resilience/cve_audit_auto_upgrade.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


# Given steps
@given("a dependency manifest with a mock CVE vulnerability")
def given_dependency_manifest_with_mock_cve(context: dict[str, Any]) -> None:
    context["mock_vulns"] = [
        {
            "name": "insecure-pkg",
            "version": "1.0.0",
            "id": "CVE-2026-9999",
            "fix_versions": ["1.0.1"],
        }
    ]
    context["breaking"] = False


@given("a dependency whose auto-upgrade causes breaking API or test failure")
def given_dependency_with_breaking_upgrade(context: dict[str, Any]) -> None:
    context["mock_vulns"] = [
        {
            "name": "breaking-pkg",
            "version": "2.0.0",
            "id": "CVE-2026-8888",
            "fix_versions": ["2.1.0"],
        }
    ]
    context["breaking"] = True


# When steps
@when("the build script executes automated CVE audit and remediation")
def when_executes_cve_audit_remediation(context: dict[str, Any]) -> None:
    lock_upgraded_packages: list[str] = []

    def mock_lock_upgrader(pkg: str) -> bool:
        lock_upgraded_packages.append(pkg)
        return True

    def mock_quality_gate(_gate: str) -> bool:
        return not context.get("breaking", False)

    service = CVEAuditService(
        mock_vulnerabilities=context["mock_vulns"],
        quality_gate_runner=mock_quality_gate,
        lock_upgrader=mock_lock_upgrader,
    )

    context["lock_upgraded_packages"] = lock_upgraded_packages
    context["result"] = service.run_audit_and_remediation()


@when("the automated CVE remediation tool attempts to upgrade the dependency")
def when_attempts_to_upgrade_dependency(context: dict[str, Any]) -> None:
    lock_upgraded_packages: list[str] = []

    def mock_lock_upgrader(pkg: str) -> bool:
        lock_upgraded_packages.append(pkg)
        return True

    def mock_quality_gate(_gate: str) -> bool:
        return not context.get("breaking", False)

    service = CVEAuditService(
        mock_vulnerabilities=context["mock_vulns"],
        quality_gate_runner=mock_quality_gate,
        lock_upgrader=mock_lock_upgrader,
    )

    context["lock_upgraded_packages"] = lock_upgraded_packages
    context["result"] = service.run_audit_and_remediation()


# Then steps
@then("the vulnerable dependency lock entry is upgraded via uv lock")
def then_lock_entry_upgraded(context: dict[str, Any]) -> None:
    result: CVEAuditResult = context["result"]
    assert result.lock_updated is True
    assert "insecure-pkg" in result.upgraded_packages
    assert "insecure-pkg" in context["lock_upgraded_packages"]


@then("all quality gates pass successfully")
def then_quality_gates_pass(context: dict[str, Any]) -> None:
    result: CVEAuditResult = context["result"]
    assert result.quality_gates_passed is True
    assert result.build_halted is False


@then("the build engine catches the quality gate failure")
def then_catches_quality_gate_failure(context: dict[str, Any]) -> None:
    result: CVEAuditResult = context["result"]
    assert result.quality_gates_passed is False


@then("the build halts with a diagnostic remediation report")
def then_build_halts_with_diagnostic_report(context: dict[str, Any]) -> None:
    result: CVEAuditResult = context["result"]
    assert result.build_halted is True
    assert "CVE Audit & Remediation Failure" in result.diagnostic_report
    assert "breaking-pkg" in result.diagnostic_report

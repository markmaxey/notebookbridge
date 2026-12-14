"""BDD step definitions for AST Code Security Analysis & Remediation Engine."""

from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.services.ast_security_service import ASTSecurityService

scenarios("../../features/security_resilience/ast_security_analysis.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    """Test context storage."""
    return {}


@given(
    "a python source file containing an unsafe temporary file or permission pattern",
    target_fixture="context",
)
def given_unsafe_python_source() -> dict[str, Any]:
    code = """import os
import tempfile

def create_temp():
    temp_path = tempfile.mktemp()
    os.chmod(temp_path, 0o777)
    return temp_path
"""
    return {"code": code}


@when("the AST security analyzer runs with bandit and ruff S rules")
def when_analyzer_runs(context: dict[str, Any]) -> None:
    service = ASTSecurityService()
    report = service.analyze_code(context["code"], filename="sample.py")
    context["service"] = service
    context["report"] = report


@then("the security flaw is identified and flagged with AST line numbers")
def then_security_flaw_flagged(context: dict[str, Any]) -> None:
    report = context["report"]
    assert len(report.findings) >= 2
    for finding in report.findings:
        assert finding.line_number > 0
        assert finding.rule_id in ("S108", "S307", "S602")
        assert finding.severity in ("high", "medium")


@given("a codebase with fixable security warnings", target_fixture="context")
def given_codebase_with_fixable_warnings() -> dict[str, Any]:
    code = """import os
import tempfile
import subprocess

def run_task():
    t_file = tempfile.mktemp()
    os.chmod(t_file, 0o777)
    subprocess.run("ls -la", shell=True)
    return t_file
"""
    return {"code": code}


@when("the AST remediation engine runs in auto-fix mode")
def when_remediation_runs_autofix(context: dict[str, Any]) -> None:
    service = ASTSecurityService()
    repaired_code, new_report = service.auto_fix_code(context["code"], filename="fixable.py")
    context["service"] = service
    context["repaired_code"] = repaired_code
    context["report"] = new_report


@then("the fixable security warnings are automatically repaired")
def then_warnings_repaired(context: dict[str, Any]) -> None:
    repaired_code = context["repaired_code"]
    report = context["report"]
    assert "tempfile.mktemp()" not in repaired_code
    assert "0o777" not in repaired_code
    assert "shell=True" not in repaired_code
    assert "shell=False" in repaired_code
    assert report.repaired_count > 0


@then("the security audit passes with zero high-severity findings")
def then_audit_passes(context: dict[str, Any]) -> None:
    report = context["report"]
    assert not report.has_high_severity
    assert report.high_severity_count == 0

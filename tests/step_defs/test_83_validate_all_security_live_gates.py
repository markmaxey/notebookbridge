"""BDD step definitions for Feature 26.3: Real Security Gates & Unmocked Live Probes."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pytest_bdd import given, scenario, then, when

from notebookbridge.services.ast_security_service import ASTSecurityService
from notebookbridge.services.ci_security_gate import CISecurityGate
from notebookbridge.services.cve_audit_service import CVEAuditService

if TYPE_CHECKING:
    import pytest

FEATURE_FILE = "../features/83_validate_all_security_live_gates.feature"


@scenario(
    FEATURE_FILE,
    "Running validate_all.sh executes real pip-audit and bandit scans through CISecurityGate",
)
def test_validate_all_executes_real_pip_audit_and_bandit_scans() -> None:
    """Scenario 1: Real pip-audit + ASTSecurityService + bandit gates via CISecurityGate."""


@given(
    "CISecurityGate integrated with CVEAuditService "
    "and ASTSecurityService plus scripts/validate_all.sh",
    target_fixture="context",
)
def given_security_gate_and_validate_script(tmp_path: Path) -> dict[str, Any]:
    flawed_dir = tmp_path / "flawed_pkg"
    flawed_dir.mkdir(parents=True, exist_ok=True)
    flawed_file = flawed_dir / "unsafe_runner.py"
    flawed_file.write_text(
        'import subprocess\n\ndef run_bad() -> None:\n    subprocess.run("echo pwn", shell=True)\n',
        encoding="utf-8",
    )
    return {
        "gate": CISecurityGate(),
        "flawed_dir": flawed_dir,
        "validate_sh": Path("scripts/validate_all.sh"),
        "ci_yml": Path(".github/workflows/ci.yml"),
    }


@when(
    "executing CISecurityGate.run_project_security_scan against src/ "
    "and inspecting validate_all.sh Step 6"
)
def when_executing_security_scans_and_inspecting_scripts(
    context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate: CISecurityGate = context["gate"]
    flawed_dir: Path = context["flawed_dir"]

    # 1. Clean src/ scan using real ASTSecurityService, bandit, and pip-audit (warn-only if offline)
    context["clean_src_report"] = gate.run_project_security_scan(
        target_dir=Path("src"),
        offline_cve_warn_only=True,
    )

    # 2. Simulated CVE finding from CVEAuditService causes gate failure (exit_code == 1)
    monkeypatch.setattr(
        CVEAuditService,
        "audit_dependencies",
        lambda _self, **_kwargs: [
            {
                "name": "vulnerable-pkg",
                "version": "1.0.0",
                "id": "CVE-2026-9999",
                "fix_versions": ["1.0.1"],
            }
        ],
    )
    context["cve_fail_report"] = gate.run_project_security_scan(
        target_dir=Path("src"),
        run_ast_scan=False,
        run_bandit=False,
    )

    # 3. Strict CVEAuditService error reporting on subprocess failure & non-JSON failure
    monkeypatch.undo()

    def _raise_subprocess_error(*_args: Any, **_kwargs: Any) -> Any:
        err_msg = "network unreachable"
        raise subprocess.SubprocessError(err_msg)

    monkeypatch.setattr(subprocess, "run", _raise_subprocess_error)
    strict_err_service = CVEAuditService()
    context["strict_subprocess_vulns"] = strict_err_service.audit_dependencies(strict=True)
    context["nonstrict_subprocess_vulns"] = strict_err_service.audit_dependencies(strict=False)

    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *_args, **_kwargs: subprocess.CompletedProcess(
            args=["uv", "run", "pip-audit"],
            returncode=1,
            stdout="not-json",
            stderr="SSL error",
        ),
    )
    context["strict_json_vulns"] = strict_err_service.audit_dependencies(strict=True)

    # Restore real subprocess.run for bandit / AST scans
    monkeypatch.undo()

    # 4. Unsafe flaw in temp fixture triggers ASTSecurityService & bandit failure
    context["flawed_ast_bandit_report"] = gate.run_project_security_scan(
        target_dir=flawed_dir,
        run_cve_audit=False,
    )

    # 5. offline_cve_warn_only=True logs warning on AUDIT_EXECUTION_ERROR but still fails on flaws
    monkeypatch.setattr(
        CVEAuditService,
        "audit_dependencies",
        lambda _self, **_kwargs: [
            {
                "name": "pip-audit",
                "version": "0.0.0",
                "id": "AUDIT_EXECUTION_ERROR",
                "error": "offline DNS error",
            }
        ],
    )
    context["offline_warn_clean_report"] = gate.run_project_security_scan(
        target_dir=Path("src"),
        run_ast_scan=True,
        run_bandit=False,
        offline_cve_warn_only=True,
    )
    context["offline_strict_fail_report"] = gate.run_project_security_scan(
        target_dir=Path("src"),
        run_ast_scan=False,
        run_bandit=False,
        offline_cve_warn_only=False,
    )
    context["offline_warn_with_flaw_report"] = gate.run_project_security_scan(
        target_dir=flawed_dir,
        offline_cve_warn_only=True,
    )

    # 6. ASTSecurityService # nosec B108 suppression check
    ast_service = ASTSecurityService()
    context["nosec_suppressed_report"] = ast_service.analyze_code(
        'SAFE_PREFIX = "/tmp/"  # nosec B108\n',
        filename="suppressed.py",
    )
    context["nosec_unannotated_report"] = ast_service.analyze_code(
        'UNSAFE_PREFIX = "/tmp/cache"\n',
        filename="unannotated.py",
    )

    context["validate_sh_text"] = context["validate_sh"].read_text(encoding="utf-8")
    context["ci_yml_text"] = context["ci_yml"].read_text(encoding="utf-8")


@then(
    "real pip-audit and bandit evaluations should execute and return non-zero exit codes "
    "whenever un-remediated high vulnerabilities or AST flaws exist"
)
def then_real_security_evaluations_enforce_gates(context: dict[str, Any]) -> None:
    clean_src = context["clean_src_report"]
    assert clean_src.passed is True
    assert clean_src.exit_code == 0

    cve_fail = context["cve_fail_report"]
    assert cve_fail.passed is False
    assert cve_fail.exit_code == 1

    strict_sub = context["strict_subprocess_vulns"]
    assert len(strict_sub) == 1
    assert strict_sub[0]["id"] == "AUDIT_EXECUTION_ERROR"
    assert context["nonstrict_subprocess_vulns"] == []

    strict_json = context["strict_json_vulns"]
    assert len(strict_json) == 1
    assert strict_json[0]["id"] == "AUDIT_EXECUTION_ERROR"

    flawed_report = context["flawed_ast_bandit_report"]
    assert flawed_report.passed is False
    assert flawed_report.exit_code == 1
    cve_ids = {v["cve_id"] for v in flawed_report.vulnerabilities}
    assert "S602" in cve_ids
    assert "B602" in cve_ids

    offline_clean = context["offline_warn_clean_report"]
    assert offline_clean.passed is True
    assert offline_clean.exit_code == 0
    assert "AUDIT_EXECUTION_ERROR" in offline_clean.remediation_log

    offline_strict = context["offline_strict_fail_report"]
    assert offline_strict.passed is False
    assert offline_strict.exit_code == 1

    offline_flaw = context["offline_warn_with_flaw_report"]
    assert offline_flaw.passed is False
    assert offline_flaw.exit_code == 1

    assert len(context["nosec_suppressed_report"].findings) == 0
    assert len(context["nosec_unannotated_report"].findings) == 1

    validate_sh_text: str = context["validate_sh_text"]
    ci_yml_text: str = context["ci_yml_text"]
    assert "run_project_security_scan" in validate_sh_text
    assert "gate.evaluate_vulnerabilities()" not in validate_sh_text
    assert "run_project_security_scan" in ci_yml_text
    assert "gate.evaluate_vulnerabilities()" not in ci_yml_text
    assert "offline_cve_warn_only=False" in ci_yml_text

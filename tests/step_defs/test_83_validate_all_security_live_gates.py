"""BDD step definitions for Feature 26.3: Real Security Gates & Unmocked Live Probes."""

from __future__ import annotations

import ast
import importlib
import subprocess
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

import notebookbridge
from notebookbridge.services.ast_security_service import ASTSecurityService
from notebookbridge.services.ci_security_gate import CISecurityGate
from notebookbridge.services.cve_audit_service import CVEAuditService

FEATURE_FILE = "../features/83_validate_all_security_live_gates.feature"


@scenario(
    FEATURE_FILE,
    "Running validate_all.sh executes real pip-audit and bandit scans through CISecurityGate",
)
def test_validate_all_executes_real_pip_audit_and_bandit_scans() -> None:
    """Scenario 1: Real pip-audit + ASTSecurityService + bandit gates via CISecurityGate."""


@scenario(
    FEATURE_FILE,
    "Executing validate_all.sh --live runs unmocked Google NotebookLM canary probes "
    "without MagicMock",
)
def test_validate_all_live_runs_unmocked_canary_probes() -> None:
    """Scenario 2: Unmocked PlaywrightNotebookLMGateway live probes fail closed when unauth."""


@scenario(
    FEATURE_FILE,
    "Executing validate_all.sh --live includes published release package availability verification",
)
def test_validate_all_live_includes_published_package_probe() -> None:
    """Scenario 3: validate_all.sh --live executes dynamic-version published package probe."""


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
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *_args, **_kwargs: subprocess.CompletedProcess(
            args=["uv", "run", "pip-audit"],
            returncode=1,
            stdout='{"dependencies": [{"name": "clean-pkg", "version": "1.0.0", "vulns": null}]}',
            stderr="",
        ),
    )
    context["null_vulns_parsed"] = strict_err_service.audit_dependencies(strict=False)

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
    assert context["null_vulns_parsed"] == []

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
    assert "[WARNING]" in offline_clean.remediation_log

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
    assert "offline_cve_warn_only=(not bool(os.getenv('CI')))" in validate_sh_text
    assert "remediation_log" in validate_sh_text
    assert "run_project_security_scan" in ci_yml_text
    assert "gate.evaluate_vulnerabilities()" not in ci_yml_text
    assert "offline_cve_warn_only=False" in ci_yml_text
    assert "remediation_log" in ci_yml_text


def _scan_live_probe_ast(probe_source: str) -> tuple[list[str], list[ast.Call]]:
    tree = ast.parse(probe_source)
    magic_mock_refs: list[str] = []
    gateway_calls: list[ast.Call] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.Import | ast.ImportFrom):
            magic_mock_refs.extend(alias.name for alias in node.names if "MagicMock" in alias.name)
        elif isinstance(node, ast.Name) and node.id == "MagicMock":
            magic_mock_refs.append("Name:MagicMock")
        elif isinstance(node, ast.Attribute) and node.attr == "MagicMock":
            magic_mock_refs.append("Attr:MagicMock")
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "PlaywrightNotebookLMGateway"
        ):
            gateway_calls.append(node)

    return magic_mock_refs, gateway_calls


@given(
    "the live probe module tests/e2e/smoke/test_notebooklm_live_probe.py "
    "and scripts/validate_all.sh",
    target_fixture="live_probe_context",
)
def given_live_probe_module_and_validate_script(tmp_path: Path) -> dict[str, Any]:
    return {
        "probe_path": Path("tests/e2e/smoke/test_notebooklm_live_probe.py"),
        "validate_sh": Path("scripts/validate_all.sh"),
        "smoke_fixtures_dir": Path("tests/e2e/smoke/fixtures"),
        "empty_user_data_dir": tmp_path / "empty_playwright_profile",
        "tmp_path": tmp_path,
    }


@when("inspecting live probe execution under NOTEBOOKLM_LIVE_SMOKE=true")
def when_inspecting_live_probe_execution(
    live_probe_context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    validate_sh_text = live_probe_context["validate_sh"].read_text(encoding="utf-8")
    live_probe_context["validate_sh_live_section"] = validate_sh_text.split(
        'if [ "$RUN_LIVE" = true ]; then', maxsplit=1
    )[-1]

    probe_source = live_probe_context["probe_path"].read_text(encoding="utf-8")
    magic_mock_refs, gateway_calls = _scan_live_probe_ast(probe_source)

    live_probe_context["probe_source"] = probe_source
    live_probe_context["magic_mock_refs"] = magic_mock_refs
    live_probe_context["gateway_calls"] = gateway_calls
    live_probe_context["gateway_page_factory_kwargs"] = [
        kw.arg for call in gateway_calls for kw in call.keywords if kw.arg == "page_factory"
    ]

    empty_dir: Path = live_probe_context["empty_user_data_dir"]
    empty_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("NOTEBOOKLM_LIVE_SMOKE", "true")
    monkeypatch.setenv("NOTEBOOKLM_LIVE_MULTI_SOURCE", "true")
    monkeypatch.setenv("NOTEBOOKLM_USER_DATA_DIR", str(empty_dir))

    live_probe_mod = importlib.import_module("tests.e2e.smoke.test_notebooklm_live_probe")

    single_ctx: dict[str, Any] = {"tmp_dir": live_probe_context["tmp_path"]}
    live_probe_mod.given_live_env(single_ctx)
    live_probe_context["single_env_enabled"] = single_ctx.get("enabled")

    multi_ctx: dict[str, Any] = {"tmp_dir": live_probe_context["tmp_path"]}
    live_probe_mod.given_live_multi_source_env(multi_ctx)
    live_probe_context["multi_env_enabled"] = multi_ctx.get("enabled")

    fixtures_dir: Path = live_probe_context["smoke_fixtures_dir"]
    live_probe_context["single_failure_msg"] = _capture_fail_closed(
        live_probe_mod.when_executing_live_probe,
        single_ctx,
        fixtures_dir,
        enabled=not magic_mock_refs,
    )
    live_probe_context["multi_failure_msg"] = _capture_fail_closed(
        live_probe_mod.when_uploading_multi_source_payload,
        multi_ctx,
        fixtures_dir,
        enabled=not magic_mock_refs,
    )


def _capture_fail_closed(
    fn: Any,
    ctx: dict[str, Any],
    fixtures_dir: Path,
    *,
    enabled: bool,
) -> str:
    if not enabled:
        return ""
    try:
        fn(ctx, fixtures_dir)
    except pytest.fail.Exception as exc:
        return str(exc)
    return ""


@then(
    "test_notebooklm_live_probe.py should instantiate real PlaywrightNotebookLMGateway "
    "without MagicMock page factories"
)
def then_live_probe_uses_real_gateway_without_magic_mock(
    live_probe_context: dict[str, Any],
) -> None:
    assert live_probe_context["magic_mock_refs"] == []
    assert "MagicMock" not in live_probe_context["probe_source"]
    assert len(live_probe_context["gateway_calls"]) >= 2
    assert live_probe_context["gateway_page_factory_kwargs"] == []
    assert live_probe_context["single_env_enabled"] is True
    assert live_probe_context["multi_env_enabled"] is True
    assert "notebookbridge auth" in live_probe_context["single_failure_msg"]
    assert "notebookbridge auth" in live_probe_context["multi_failure_msg"]

    live_section: str = live_probe_context["validate_sh_live_section"]
    assert "NOTEBOOKLM_LIVE_SMOKE=true" in live_section
    assert "tests/e2e/smoke/test_notebooklm_live_probe.py" in live_section


@given(
    "scripts/validate_all.sh and tests/e2e/smoke/test_published_packages_probe.py",
    target_fixture="published_probe_context",
)
def given_validate_script_and_published_probe() -> dict[str, Any]:
    return {
        "validate_sh": Path("scripts/validate_all.sh"),
        "published_probe": Path("tests/e2e/smoke/test_published_packages_probe.py"),
    }


@when("inspecting --live execution and version resolution in test_published_packages_probe.py")
def when_inspecting_live_published_probe_and_version(
    published_probe_context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    validate_sh_text = published_probe_context["validate_sh"].read_text(encoding="utf-8")
    probe_source = published_probe_context["published_probe"].read_text(encoding="utf-8")

    published_probe_mod = importlib.import_module("tests.e2e.smoke.test_published_packages_probe")

    recorded_calls: list[dict[str, Any]] = []

    def _fake_verify_published_assets(
        repo: str = "markmaxey/notebookbridge",
        tag: str = "",
        mock_mode: bool = False,  # noqa: FBT001, FBT002
    ) -> dict[str, Any]:
        recorded_calls.append({"repo": repo, "tag": tag, "mock_mode": mock_mode})
        return {
            "status": "ok",
            "repo": repo,
            "tag": tag,
            "assets": [
                {"name": "pkg-a.whl", "available": True, "status": 200},
                {"name": "pkg-b.deb", "available": True, "status": 200},
                {"name": "pkg-c.rpm", "available": True, "status": 200},
                {"name": "sbom.spdx.json", "available": True, "status": 200},
            ],
        }

    monkeypatch.setattr(
        published_probe_mod,
        "verify_published_assets",
        _fake_verify_published_assets,
    )
    monkeypatch.delenv("NOTEBOOKLM_RELEASE_TAG", raising=False)
    monkeypatch.setenv("NOTEBOOKLM_CHECK_PUBLISHED", "true")

    published_probe_mod.test_published_packages_probe_mock_mode()
    published_probe_mod.test_published_packages_probe_live()

    monkeypatch.setenv("NOTEBOOKLM_RELEASE_TAG", "v9.9.9")
    published_probe_mod.test_published_packages_probe_live()

    live_section = validate_sh_text.split('if [ "$RUN_LIVE" = true ]; then', maxsplit=1)[-1]
    published_probe_context["validate_sh_live_section"] = live_section
    published_probe_context["probe_source"] = probe_source
    published_probe_context["recorded_calls"] = recorded_calls


@then(
    "validate_all.sh --live should execute test_published_packages_probe.py "
    "using the live package version instead of hardcoded v3.0.0"
)
def then_validate_all_live_executes_dynamic_published_probe(
    published_probe_context: dict[str, Any],
) -> None:
    expected_tag = f"v{notebookbridge.__version__}"
    probe_source: str = published_probe_context["probe_source"]
    assert "v3.0.0" not in probe_source

    recorded_calls: list[dict[str, Any]] = published_probe_context["recorded_calls"]
    assert len(recorded_calls) == 3
    assert recorded_calls[0]["tag"] == expected_tag
    assert recorded_calls[0]["mock_mode"] is True
    assert recorded_calls[1]["tag"] == expected_tag
    assert recorded_calls[1]["mock_mode"] is False
    assert recorded_calls[2]["tag"] == "v9.9.9"
    assert recorded_calls[2]["mock_mode"] is False

    live_section: str = published_probe_context["validate_sh_live_section"]
    assert "NOTEBOOKLM_CHECK_PUBLISHED=true" in live_section
    assert "tests/e2e/smoke/test_published_packages_probe.py" in live_section

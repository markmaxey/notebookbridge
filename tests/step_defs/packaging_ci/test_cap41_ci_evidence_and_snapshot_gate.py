"""BDD step definitions for Cap 41.5: CI failure evidence, strict snapshots, and cp1252 gate."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml
from pytest_bdd import given, scenario, then, when

_REPO_ROOT = Path(__file__).resolve().parents[3]
_CI_WORKFLOW = _REPO_ROOT / ".github" / "workflows" / "ci.yml"
_VALIDATE_ALL = _REPO_ROOT / "scripts" / "validate_all.sh"
_VERIFY_JOURNEY = _REPO_ROOT / "scripts" / "verify_journey_coverage.py"
_FEATURE_FILE = "../../features/packaging_ci/cap41_ci_evidence_and_snapshot_gate.feature"


def _load_workflow() -> dict[str, Any]:
    raw = yaml.safe_load(_CI_WORKFLOW.read_text(encoding="utf-8"))
    assert isinstance(raw, dict), "Workflow YAML must parse to a dict"
    return raw


@pytest.fixture
def context() -> dict[str, Any]:
    """Provide isolated per-scenario state dictionary."""
    return {}


@scenario(
    _FEATURE_FILE,
    "Upload Playwright evidence bundles on @pytest.mark.gui_e2e failure in CI",
)
def test_upload_playwright_evidence_bundles_on_failure() -> None:
    """Verify ci.yml uploads trace.zip, screenshot, console log, and server stderr on failure."""


@given("a GitHub Actions workflow run where a @pytest.mark.gui_e2e test fails")
def given_ci_workflow_with_gui_e2e_failure(context: dict[str, Any]) -> None:
    context["workflow"] = _load_workflow()


@when("the failure upload step executes in .github/workflows/ci.yml")
def when_locate_failure_upload_step(context: dict[str, Any]) -> None:
    workflow: dict[str, Any] = context["workflow"]
    test_job = workflow["jobs"]["test"]
    upload_steps = [
        step
        for step in test_job["steps"]
        if str(step.get("uses", "")).startswith("actions/upload-artifact@")
        and "failure()" in str(step.get("if", ""))
    ]
    assert upload_steps, "Expected at least one actions/upload-artifact step with if: failure()"
    context["upload_paths"] = "\n".join(
        str(step.get("with", {}).get("path", "")) for step in upload_steps
    )


@then(
    "the artifact bundle contains Playwright trace.zip, failure screenshot, "
    "browser console log, and server stderr"
)
def then_artifact_bundle_contains_evidence(context: dict[str, Any]) -> None:
    paths_text: str = context["upload_paths"]
    assert "trace.zip" in paths_text, f"Missing trace.zip pattern in upload paths:\n{paths_text}"
    assert ".png" in paths_text or "screenshot" in paths_text, (
        f"Missing screenshot pattern in upload paths:\n{paths_text}"
    )
    assert "console" in paths_text, f"Missing console log pattern in upload paths:\n{paths_text}"
    assert "stderr" in paths_text, f"Missing server stderr pattern in upload paths:\n{paths_text}"


@scenario(
    _FEATURE_FILE,
    "Run path-filtered strict GUI snapshot verification on GUI changes",
)
def test_run_path_filtered_strict_gui_snapshot_verification() -> None:
    """Verify ci.yml defines a path-filtered strict GUI snapshot verification job."""


@given("a pull request modifying files under src/notebookbridge/gui/ or tests/e2e/gui/")
def given_pr_modifying_gui_paths(context: dict[str, Any]) -> None:
    context["workflow"] = _load_workflow()
    context["workflow_text"] = _CI_WORKFLOW.read_text(encoding="utf-8")


@when("GitHub Actions evaluates the snapshot job")
def when_evaluate_snapshot_job(context: dict[str, Any]) -> None:
    workflow: dict[str, Any] = context["workflow"]
    snapshot_jobs = [
        (job_id, job)
        for job_id, job in workflow.get("jobs", {}).items()
        if "capture_gui_snapshots.py --strict" in yaml.safe_dump(job)
    ]
    assert snapshot_jobs, "Expected a job running capture_gui_snapshots.py --strict in ci.yml"
    context["snapshot_job_id"], context["snapshot_job"] = snapshot_jobs[0]


@then("scripts/capture_gui_snapshots.py --strict runs and gates the PR on clean renders")
def then_snapshot_job_is_path_filtered_and_strict(context: dict[str, Any]) -> None:
    job_dump = yaml.safe_dump(context["snapshot_job"])
    assert "scripts/capture_gui_snapshots.py --strict" in job_dump
    assert "src/notebookbridge/gui/" in job_dump
    assert "tests/e2e/gui/" in job_dump
    assert context["snapshot_job"].get("continue-on-error") is not True


@scenario(
    _FEATURE_FILE,
    "Enforce PYTHONIOENCODING=cp1252 on coverage gate and CLI smoke journeys",
)
def test_enforce_cp1252_on_coverage_gate_and_cli_smoke() -> None:
    """Verify cp1252 encoding is enforced in validate_all.sh, ci.yml, and live subprocess check."""


@given("scripts/validate_all.sh Step 1.5 and CI smoke steps")
def given_validate_all_and_ci_smoke(context: dict[str, Any]) -> None:
    context["validate_all_text"] = _VALIDATE_ALL.read_text(encoding="utf-8")
    context["ci_text"] = _CI_WORKFLOW.read_text(encoding="utf-8")


@when("verify_journey_coverage.py and CLI smoke journeys execute with PYTHONIOENCODING=cp1252")
def when_run_cp1252_checks(context: dict[str, Any]) -> None:
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "cp1252"
    proc = subprocess.run(  # noqa: S603
        [sys.executable, str(_VERIFY_JOURNEY), "--allow-planned"],
        cwd=str(_REPO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        encoding="cp1252",
        errors="strict",
        check=False,
        timeout=60,
    )
    context["cp1252_proc"] = proc


@then("all stdout and stderr complete without UnicodeEncodeError")
def then_cp1252_checks_succeed_cleanly(context: dict[str, Any]) -> None:
    validate_text: str = context["validate_all_text"]
    ci_text: str = context["ci_text"]
    assert "PYTHONIOENCODING=cp1252" in validate_text
    assert "verify_journey_coverage.py" in validate_text
    assert "PYTHONIOENCODING=cp1252" in ci_text
    assert "verify_journey_coverage.py" in ci_text

    proc: subprocess.CompletedProcess[str] = context["cp1252_proc"]
    combined = f"{proc.stdout}\n{proc.stderr}"
    assert "UnicodeEncodeError" not in combined, combined
    assert proc.returncode == 0, f"verify_journey_coverage.py failed under cp1252:\n{combined}"

"""BDD step definitions for Feature 28.1: Nightly macOS CI & Release Matrix Alignment."""

from pathlib import Path
from typing import Any

import yaml
from pytest_bdd import given, parsers, scenarios, then, when

scenarios("../../features/packaging_ci/macos_nightly_ci_workflow.feature")


@given(
    parsers.parse('the nightly macOS workflow file "{workflow_path}"'),
    target_fixture="context",
)
def load_nightly_macos_workflow(workflow_path: str) -> dict[str, Any]:
    path = Path(workflow_path)
    assert path.exists(), f"Workflow file {workflow_path} does not exist"
    content = path.read_text(encoding="utf-8")
    data = yaml.safe_load(content)
    return {"path": path, "content": content, "data": data}


@when("inspecting the workflow schedule, runner matrix, and quality gate steps")
def inspect_nightly_workflow(context: dict[str, Any]) -> None:
    data = context["data"]
    assert "jobs" in data
    assert "macos-nightly" in data["jobs"]


@then(parsers.parse('it should schedule cron "{cron_expr}" with workflow_dispatch'))
def verify_cron_and_dispatch(context: dict[str, Any], cron_expr: str) -> None:
    data = context["data"]
    triggers = data.get("on") if data.get("on") is not None else data.get(True)
    assert triggers is not None, "Workflow has no triggers defined"
    assert "schedule" in triggers, "Workflow does not define a schedule trigger"
    schedules = triggers["schedule"]
    assert any(s.get("cron") == cron_expr for s in schedules), (
        f"Cron {cron_expr} not found in {schedules}"
    )
    assert "workflow_dispatch" in triggers, "Workflow does not define workflow_dispatch"


@then(
    parsers.parse(
        'it should target both "{runner1}" and "{runner2}" '
        "with fail-fast false and no continue-on-error"
    )
)
def verify_runner_matrix(context: dict[str, Any], runner1: str, runner2: str) -> None:
    job = context["data"]["jobs"]["macos-nightly"]
    strategy = job.get("strategy", {})
    assert strategy.get("fail-fast") is False, "fail-fast must be explicitly false"
    matrix = strategy.get("matrix", {})
    os_list = matrix.get("os", [])
    assert runner1 in os_list, f"{runner1} not in matrix.os"
    assert runner2 in os_list, f"{runner2} not in matrix.os"
    assert "continue-on-error" not in job or job["continue-on-error"] is False, (
        "continue-on-error must not be true"
    )


@then("it should execute ruff, ty check, pytest, security gate, and PyInstaller smoke checks")
def verify_quality_gate_steps(context: dict[str, Any]) -> None:
    job = context["data"]["jobs"]["macos-nightly"]
    steps = job.get("steps", [])
    run_commands = [step.get("run", "") for step in steps if "run" in step]
    all_runs = "\n".join(run_commands)

    assert "ruff check" in all_runs, "ruff check missing from steps"
    assert "ruff format" in all_runs, "ruff format missing from steps"
    assert "ty check" in all_runs, "ty check missing from steps"
    assert "pytest" in all_runs, "pytest missing from steps"
    assert "CISecurityGate" in all_runs, "CISecurityGate missing from steps"
    assert "pyinstaller" in all_runs, "pyinstaller build missing from steps"
    assert "notebookbridge --help" in all_runs, "startup smoke check missing from steps"


@given(
    parsers.parse('the release workflow file "{workflow_path}"'),
    target_fixture="context",
)
def load_release_workflow(workflow_path: str) -> dict[str, Any]:
    path = Path(workflow_path)
    assert path.exists(), f"Workflow file {workflow_path} does not exist"
    content = path.read_text(encoding="utf-8")
    data = yaml.safe_load(content)
    return {"path": path, "content": content, "data": data}


@when("inspecting the macOS executable build matrix")
def inspect_release_macos_matrix(context: dict[str, Any]) -> None:
    data = context["data"]
    assert "jobs" in data
    assert "build-macos-executable" in data["jobs"]


@then(
    parsers.parse(
        'it should emit "{arm64_asset}" on "{arm64_os}" and "{intel_asset}" on "{intel_os}"'
    )
)
def verify_release_macos_matrix_assets(
    context: dict[str, Any],
    arm64_asset: str,
    arm64_os: str,
    intel_asset: str,
    intel_os: str,
) -> None:
    job = context["data"]["jobs"]["build-macos-executable"]
    strategy = job.get("strategy", {})
    assert strategy.get("fail-fast") is False, "fail-fast must be false"
    matrix = strategy.get("matrix", {})
    includes = matrix.get("include", [])

    mapping = {entry.get("os"): entry.get("asset_name") for entry in includes}
    assert mapping.get(arm64_os) == arm64_asset, (
        f"Expected {arm64_asset} for {arm64_os}, got {mapping.get(arm64_os)}"
    )
    assert mapping.get(intel_os) == intel_asset, (
        f"Expected {intel_asset} for {intel_os}, got {mapping.get(intel_os)}"
    )


@when("inspecting the release publish job dependencies and condition")
def inspect_release_publish_job(context: dict[str, Any]) -> None:
    data = context["data"]
    assert "jobs" in data
    assert "publish-release" in data["jobs"]


@then("publish-release should guard against upstream macOS cancellation with always()")
def verify_publish_release_always_guard(context: dict[str, Any]) -> None:
    job = context["data"]["jobs"]["publish-release"]
    condition = str(job.get("if", ""))
    assert "always()" in condition, (
        f"publish-release if-condition must include always() so best-effort macOS "
        f"runner cancellation does not skip release publishing; got: {condition!r}"
    )


@then("it should require build-executables and build-package to succeed")
def verify_publish_release_required_needs(context: dict[str, Any]) -> None:
    job = context["data"]["jobs"]["publish-release"]
    needs = job.get("needs", [])
    assert "build-executables" in needs
    assert "build-package" in needs
    condition = str(job.get("if", ""))
    assert "needs.build-executables.result == 'success'" in condition
    assert "needs.build-package.result == 'success'" in condition

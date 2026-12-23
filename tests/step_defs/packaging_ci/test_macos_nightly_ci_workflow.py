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
    assert "plan-matrix" in data["jobs"]
    assert "macos-nightly" in data["jobs"]


@then(
    parsers.parse(
        'it should schedule daily cron "{daily_cron}" and weekly cron "{weekly_cron}" '
        "with workflow_dispatch"
    )
)
def verify_cron_and_dispatch(
    context: dict[str, Any],
    daily_cron: str,
    weekly_cron: str,
) -> None:
    data = context["data"]
    triggers = data.get("on") if data.get("on") is not None else data.get(True)
    assert triggers is not None, "Workflow has no triggers defined"
    assert "schedule" in triggers, "Workflow does not define a schedule trigger"
    crons = [s.get("cron") for s in triggers["schedule"]]
    assert daily_cron in crons, f"Daily cron {daily_cron} not found in {crons}"
    assert weekly_cron in crons, f"Weekly cron {weekly_cron} not found in {crons}"
    dispatch = triggers.get("workflow_dispatch")
    assert dispatch is not None, "Workflow does not define workflow_dispatch"
    inputs = dispatch.get("inputs", {})
    assert "include_arm64" in inputs, "workflow_dispatch missing include_arm64 input"
    assert "fast_mode" in inputs, "workflow_dispatch missing fast_mode input"


@then("it should configure a concurrency group with cancel-in-progress true")
def verify_concurrency_group(context: dict[str, Any]) -> None:
    concurrency = context["data"].get("concurrency")
    assert isinstance(concurrency, dict), "Workflow must define a concurrency block"
    assert concurrency.get("group"), "concurrency.group must be set"
    assert concurrency.get("cancel-in-progress") is True, (
        "concurrency.cancel-in-progress must be true"
    )


@then(
    parsers.parse(
        'it should plan "{intel_runner}" daily and isolate "{arm64_runner}" to weekly '
        "best-effort with fail-fast false and no continue-on-error on Intel"
    )
)
def verify_runner_matrix(
    context: dict[str, Any],
    intel_runner: str,
    arm64_runner: str,
) -> None:
    plan_job = context["data"]["jobs"]["plan-matrix"]
    plan_script = "\n".join(s.get("run", "") for s in plan_job.get("steps", []))
    assert intel_runner in plan_script, f"{intel_runner} missing from plan-matrix"
    assert "17 5 * * 0" in plan_script, "Weekly arm64 schedule guard missing from plan-matrix"

    job = context["data"]["jobs"]["macos-nightly"]
    strategy = job.get("strategy", {})
    assert strategy.get("fail-fast") is False, "fail-fast must be explicitly false"
    assert "continue-on-error" not in job or job["continue-on-error"] is False, (
        "continue-on-error must not be true on primary Intel job"
    )

    arm64_job = context["data"]["jobs"].get("macos-arm64-best-effort")
    assert arm64_job is not None, "Missing isolated macos-arm64-best-effort job"
    assert arm64_job.get("runs-on") == arm64_runner, (
        f"Expected {arm64_runner} for macos-arm64-best-effort"
    )
    assert arm64_job.get("continue-on-error") is True, (
        "macos-arm64-best-effort must set continue-on-error: true"
    )
    arm64_if = str(arm64_job.get("if", ""))
    assert "17 5 * * 0" in arm64_if or "include_arm64" in arm64_if, (
        "macos-arm64-best-effort must be gated behind weekly schedule or include_arm64"
    )


@then(
    "it should skip duplicate Ubuntu gates and run pytest with --no-cov "
    "plus PyInstaller smoke checks"
)
def verify_quality_gate_steps(context: dict[str, Any]) -> None:
    job = context["data"]["jobs"]["macos-nightly"]
    steps = job.get("steps", [])
    run_commands = [step.get("run", "") for step in steps if "run" in step]
    all_runs = "\n".join(run_commands)

    assert "ruff check" not in all_runs, "redundant ruff check should be removed from macOS"
    assert "ruff format" not in all_runs, "redundant ruff format should be removed from macOS"
    assert "ty check" not in all_runs, "redundant ty check should be removed from macOS"
    assert "CISecurityGate" not in all_runs, "redundant CISecurityGate should be removed from macOS"
    assert "pytest --no-cov" in all_runs, "macOS pytest must pass --no-cov"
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
        'it should emit "{intel_asset}" on "{intel_os}" and isolate "{arm64_asset}" on "{arm64_os}"'
    )
)
def verify_release_macos_matrix_assets(
    context: dict[str, Any],
    intel_asset: str,
    intel_os: str,
    arm64_asset: str,
    arm64_os: str,
) -> None:
    job = context["data"]["jobs"]["build-macos-executable"]
    strategy = job.get("strategy", {})
    assert strategy.get("fail-fast") is False, "fail-fast must be false"
    matrix = strategy.get("matrix", {})
    includes = matrix.get("include", [])

    mapping = {entry.get("os"): entry.get("asset_name") for entry in includes}
    assert mapping.get(intel_os) == intel_asset, (
        f"Expected {intel_asset} for {intel_os}, got {mapping.get(intel_os)}"
    )
    assert arm64_os not in mapping, (
        f"{arm64_os} must be isolated from build-macos-executable into an optional job"
    )

    arm64_job = context["data"]["jobs"].get("build-macos-arm64")
    assert arm64_job is not None, "Missing isolated build-macos-arm64 job"
    assert arm64_job.get("runs-on") == arm64_os, f"Expected {arm64_os} for build-macos-arm64"
    assert arm64_job.get("continue-on-error") is True, (
        "build-macos-arm64 must set continue-on-error: true"
    )
    arm64_if = str(arm64_job.get("if", ""))
    assert "include_macos_arm64" in arm64_if, (
        "build-macos-arm64 must be gated behind workflow_dispatch include_macos_arm64"
    )
    arm64_steps = "\n".join(s.get("run", "") for s in arm64_job.get("steps", []))
    assert arm64_asset in arm64_steps, (
        f"Expected {arm64_asset} artifact name in build-macos-arm64 steps"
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

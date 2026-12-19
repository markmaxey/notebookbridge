"""BDD step definitions for Feature 26.2: 100% Gherkin BDD Compliance & E2E Matrix."""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path
from typing import Any

import yaml
from pytest_bdd import given, scenario, then, when

FEATURE_FILE = "../../features/packaging_ci/bdd_compliance_cross_platform_gui_e2e.feature"


def _has_scenario_decorator(node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for decorator in node.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        if isinstance(target, ast.Name) and target.id == "scenario":
            return True
        if isinstance(target, ast.Attribute) and target.attr == "scenario":
            return True
    return False


@scenario(
    FEATURE_FILE,
    "Auditing repository test suite confirms 100 percent Gherkin BDD compliance "
    "with zero unstructured tests",
)
def test_repository_test_suite_100_percent_bdd_compliance() -> None:
    """Scenario 1: Zero plain test_* functions exist without pytest-bdd @scenario."""


@given("all Python test modules under the tests directory", target_fixture="bdd_audit")
def given_all_python_test_modules() -> dict[str, Any]:
    tests_root = Path(__file__).resolve().parents[2]
    py_files = sorted(tests_root.rglob("*.py"))
    return {
        "tests_root": tests_root,
        "py_files": py_files,
        "violations": [],
    }


@when("scanning the AST of every test module for functions named test_*")
def when_scanning_ast_for_test_functions(bdd_audit: dict[str, Any]) -> None:
    tests_root: Path = bdd_audit["tests_root"]
    violations: list[str] = []
    for py_file in bdd_audit["py_files"]:
        source = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(py_file))
        for node in ast.walk(tree):
            if (
                isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
                and node.name.startswith("test_")
                and not _has_scenario_decorator(node)
            ):
                rel = py_file.relative_to(tests_root).as_posix()
                violations.append(f"{rel}:{node.lineno}:{node.name}")
    bdd_audit["violations"] = violations


@then("zero plain test_* functions should exist without a pytest-bdd @scenario decorator")
def then_zero_plain_test_functions_exist(bdd_audit: dict[str, Any]) -> None:
    violations: list[str] = bdd_audit["violations"]
    assert not violations, (
        f"Found {len(violations)} plain test_* function(s) lacking @scenario:\n"
        + "\n".join(violations)
    )


@scenario(
    FEATURE_FILE,
    "Verifying packaged PyInstaller binary startup smoke probe across target OS builds",
)
def test_pyinstaller_binary_startup_smoke_probe() -> None:
    """Scenario 5: 3-OS CI matrix and PyInstaller binary startup smoke probe."""


@given(
    "the GitHub Actions CI workflow definition and PyInstaller packaging specification",
    target_fixture="ci_smoke_context",
)
def given_ci_workflow_and_pyinstaller_spec() -> dict[str, Any]:
    ci_path = Path(".github/workflows/ci.yml")
    spec_path = Path("packaging/notebookbridge.spec")
    assert ci_path.exists(), ".github/workflows/ci.yml must exist"
    assert spec_path.exists(), "packaging/notebookbridge.spec must exist"
    ci_raw = ci_path.read_text(encoding="utf-8")
    ci_yaml = yaml.safe_load(ci_raw)
    return {
        "ci_raw": ci_raw,
        "ci_yaml": ci_yaml,
        "spec_path": spec_path,
        "smoke_output": "",
    }


@when(
    "inspecting the 3-OS matrix configuration and compiling the standalone binary "
    "for help smoke verification"
)
def when_inspecting_ci_and_compiling_binary(
    ci_smoke_context: dict[str, Any], tmp_path: Path
) -> None:
    ci_yaml = ci_smoke_context["ci_yaml"]
    jobs = ci_yaml.get("jobs", {})
    assert "test" in jobs, "CI workflow missing 'test' job"
    assert "package-smoke" in jobs, "CI workflow missing 'package-smoke' job"
    assert "macos-ci" in jobs, "CI workflow missing 'macos-ci' job"

    test_job = jobs["test"]
    test_strategy = test_job.get("strategy", {})
    assert test_strategy.get("fail-fast") is False, "test job fail-fast must be false"
    test_os = test_strategy.get("matrix", {}).get("os", [])
    required_os = ["ubuntu-latest", "windows-latest"]
    assert sorted(test_os) == sorted(required_os), (
        f"test job matrix os must include {required_os}, got {test_os}"
    )

    smoke_job = jobs["package-smoke"]
    assert smoke_job.get("needs") == "test", "package-smoke job must need test job"
    smoke_strategy = smoke_job.get("strategy", {})
    assert smoke_strategy.get("fail-fast") is False, "package-smoke job fail-fast must be false"
    smoke_os = smoke_strategy.get("matrix", {}).get("os", [])
    assert sorted(smoke_os) == sorted(required_os), (
        f"package-smoke matrix os must include {required_os}, got {smoke_os}"
    )

    macos_job = jobs["macos-ci"]
    assert macos_job.get("runs-on") == "macos-latest", "macos-ci job must target macos-latest"
    assert macos_job.get("continue-on-error") is True, (
        "macos-ci job must be non-blocking (continue-on-error: true)"
    )

    dist_dir = tmp_path / "dist"
    work_dir = tmp_path / "work"
    dist_dir.mkdir(parents=True, exist_ok=True)
    work_dir.mkdir(parents=True, exist_ok=True)

    spec_path: Path = ci_smoke_context["spec_path"]
    build_cmd = [
        "uv",
        "run",
        "pyinstaller",
        str(spec_path),
        "--noconfirm",
        "--clean",
        "--distpath",
        str(dist_dir),
        "--workpath",
        str(work_dir),
    ]
    build_proc = subprocess.run(  # noqa: S603
        build_cmd, capture_output=True, text=True, check=False, timeout=300
    )
    assert build_proc.returncode == 0, (
        f"PyInstaller build failed with code {build_proc.returncode}:\n"
        f"STDOUT: {build_proc.stdout}\nSTDERR: {build_proc.stderr}"
    )

    exe_name = "notebookbridge.exe" if sys.platform == "win32" else "notebookbridge"
    onedir_binary = dist_dir / "notebookbridge" / exe_name
    binary_path = onedir_binary if onedir_binary.is_file() else dist_dir / exe_name
    assert binary_path.exists(), f"Compiled binary not found at {binary_path}"

    smoke_proc = subprocess.run(  # noqa: S603
        [str(binary_path), "--help"],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert smoke_proc.returncode == 0, (
        f"Binary --help smoke probe failed with code {smoke_proc.returncode}:\n"
        f"STDOUT: {smoke_proc.stdout}\nSTDERR: {smoke_proc.stderr}"
    )
    ci_smoke_context["smoke_output"] = smoke_proc.stdout


@then(
    "the CI workflow should target ubuntu-latest, windows-latest, and macos-latest "
    "and the PyInstaller executable should respond to help flags"
)
def then_ci_targets_3os_and_binary_responds_help(ci_smoke_context: dict[str, Any]) -> None:
    smoke_output: str = ci_smoke_context["smoke_output"]
    assert "usage:" in smoke_output.lower() or "notebookbridge" in smoke_output.lower(), (
        f"Expected usage guidance in smoke probe output, got:\n{smoke_output}"
    )

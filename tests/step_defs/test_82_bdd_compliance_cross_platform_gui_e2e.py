"""BDD step definitions for Feature 26.2: 100% Gherkin BDD Compliance & E2E Matrix."""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

from pytest_bdd import given, scenario, then, when

FEATURE_FILE = "../features/82_bdd_compliance_cross_platform_gui_e2e.feature"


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
    tests_root = Path(__file__).resolve().parents[1]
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

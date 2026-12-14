"""BDD step definitions for Feature 29.2: Gherkin Domain Organization & Guardrails."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when
from scripts.verify_docs_integrity import (
    APPROVED_TEST_DOMAINS,
    audit_gherkin_organization,
    run_all_checks,
)

FEATURE_FILE = "../../features/packaging_ci/gherkin_domain_organization_guard.feature"
REPO_ROOT = Path(__file__).resolve().parents[3]


@scenario(
    FEATURE_FILE,
    "All Gherkin feature files and step definitions reside in approved domain subfolders "
    "with canonical names",
)
def test_features_and_step_defs_in_approved_domain_subfolders() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Every non-E2E domain feature file has a strict 1-to-1 step definition module "
    "without cross-file test imports",
)
def test_non_e2e_features_have_1_to_1_step_defs() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Adding or deleting a test file without updating traceability or placing files at root "
    "fails CI guardrails",
)
def test_unorganized_or_deleted_test_fails_guardrails() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Planned WSJF feature files pass Docs-Only Review PR checks before step definitions exist",
)
def test_planned_wsjf_features_exempt_until_implemented() -> None:
    pass


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("tests/features/, tests/step_defs/, and tests/e2e/ in the repository")
def given_repo_test_dirs(context: dict[str, Any]) -> None:
    context["root"] = REPO_ROOT


@when("running audit_gherkin_organization across the test suite")
def when_running_audit_gherkin_org(context: dict[str, Any]) -> None:
    context["org_errors"] = audit_gherkin_organization(context["root"])


@then(
    "zero .feature files should reside directly under tests/features/ and zero test_*.py "
    "files directly under tests/step_defs/"
)
def then_zero_root_test_files(context: dict[str, Any]) -> None:
    root_errors = [
        e for e in context["org_errors"] if "root" in e.lower() or "directly under" in e.lower()
    ]
    assert not root_errors, f"Root-level test files found: {root_errors}"


@then(
    "every .feature file should reside in one of the 9 approved domain subfolders using "
    "canonical snake_case naming"
)
def then_all_features_in_approved_domains(context: dict[str, Any]) -> None:
    assert len(APPROVED_TEST_DOMAINS) == 9
    assert not context["org_errors"], f"Gherkin domain violations: {context['org_errors']}"


@given(
    "all domain feature files outside tests/features/e2e/ and all modules under tests/step_defs/"
)
def given_non_e2e_features_and_step_defs(context: dict[str, Any]) -> None:
    context["root"] = REPO_ROOT


@when("inspecting pytest-bdd scenarios() bindings and AST imports across tests/step_defs/")
def when_inspecting_bindings_and_imports(context: dict[str, Any]) -> None:
    context["org_errors"] = audit_gherkin_organization(context["root"])


@then(
    "each non-E2E feature file should bind to exactly one "
    "tests/step_defs/<domain>/test_<topic>.py module"
)
def then_strict_1_to_1_binding(context: dict[str, Any]) -> None:
    binding_errors = [
        e for e in context["org_errors"] if "1:1" in e or "unbound" in e.lower() or "binding" in e
    ]
    assert not binding_errors, f"1:1 step binding violations: {binding_errors}"


@then("no test_*.py module should import another test_*.py module")
def then_no_cross_file_test_imports(context: dict[str, Any]) -> None:
    import_errors = [e for e in context["org_errors"] if "cross-file" in e.lower()]
    assert not import_errors, f"Cross-file test imports found: {import_errors}"


def _build_minimal_repo(root: Path, *, adr_status: str = "Completed") -> None:
    (root / "docs" / "adr").mkdir(parents=True)
    (root / "docs" / "architecture").mkdir(parents=True)
    (root / "tests" / "features" / "core_domain").mkdir(parents=True)
    (root / "tests" / "step_defs" / "core_domain").mkdir(parents=True)
    (root / "tests" / "e2e").mkdir(parents=True)
    (root / "README.md").write_text("# Repo\n\n- [docs](docs/README.md) — Docs\n", encoding="utf-8")
    (root / "docs" / "README.md").write_text(
        "# Docs\n\n- [adr](adr/README.md) — ADRs\n", encoding="utf-8"
    )
    (root / "docs" / "adr" / "README.md").write_text("# ADRs\n\nADRs.\n", encoding="utf-8")
    (root / "docs" / "architecture" / "README.md").write_text("# Arch\n\nArch.\n", encoding="utf-8")
    (root / "docs" / "adr" / "0009-wsjf-feature-prioritization-matrix.md").write_text(
        "| **1.1** | **Sample** | AC | "
        "[sample.feature](../../tests/features/core_domain/sample.feature) | 10 | 1 | **10.0** | "
        f"{adr_status} |\n",
        encoding="utf-8",
    )
    (root / "tests" / "README.md").write_text(
        "# Tests\n\n- [features](features/README.md) — Features\n"
        "- [step_defs](step_defs/README.md) — Steps\n"
        "- [e2e](e2e/README.md) — E2E\n",
        encoding="utf-8",
    )
    (root / "tests" / "e2e" / "README.md").write_text("# E2E\n\nE2E.\n", encoding="utf-8")
    (root / "tests" / "features" / "README.md").write_text(
        "# Features\n\n- [core_domain](core_domain/README.md) — Core\n"
        "| 1.1 | [sample.feature](core_domain/sample.feature) | "
        "[test_sample.py](../step_defs/core_domain/test_sample.py) |\n",
        encoding="utf-8",
    )
    (root / "tests" / "features" / "core_domain" / "README.md").write_text(
        "# Core\n\nCore.\n", encoding="utf-8"
    )
    (root / "tests" / "step_defs" / "README.md").write_text(
        "# Step Defs\n\n- [core_domain](core_domain/README.md) — Core\n",
        encoding="utf-8",
    )
    (root / "tests" / "step_defs" / "core_domain" / "README.md").write_text(
        "# Core Steps\n\nCore steps.\n", encoding="utf-8"
    )
    (root / "tests" / "features" / "core_domain" / "sample.feature").write_text(
        "Feature: Sample\n  Scenario: Works\n    Given x\n    Then y\n",
        encoding="utf-8",
    )


@given(
    "a temporary repository where a new unorganized tests/features/foo.feature or unbound "
    "test file is added or a mapped feature is deleted"
)
def given_unorganized_temp_repo(context: dict[str, Any], tmp_path: Path) -> None:
    repo = tmp_path / "drift_repo"
    _build_minimal_repo(repo)
    (repo / "tests" / "features" / "foo.feature").write_text(
        "Feature: Flat\n  Scenario: Bad\n    Given a\n", encoding="utf-8"
    )
    (repo / "tests" / "step_defs" / "core_domain" / "test_orphan.py").write_text(
        "def helper():\n    pass\n", encoding="utf-8"
    )
    context["drift_repo"] = repo


@when("executing run_all_checks against the temporary repository")
def when_running_all_checks_drift(context: dict[str, Any]) -> None:
    context["report"] = run_all_checks(context["drift_repo"])


@then(
    "the structural guardrail check should fail with non-zero errors explaining how to restore "
    "domain parity"
)
def then_structural_guardrail_fails(context: dict[str, Any]) -> None:
    report = context["report"]
    assert not report.passed
    joined = "\n".join(report.errors)
    assert "foo.feature" in joined
    assert "test_orphan.py" in joined


@given(
    "a temporary repository with a Feature marked Planned in "
    "docs/adr/0009-wsjf-feature-prioritization-matrix.md and a matching .feature file "
    "without a step definition yet"
)
def given_planned_feature_temp_repo(context: dict[str, Any], tmp_path: Path) -> None:
    repo = tmp_path / "planned_repo"
    _build_minimal_repo(repo, adr_status="Planned")
    context["planned_repo"] = repo


@when("executing audit_gherkin_organization against the temporary repository")
def when_running_audit_on_planned_repo(context: dict[str, Any]) -> None:
    context["planned_errors"] = audit_gherkin_organization(context["planned_repo"])


@then(
    "the Planned feature file should be exempted from requiring a bound step definition "
    "module until implementation"
)
def then_planned_feature_exempted(context: dict[str, Any]) -> None:
    assert not context["planned_errors"], (
        f"Planned feature should be exempt, got: {context['planned_errors']}"
    )

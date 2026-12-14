"""BDD step definitions for Feature 29.3: Capability-to-Feature-to-Gherkin Traceability."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when
from scripts.verify_docs_integrity import audit_mermaid_syntax, audit_traceability_atlas

FEATURE_FILE = "../../features/packaging_ci/requirements_gherkin_traceability.feature"
REPO_ROOT = Path(__file__).resolve().parents[3]


@scenario(
    FEATURE_FILE,
    "Every Capability and Feature in active and archived WSJF ADRs maps to documented "
    "Gherkin feature files",
)
def test_every_wsjf_feature_maps_to_gherkin() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Traceability diagrams in Scenarios View and tests/features/README.md validate "
    "with validate-mermaid",
)
def test_traceability_mermaid_diagrams_valid() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Removing or renaming a mapped feature file without updating traceability fails verification",
)
def test_stale_traceability_fails_verification() -> None:
    pass


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given(
    "docs/adr/0009-wsjf-feature-prioritization-matrix.md, "
    "docs/archive/wsjf/completed-capabilities.md, and tests/features/README.md"
)
def given_wsjf_and_traceability(context: dict[str, Any]) -> None:
    context["root"] = REPO_ROOT


@when("running audit_traceability_atlas across the repository")
def when_running_traceability_atlas(context: dict[str, Any]) -> None:
    context["trace_errors"] = audit_traceability_atlas(context["root"])


@then(
    "every active and completed Feature with BDD coverage should resolve to existing domain "
    ".feature and test_*.py paths in tests/features/README.md"
)
def then_traceability_resolves_cleanly(context: dict[str, Any]) -> None:
    errors: list[str] = context["trace_errors"]
    assert not errors, f"Traceability atlas errors: {errors}"


@given(
    "docs/architecture/8_Scenarios_View.md and all domain README.md Mermaid diagrams "
    "under tests/features/"
)
def given_mermaid_docs(context: dict[str, Any]) -> None:
    context["root"] = REPO_ROOT


@when("running audit_mermaid_syntax across active documentation")
def when_running_mermaid_syntax(context: dict[str, Any]) -> None:
    context["mermaid_errors"] = audit_mermaid_syntax(context["root"])


@then("every Mermaid diagram block should pass structural syntax checks without parse errors")
def then_mermaid_syntax_clean(context: dict[str, Any]) -> None:
    errors: list[str] = context["mermaid_errors"]
    assert not errors, f"Mermaid syntax errors: {errors}"


@given(
    "a temporary repository where a mapped .feature file is deleted without updating "
    "tests/features/README.md"
)
def given_stale_traceability_repo(context: dict[str, Any], tmp_path: Path) -> None:
    repo = tmp_path / "stale_trace"
    (repo / "docs" / "adr").mkdir(parents=True)
    (repo / "tests" / "features" / "core_domain").mkdir(parents=True)
    (repo / "tests" / "step_defs" / "core_domain").mkdir(parents=True)
    (repo / "docs" / "adr" / "0009-wsjf-feature-prioritization-matrix.md").write_text(
        "| **1.1** | **Sample** | AC | `tests/features/core_domain/deleted.feature` | 10 | 1 | "
        "**10.0** | Completed |\n",
        encoding="utf-8",
    )
    (repo / "tests" / "features" / "README.md").write_text(
        "# Features\n\n| 1.1 | [deleted.feature](core_domain/deleted.feature) | "
        "[test_deleted.py](../step_defs/core_domain/test_deleted.py) |\n",
        encoding="utf-8",
    )
    context["stale_repo"] = repo


@when("executing audit_traceability_atlas against the temporary repository")
def when_running_traceability_on_stale_repo(context: dict[str, Any]) -> None:
    context["stale_errors"] = audit_traceability_atlas(context["stale_repo"])


@then("the audit should fail identifying the stale traceability reference")
def then_audit_flags_stale_reference(context: dict[str, Any]) -> None:
    errors: list[str] = context["stale_errors"]
    assert errors
    assert any("deleted.feature" in e for e in errors)

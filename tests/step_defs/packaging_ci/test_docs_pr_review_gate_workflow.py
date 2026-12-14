"""BDD step definitions for Feature 29.4: Pre-Implementation Docs-Only GitHub PR Review Gate."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pytest_bdd import given, scenario, then, when

FEATURE_FILE = "../../features/packaging_ci/docs_pr_review_gate_workflow.feature"


@scenario(
    FEATURE_FILE,
    "Stage C workflow documentation mandates a Docs-Only Review PR before Stage D implementation",
)
def test_docs_pr_review_gate_mandate() -> None:
    """Scenario 1: Mandates Docs-Only Review PR before Stage D coding."""


@scenario(
    FEATURE_FILE,
    "Docs-Only Review PR artifact bundle passes offline CI doc, TOC, Mermaid, "
    "and Planned-feature checks",
)
def test_docs_pr_review_offline_ci_bundle() -> None:
    """Scenario 2: CI and validate_all.sh run verify_docs_integrity.py offline."""


@scenario(
    FEATURE_FILE,
    "Small fix branches without architecture or new feature additions are exempt "
    "from Docs-Only PR gating",
)
def test_docs_pr_review_gate_exemption() -> None:
    """Scenario 3: Small fix branches are exempt from Docs-Only PR gating."""


@given(
    "AGENTS.md and docs/adr/0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md",
    target_fixture="workflow_docs",
)
def given_workflow_docs() -> dict[str, Any]:
    agents_path = Path("AGENTS.md")
    adr15_path = Path("docs/adr/0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md")
    assert agents_path.exists(), "AGENTS.md must exist"
    assert adr15_path.exists(), "docs/adr/0015 must exist"
    return {
        "agents_text": agents_path.read_text(encoding="utf-8"),
        "adr15_text": adr15_path.read_text(encoding="utf-8"),
    }


@when("auditing Stage C and Stage D workflow documentation")
def when_auditing_workflow_docs(workflow_docs: dict[str, Any]) -> None:
    workflow_docs["audited"] = True


@then(
    "the workflow should require opening a Docs-Only Review PR containing specs, "
    "architecture diagrams, plans, and planned .feature files"
)
def then_workflow_requires_docs_only_pr(workflow_docs: dict[str, Any]) -> None:
    agents_text = workflow_docs["agents_text"]
    adr15_text = workflow_docs["adr15_text"]

    for text, name in [(agents_text, "AGENTS.md"), (adr15_text, "ADR 0015")]:
        assert "Docs-Only Review PR" in text, f"{name} must mandate a Docs-Only Review PR"
        assert "docs/" in text or "docs/<slug>-review" in text, (
            f"{name} must specify docs review branch pattern"
        )
        assert ".feature" in text, f"{name} must mention planned .feature files"
        assert "gh pr create" in text, f"{name} must reference gh pr create command"


@then(
    "the workflow should mandate halting Stage D implementation "
    "until human GitHub PR approval and merge"
)
def then_workflow_mandates_halting_stage_d(workflow_docs: dict[str, Any]) -> None:
    agents_text = workflow_docs["agents_text"]
    adr15_text = workflow_docs["adr15_text"]

    for text, name in [(agents_text, "AGENTS.md"), (adr15_text, "ADR 0015")]:
        assert "Stage D" in text, f"{name} must reference Stage D"
        assert "approv" in text.lower(), f"{name} must require approval/approve"
        assert "merge" in text.lower(), f"{name} must require merge before proceeding"


@given(".github/workflows/ci.yml and scripts/validate_all.sh", target_fixture="ci_and_script")
def given_ci_and_script() -> dict[str, Any]:
    ci_path = Path(".github/workflows/ci.yml")
    validate_path = Path("scripts/validate_all.sh")
    assert ci_path.exists(), ".github/workflows/ci.yml must exist"
    assert validate_path.exists(), "scripts/validate_all.sh must exist"
    return {
        "ci_text": ci_path.read_text(encoding="utf-8"),
        "validate_text": validate_path.read_text(encoding="utf-8"),
    }


@when("inspecting CI and local validation steps for docs-only and feature branches")
def when_inspecting_ci_and_scripts(ci_and_script: dict[str, Any]) -> None:
    ci_and_script["inspected"] = True


@then(
    "both scripts/validate_all.sh and .github/workflows/ci.yml should execute "
    "verify_docs_integrity.py offline without external Node.js dependencies"
)
def then_both_execute_verify_docs_integrity(ci_and_script: dict[str, Any]) -> None:
    ci_text = ci_and_script["ci_text"]
    validate_text = ci_and_script["validate_text"]

    assert "scripts/verify_docs_integrity.py" in validate_text, (
        "scripts/validate_all.sh must run verify_docs_integrity.py"
    )
    assert "scripts/verify_docs_integrity.py" in ci_text, (
        ".github/workflows/ci.yml must run verify_docs_integrity.py"
    )

    # scripts/validate_all.sh should guard validate-mermaid or run verify_docs_integrity offline
    has_offline_mermaid_or_guard = (
        "command -v validate-mermaid" in validate_text or "validate-mermaid" not in ci_text
    )
    assert has_offline_mermaid_or_guard, (
        "validate_all.sh and CI should run offline without hard dependency "
        "on external Node.js validate-mermaid"
    )


@given(
    "AGENTS.md Stage C Docs-Only PR rules and ADR 0015 exemption clauses",
    target_fixture="exemption_context",
)
def given_exemption_context() -> dict[str, Any]:
    agents_path = Path("AGENTS.md")
    adr15_path = Path("docs/adr/0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md")
    assert agents_path.exists(), "AGENTS.md must exist"
    assert adr15_path.exists(), "ADR 0015 must exist"
    return {
        "agents_text": agents_path.read_text(encoding="utf-8"),
        "adr15_text": adr15_path.read_text(encoding="utf-8"),
    }


@when(
    "evaluating workflow requirements for small fix/<slug> bugfixes "
    "that do not modify docs/architecture/ or add new Capabilities or Features"
)
def when_evaluating_exemption_requirements(exemption_context: dict[str, Any]) -> None:
    exemption_context["evaluated"] = True


@then(
    "small fix branches should be explicitly exempted from requiring a separate Docs-Only Review PR"
)
def then_small_fix_branches_exempt(exemption_context: dict[str, Any]) -> None:
    agents_text = exemption_context["agents_text"]
    adr15_text = exemption_context["adr15_text"]

    for text, name in [(agents_text, "AGENTS.md"), (adr15_text, "ADR 0015")]:
        assert "fix/" in text, f"{name} must mention fix/ branches"
        assert "exempt" in text.lower(), f"{name} must explicitly mention exemption"

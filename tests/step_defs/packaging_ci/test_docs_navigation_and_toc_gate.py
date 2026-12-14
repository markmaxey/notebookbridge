"""BDD step definitions for Feature 29.1: Folder READMEs, TOCs, and 3rd-Party Links."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when
from scripts.verify_docs_integrity import (
    audit_folder_readmes,
    audit_tables_of_contents,
    audit_third_party_links,
    run_all_checks,
)

FEATURE_FILE = "../../features/packaging_ci/docs_navigation_and_toc_gate.feature"
REPO_ROOT = Path(__file__).resolve().parents[3]


@scenario(
    FEATURE_FILE,
    "Every tracked functional directory has a README.md linked from its parent README",
)
def test_every_functional_directory_has_linked_readme() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Every non-trivial active Markdown document includes a Table of Contents",
)
def test_non_trivial_active_docs_include_toc() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "First mentions of registered third-party products hyperlink to official homepages",
)
def test_first_mentions_of_third_party_products_hyperlink() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Verification script fails cleanly when a folder README, TOC, or relative link is missing",
)
def test_verification_fails_on_missing_readme_toc_or_broken_link() -> None:
    pass


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("the repository workspace root and tracked functional directories excluding IDE metadata")
def given_repo_root(context: dict[str, Any]) -> None:
    context["root"] = REPO_ROOT


@when("running audit_folder_readmes across the repository")
def when_running_audit_folder_readmes(context: dict[str, Any]) -> None:
    context["readme_errors"] = audit_folder_readmes(context["root"])


@then("every functional directory should contain a README.md file")
def then_every_functional_dir_has_readme(context: dict[str, Any]) -> None:
    missing = [e for e in context["readme_errors"] if "missing README.md" in e]
    assert not missing, f"Directories missing README.md: {missing}"


@then(
    "every parent folder README.md should hyperlink to each child folder README.md "
    "with a description"
)
def then_parent_readme_links_to_child_readme(context: dict[str, Any]) -> None:
    errors: list[str] = context["readme_errors"]
    assert not errors, f"Folder README hierarchy violations: {errors}"


@given("all active Markdown documents outside docs/archive/ with at least 80 lines or 4 headings")
def given_active_docs_for_toc(context: dict[str, Any]) -> None:
    context["root"] = REPO_ROOT


@when("running audit_tables_of_contents across the repository")
def when_running_audit_tocs(context: dict[str, Any]) -> None:
    context["toc_errors"] = audit_tables_of_contents(context["root"])


@then("every qualifying active document should include a bulleted Table of Contents section")
def then_qualifying_docs_have_toc(context: dict[str, Any]) -> None:
    missing = [e for e in context["toc_errors"] if "Table of Contents" in e]
    assert not missing, f"Active docs missing Table of Contents: {missing}"


@then("every Table of Contents anchor link should resolve to a heading in that document")
def then_toc_anchors_resolve(context: dict[str, Any]) -> None:
    errors: list[str] = context["toc_errors"]
    assert not errors, f"TOC anchor violations: {errors}"


@given("the canonical third-party product homepage registry and active documentation files")
def given_third_party_registry(context: dict[str, Any]) -> None:
    context["root"] = REPO_ROOT


@when("running audit_third_party_links across active documentation")
def when_running_audit_third_party_links(context: dict[str, Any]) -> None:
    context["third_party_errors"] = audit_third_party_links(context["root"])


@then(
    "the first mention of each registered third-party product in an active document "
    "should link to its official homepage"
)
def then_third_party_first_mentions_linked(context: dict[str, Any]) -> None:
    errors: list[str] = context["third_party_errors"]
    assert not errors, f"Third-party link violations: {errors}"


@given(
    "a temporary repository copy missing a folder README.md, missing a TOC on a long document, "
    "or containing a broken relative link"
)
def given_broken_temp_repo(context: dict[str, Any], tmp_path: Path) -> None:
    repo = tmp_path / "broken_repo"
    (repo / "docs" / "sub").mkdir(parents=True)
    (repo / "src").mkdir(parents=True)
    (repo / "README.md").write_text(
        "# Root\n\n- [docs](docs/README.md) — Documentation hub\n"
        "- [src](src/README.md) — Source hub\n",
        encoding="utf-8",
    )
    (repo / "docs" / "README.md").write_text(
        "# Docs\n\n- [Broken](does_not_exist.md)\n",
        encoding="utf-8",
    )
    # docs/sub/ intentionally missing README.md
    (repo / "src" / "README.md").write_text("# Src\n\nSource files.\n", encoding="utf-8")
    long_doc = "\n".join(
        ["# Long Guide", "", "## Section A", "Text", "## Section B", "Text"]
        + [f"Line {i}" for i in range(90)]
    )
    (repo / "docs" / "long_guide.md").write_text(long_doc + "\n", encoding="utf-8")
    context["temp_repo"] = repo


@when("executing run_all_checks against the temporary repository")
def when_running_all_checks_temp_repo(context: dict[str, Any]) -> None:
    context["report"] = run_all_checks(context["temp_repo"])


@then("the integrity report should fail with descriptive errors identifying each violation")
def then_integrity_report_fails_descriptively(context: dict[str, Any]) -> None:
    report = context["report"]
    assert not report.passed
    joined = "\n".join(report.errors)
    assert "docs/sub" in joined
    assert "long_guide.md" in joined
    assert "does_not_exist.md" in joined

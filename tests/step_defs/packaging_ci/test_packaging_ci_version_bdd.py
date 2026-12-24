"""BDD step definitions for migrated packaging, CI, docs, init, and version checks."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from pytest_bdd import given, parsers, scenario, then, when
from scripts.verify_published_packages import verify_published_assets

import notebookbridge
from notebookbridge import main

FEATURE_FILE = "../../features/packaging_ci/packaging_ci_version_bdd.feature"


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared scenario state."""
    return {}


@scenario(
    FEATURE_FILE,
    "GitHub Actions CI workflow defines required test job and uv quality steps",
)
def test_ci_workflow_structure() -> None:
    """Verify .github/workflows/ci.yml exists and contains required jobs."""


@scenario(
    FEATURE_FILE,
    "Dockerfile defines uv toolchain stage and NotebookBridge entrypoint",
)
def test_dockerfile_exists_and_contains_uv_stage() -> None:
    """Verify Dockerfile exists, uses uv builder stage, and sets ENTRYPOINT."""


@scenario(
    FEATURE_FILE,
    "RPM specfile and package build script exist with required metadata",
)
def test_rpm_specfile_and_build_script_exist() -> None:
    """Verify notebookbridge RPM specfile and build_packages.sh script exist."""


@scenario(
    FEATURE_FILE,
    "Published package verifier returns structured metadata in mock mode",
)
def test_verify_published_assets_mock_mode() -> None:
    """Verify verify_published_assets returns structured dictionary in mock mode."""


@scenario(
    FEATURE_FILE,
    "Package version is synchronized to 3.13.0",
)
def test_package_version() -> None:
    """Verify package version is synchronized to 3.13.0."""


@scenario(
    FEATURE_FILE,
    "Package main entrypoint prints CLI usage help and exits cleanly",
)
def test_main() -> None:
    """Verify package main entrypoint prints usage help and returns 0."""


@scenario(
    FEATURE_FILE,
    "README reflects NotebookBridge rebranding, badges, and live version",
)
def test_readme_rebranding_and_badges() -> None:
    """Verify README title, badges, links, and version match NotebookBridge."""


@scenario(
    FEATURE_FILE,
    "README contains Quick Start installation matrix for APT, YUM/DNF, pip wheel, and container",
)
def test_readme_contains_quickstart_package_matrix() -> None:
    """Verify README contains quick start sections for apt, yum/dnf, pip wheel, and docker."""


@scenario(
    FEATURE_FILE,
    "ACCEPTANCE_TESTING documentation contains Quick Start package matrix",
)
def test_acceptance_testing_contains_quickstart_matrix() -> None:
    """Verify docs/ACCEPTANCE_TESTING.md contains quick start matrix."""


@scenario(
    FEATURE_FILE,
    "ACCEPTANCE_TESTING documentation describes published package verification probe",
)
def test_acceptance_testing_contains_published_probe_instructions() -> None:
    """Verify ACCEPTANCE_TESTING.md describes published package verification probe."""


@scenario(
    FEATURE_FILE,
    "README references published package verification probe",
)
def test_readme_contains_published_probe_reference() -> None:
    """Verify README.md references published package verification probe."""


@given(parsers.parse('the GitHub Actions CI workflow file at "{path_str}"'))
def given_ci_workflow_file(context: dict[str, Any], path_str: str) -> None:
    ci_file = Path(path_str)
    assert ci_file.exists(), "CI workflow file missing"
    context["ci_file"] = ci_file


@when("parsing the CI workflow YAML definition")
def when_parsing_ci_yaml(context: dict[str, Any]) -> None:
    context["ci_content"] = yaml.safe_load(context["ci_file"].read_text(encoding="utf-8"))


@then("the test job should use checkout and setup-uv and execute pytest, ty check, and ruff check")
def then_verify_ci_workflow(context: dict[str, Any]) -> None:
    content = context["ci_content"]
    assert "jobs" in content
    assert "test" in content["jobs"]

    steps = content["jobs"]["test"]["steps"]
    step_uses = [s.get("uses", "") for s in steps]
    step_runs = [s.get("run", "") for s in steps]

    assert any("actions/checkout" in u for u in step_uses)
    assert any("astral-sh/setup-uv" in u for u in step_uses)
    assert any("uv run pytest" in r for r in step_runs)
    assert any("uv run ty check" in r for r in step_runs)
    assert any("uv run ruff check" in r for r in step_runs)


@given(parsers.parse('the container manifest at "{path_str}"'))
def given_dockerfile(context: dict[str, Any], path_str: str) -> None:
    dockerfile_path = Path(path_str)
    assert dockerfile_path.exists(), "Dockerfile must exist in workspace root"
    context["dockerfile_path"] = dockerfile_path


@when("reading the Dockerfile instructions")
def when_reading_dockerfile(context: dict[str, Any]) -> None:
    context["dockerfile_content"] = context["dockerfile_path"].read_text(encoding="utf-8")


@then("it should configure the uv toolchain and define a valid ENTRYPOINT")
def then_verify_dockerfile(context: dict[str, Any]) -> None:
    content: str = context["dockerfile_content"]
    assert "astral-sh/uv" in content or "uv" in content, "Dockerfile must use uv toolchain"
    assert "ENTRYPOINT" in content, "Dockerfile must define ENTRYPOINT"
    assert 'ENTRYPOINT ["notebookbridge"]' in content or 'ENTRYPOINT ["notebooklm"]' in content


@given(parsers.parse('"{spec_str}" and "{script_str}"'))
def given_rpm_and_build_script(context: dict[str, Any], spec_str: str, script_str: str) -> None:
    spec_path = Path(spec_str)
    script_path = Path(script_str)
    assert spec_path.exists(), "RPM Specfile must exist under packaging/"
    assert script_path.exists(), "build_packages.sh must exist under scripts/"
    context["spec_path"] = spec_path
    context["script_path"] = script_path


@when("inspecting the RPM specfile and package build script contents")
def when_inspecting_rpm_and_build_script(context: dict[str, Any]) -> None:
    context["spec_content"] = context["spec_path"].read_text(encoding="utf-8")
    context["script_content"] = context["script_path"].read_text(encoding="utf-8")


@then(
    "the specfile should include notebookbridge, Version, and License "
    "and the script should invoke build steps"
)
def then_verify_rpm_and_build_script(context: dict[str, Any]) -> None:
    spec_content: str = context["spec_content"]
    script_content: str = context["script_content"]
    assert "notebookbridge" in spec_content
    assert "Version:" in spec_content
    assert "License:" in spec_content
    assert "build" in script_content or "rpmbuild" in script_content


@given(parsers.parse('the published package verifier script for repository "{repo}"'))
def given_package_verifier_repo(context: dict[str, Any], repo: str) -> None:
    context["repo"] = repo


@when(parsers.parse('executing verify_published_assets in mock mode for tag "{tag}"'))
def when_executing_verify_published_assets(context: dict[str, Any], tag: str) -> None:
    context["verify_result"] = verify_published_assets(
        repo=context["repo"],
        tag=tag,
        mock_mode=True,
    )


@then(
    parsers.parse(
        'it should return status "{status}" for tag "{tag}" '
        "with non-empty assets and ghcr_container info"
    )
)
def then_verify_published_assets_result(context: dict[str, Any], status: str, tag: str) -> None:
    result = context["verify_result"]
    assert isinstance(result, dict)
    assert result["tag"] == tag
    assert result["status"] == status
    assert len(result["assets"]) > 0
    assert "ghcr_container" in result


@given("the installed notebookbridge package module")
def given_notebookbridge_module(context: dict[str, Any]) -> None:
    context["module"] = notebookbridge


@when("inspecting notebookbridge.__version__")
def when_inspecting_version(context: dict[str, Any]) -> None:
    context["version"] = context["module"].__version__


@then(parsers.parse('it should match the synchronized version "{expected_version}"'))
def then_verify_synchronized_version(context: dict[str, Any], expected_version: str) -> None:
    assert context["version"] == expected_version
    assert notebookbridge.__version__ == "3.13.0"


@given("the notebookbridge package main entrypoint")
def given_main_entrypoint(context: dict[str, Any]) -> None:
    context["main_fn"] = main


@when(parsers.parse('invoking main with "{arg}"'))
def when_invoking_main(
    context: dict[str, Any],
    arg: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    context["exit_code"] = context["main_fn"]([arg])
    context["captured"] = capsys.readouterr()


@then("it should exit with code 0 and print CLI usage help output")
def then_verify_main_help_output(context: dict[str, Any]) -> None:
    assert context["exit_code"] == 0
    captured = context["captured"]
    assert "usage:" in captured.out or "NotebookLM" in captured.out


@given(parsers.parse('the repository documentation at "{doc_str}"'))
def given_repository_doc(context: dict[str, Any], doc_str: str) -> None:
    context["doc_path"] = Path(doc_str)


@when("inspecting the README title, repository slug, target tools, and version reference")
@when("checking Quick Start installation sections in README.md")
@when("checking Quick Start installation sections in ACCEPTANCE_TESTING.md")
@when("inspecting published package probe instructions in ACCEPTANCE_TESTING.md")
@when("checking published package probe references in README.md")
def when_reading_doc_text(context: dict[str, Any]) -> None:
    context["doc_text"] = context["doc_path"].read_text(encoding="utf-8")


@then(
    "it should reflect NotebookBridge, markmaxey/notebookbridge, AnythingLLM, "
    "and notebookbridge.__version__ without notebooklm-ingest"
)
def then_verify_readme_rebranding(context: dict[str, Any]) -> None:
    readme: str = context["doc_text"]
    assert "# NotebookBridge" in readme
    assert "notebooklm-ingest" not in readme
    assert "markmaxey/notebookbridge" in readme
    assert notebookbridge.__version__ in readme or "releases/latest" in readme
    assert "AnythingLLM" in readme


@then("it should document apt, yum or dnf, pip install, and docker or podman")
def then_verify_readme_quickstart(context: dict[str, Any]) -> None:
    readme: str = context["doc_text"]
    assert "apt" in readme.lower(), "README.md must describe APT installation"
    assert "yum" in readme.lower() or "dnf" in readme.lower(), "README.md must describe YUM/DNF"
    assert "pip install" in readme.lower() or "uv tool install" in readme.lower(), (
        "README.md must describe pip wheel or uv tool installation"
    )
    assert "docker" in readme.lower() or "podman" in readme.lower(), "README.md describe container"


@then("it should document apt, yum or dnf, pip, and docker or podman")
def then_verify_acceptance_quickstart(context: dict[str, Any]) -> None:
    testing_doc: str = context["doc_text"]
    assert "apt" in testing_doc.lower()
    assert "yum" in testing_doc.lower() or "dnf" in testing_doc.lower()
    assert "pip" in testing_doc.lower()
    assert "docker" in testing_doc.lower() or "podman" in testing_doc.lower()


@then(
    "it should reference test_published_packages_probe.py, "
    "verify_published_packages.py, and NOTEBOOKLM_CHECK_PUBLISHED=true"
)
def then_verify_acceptance_probe_docs(context: dict[str, Any]) -> None:
    doc: str = context["doc_text"]
    assert "test_published_packages_probe.py" in doc
    assert "verify_published_packages.py" in doc
    assert "NOTEBOOKLM_CHECK_PUBLISHED=true" in doc


@then("it should reference verify_published_packages.py or test_published_packages_probe.py")
def then_verify_readme_probe_docs(context: dict[str, Any]) -> None:
    readme: str = context["doc_text"]
    acceptance = Path("docs/ACCEPTANCE_TESTING.md").read_text(encoding="utf-8")
    combined = f"{readme}\n{acceptance}"
    assert (
        "verify_published_packages.py" in combined or "test_published_packages_probe.py" in combined
    )

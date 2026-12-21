"""BDD step definitions for macOS nightly PyInstaller --onedir smoke probe paths."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

_REPO_ROOT = Path(__file__).resolve().parents[3]
_WORKFLOWS_DIR = _REPO_ROOT / ".github" / "workflows"
_BARE_DIR_INVOCATION = re.compile(r"\./dist/notebookbridge(?![/\\]notebookbridge(?:\.exe)?)\b")


@pytest.fixture
def context() -> dict[str, Any]:
    """Provide isolated per-scenario state dictionary."""
    return {}


@scenario(
    "../../features/packaging_ci/macos_nightly_smoke_path.feature",
    "Every workflow smoke probe targets the --onedir executable instead of "
    "dist/notebookbridge directory",
)
def test_workflow_smoke_probes_use_onedir_executable() -> None:
    """Verify every workflow PyInstaller smoke probe targets the --onedir binary path."""


@given("all GitHub Actions workflow files under .github/workflows")
def given_workflow_files(context: dict[str, Any]) -> None:
    workflow_files = sorted(_WORKFLOWS_DIR.glob("*.yml"))
    assert workflow_files, f"No workflow files found under {_WORKFLOWS_DIR}"
    context["workflow_files"] = workflow_files


@when("the PyInstaller smoke probe commands are inspected")
def when_inspect_smoke_commands(context: dict[str, Any]) -> None:
    bare_hits: list[str] = []
    contents: dict[str, str] = {}
    for wf in context["workflow_files"]:
        text = wf.read_text(encoding="utf-8")
        contents[wf.name] = text
        for lineno, line in enumerate(text.splitlines(), start=1):
            if _BARE_DIR_INVOCATION.search(line):
                bare_hits.append(f"{wf.name}:{lineno}: {line.strip()}")
    context["bare_hits"] = bare_hits
    context["contents"] = contents


@then("no command invokes bare ./dist/notebookbridge without the executable filename")
def then_no_bare_dir_invocations(context: dict[str, Any]) -> None:
    bare_hits: list[str] = context["bare_hits"]
    assert not bare_hits, f"Found bare --onedir directory invocations: {bare_hits}"


@then(
    "the macOS nightly workflow runs both --help and gui --smoke-check on "
    "./dist/notebookbridge/notebookbridge"
)
def then_macos_nightly_runs_both_probes(context: dict[str, Any]) -> None:
    nightly_text = context["contents"]["ci_macos_nightly.yml"]
    assert "./dist/notebookbridge/notebookbridge --help" in nightly_text
    assert "./dist/notebookbridge/notebookbridge gui --smoke-check" in nightly_text

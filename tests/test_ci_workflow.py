"""Test GitHub Actions CI workflow structure."""

from pathlib import Path

import yaml

import notebookbridge  # noqa: F401


def test_ci_workflow_structure():
    """Verify .github/workflows/ci.yml exists and contains required jobs."""
    ci_file = Path(".github/workflows/ci.yml")
    assert ci_file.exists(), "CI workflow file missing"

    content = yaml.safe_load(ci_file.read_text())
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

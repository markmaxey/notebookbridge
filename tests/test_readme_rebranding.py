"""Test README rebranding and badge link integrity."""

from pathlib import Path

import notebookbridge  # noqa: F401


def test_readme_rebranding_and_badges():
    """Verify README title, badges, links, and version match NotebookBridge v2.3.0."""
    readme = Path("README.md").read_text()
    assert "# NotebookBridge" in readme
    assert "notebooklm-ingest" not in readme
    assert "markmaxey/notebookbridge" in readme
    assert "2.3.0" in readme
    assert "AnythingLLM" in readme

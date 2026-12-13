"""Test README rebranding and badge link integrity."""

from pathlib import Path

import notebookbridge


def test_readme_rebranding_and_badges():
    """Verify README title, badges, links, and version match NotebookBridge."""
    readme = Path("README.md").read_text()
    assert "# NotebookBridge" in readme
    assert "notebooklm-ingest" not in readme
    assert "markmaxey/notebookbridge" in readme
    assert notebookbridge.__version__ in readme
    assert "AnythingLLM" in readme

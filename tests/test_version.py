"""Version synchronization test."""

import notebookbridge


def test_package_version():
    """Verify package version is synchronized to 3.2.0."""
    assert notebookbridge.__version__ == "3.2.0"

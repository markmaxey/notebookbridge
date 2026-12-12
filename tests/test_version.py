"""Version synchronization test."""

import notebookbridge
import notebooklm


def test_package_version():
    """Verify package version is synchronized to 2.9.0."""
    assert notebookbridge.__version__ == "2.9.0"
    assert notebooklm.__version__ == "2.9.0"

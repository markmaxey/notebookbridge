"""Test package name migration and backwards-compatibility alias."""

import notebookbridge
import notebooklm


def test_package_alias_imports():
    """Verify notebookbridge import and notebooklm compatibility shim."""
    assert notebookbridge.__version__ == "2.5.0"
    assert notebooklm.__version__ == notebookbridge.__version__
    assert notebooklm.main == notebookbridge.main

"""Test package name migration and backwards-compatibility alias."""


def test_package_alias_imports():
    """Verify notebookbridge import and notebooklm compatibility shim."""
    import notebookbridge
    import notebooklm

    assert notebookbridge.__version__ == "2.3.0"
    assert notebooklm.__version__ == notebookbridge.__version__
    assert notebooklm.main == notebookbridge.main

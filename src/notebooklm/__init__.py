"""Backwards compatibility alias for notebookbridge."""

import sys

import notebookbridge as _nb

sys.modules["notebooklm"] = _nb
__version__ = getattr(_nb, "__version__", "2.3.0")
main = getattr(_nb, "main", None)

__all__ = ["__version__", "main"]

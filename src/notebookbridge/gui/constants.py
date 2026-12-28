"""Shared lightweight constants for NotebookBridge GUI modules."""

from __future__ import annotations

from typing import Final

IMAGE_EXTENSIONS: Final[frozenset[str]] = frozenset(
    {".png", ".jpg", ".jpeg", ".tiff", ".tif", ".bmp"}
)

__all__ = ["IMAGE_EXTENSIONS"]

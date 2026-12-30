"""Shared lightweight constants for NotebookBridge GUI modules."""

from __future__ import annotations

from typing import Final

IMAGE_EXTENSIONS: Final[frozenset[str]] = frozenset(
    {".png", ".jpg", ".jpeg", ".jfif", ".tiff", ".tif", ".bmp", ".webp"}
)
MEDIA_EXTENSIONS: Final[frozenset[str]] = frozenset({".mp3", ".wav", ".m4a", ".mp4"})
SUPPORTED_EXTENSIONS: Final[frozenset[str]] = (
    frozenset(
        {
            ".md",
            ".markdown",
            ".mkd",
            ".mdown",
            ".mkdn",
            ".txt",
            ".text",
            ".pdf",
            ".docx",
            ".pptx",
            ".xlsx",
            ".html",
            ".htm",
            ".xhtml",
            ".csv",
            ".json",
            ".rtf",
            ".epub",
        }
    )
    | MEDIA_EXTENSIONS
    | IMAGE_EXTENSIONS
)

__all__ = ["IMAGE_EXTENSIONS", "MEDIA_EXTENSIONS", "SUPPORTED_EXTENSIONS"]

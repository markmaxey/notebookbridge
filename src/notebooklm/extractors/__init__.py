"""Extractor modules for web scraping and content cleaning."""

from notebooklm.extractors.html_cleaner import clean_html_to_markdown, discover_rss_feeds
from notebooklm.extractors.parsers import (
    BaseParser,
    DocumentCorruptedError,
    DocxParser,
    HTMLParserStrategy,
    ParserError,
    PptxParser,
    TextParser,
    UnsupportedFormatError,
    XlsxParser,
)

__all__ = [
    "BaseParser",
    "DocumentCorruptedError",
    "DocxParser",
    "HTMLParserStrategy",
    "ParserError",
    "PptxParser",
    "TextParser",
    "UnsupportedFormatError",
    "XlsxParser",
    "clean_html_to_markdown",
    "discover_rss_feeds",
]

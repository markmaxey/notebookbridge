"""Extractor modules for web scraping and content cleaning."""

from notebooklm.extractors.html_cleaner import clean_html_to_markdown, discover_rss_feeds
from notebooklm.extractors.parsers import (
    BaseParser,
    DocumentCorruptedError,
    HTMLParserStrategy,
    ParserError,
    TextParser,
    UnsupportedFormatError,
)

__all__ = [
    "BaseParser",
    "DocumentCorruptedError",
    "HTMLParserStrategy",
    "ParserError",
    "TextParser",
    "UnsupportedFormatError",
    "clean_html_to_markdown",
    "discover_rss_feeds",
]

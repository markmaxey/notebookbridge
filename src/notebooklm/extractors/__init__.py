"""Extractor modules for web scraping and content cleaning."""

from notebooklm.extractors.html_cleaner import clean_html_to_markdown, discover_rss_feeds
from notebooklm.extractors.obsidian import ObsidianExporter
from notebooklm.extractors.parsers import (
    BaseParser,
    CompositeDocumentParser,
    DocumentCorruptedError,
    DocxParser,
    HTMLParserStrategy,
    ParserError,
    PDFParser,
    PptxParser,
    TextParser,
    UnsupportedFormatError,
    XlsxParser,
    parse_document,
)

__all__ = [
    "BaseParser",
    "CompositeDocumentParser",
    "DocumentCorruptedError",
    "DocxParser",
    "HTMLParserStrategy",
    "ObsidianExporter",
    "PDFParser",
    "ParserError",
    "PptxParser",
    "TextParser",
    "UnsupportedFormatError",
    "XlsxParser",
    "clean_html_to_markdown",
    "discover_rss_feeds",
    "parse_document",
]

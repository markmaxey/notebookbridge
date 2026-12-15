"""Extractor modules for web scraping, media transcripts, tables, and content cleaning."""

from notebookbridge.extractors.boilerplate_filter import BoilerplateFilter
from notebookbridge.extractors.html_cleaner import clean_html_to_markdown, discover_rss_feeds
from notebookbridge.extractors.media import MediaTranscriptExtractor
from notebookbridge.extractors.obsidian import ObsidianExporter
from notebookbridge.extractors.parsers import (
    BaseParser,
    CompositeDocumentParser,
    DocumentCorruptedError,
    DocxParser,
    DOCXParserStrategy,
    HTMLParserStrategy,
    ParserError,
    PDFParser,
    PptxParser,
    TextParser,
    UnsupportedFormatError,
    XlsxParser,
    parse_document,
)
from notebookbridge.extractors.recursive_url_crawler import (
    RecursiveUrlCrawler,
    canonicalize_url,
    extract_anchor_links,
)
from notebookbridge.extractors.tables import MarkdownTableConverter, TableExtractor

__all__ = [
    "BaseParser",
    "BoilerplateFilter",
    "CompositeDocumentParser",
    "DOCXParserStrategy",
    "DocumentCorruptedError",
    "DocxParser",
    "HTMLParserStrategy",
    "MarkdownTableConverter",
    "MediaTranscriptExtractor",
    "ObsidianExporter",
    "PDFParser",
    "ParserError",
    "PptxParser",
    "RecursiveUrlCrawler",
    "TableExtractor",
    "TextParser",
    "UnsupportedFormatError",
    "XlsxParser",
    "canonicalize_url",
    "clean_html_to_markdown",
    "discover_rss_feeds",
    "extract_anchor_links",
    "parse_document",
]

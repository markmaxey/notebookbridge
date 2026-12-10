"""Document parsing strategy hierarchy and base implementations."""

import hashlib
import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import ClassVar

from bs4 import BeautifulSoup

from notebooklm.domain.models import ContextMetadata, SourceDocument
from notebooklm.extractors.html_cleaner import clean_html_to_markdown

_MIN_PRINTABLE_ASCII = 32
_MAX_PATH_LEN = 4096


class ParserError(Exception):
    """Base exception for all document parser errors."""


class UnsupportedFormatError(ParserError):
    """Raised when an unsupported file format or extension is encountered."""


class DocumentCorruptedError(ParserError):
    """Raised when a document cannot be parsed due to corruption or syntax errors."""


def _sanitize_extracted_text(text: str) -> str:
    """Sanitize extracted document text by stripping control characters and base64 data URIs."""
    if not text:
        return ""
    # Strip base64 data URIs (e.g. data:image/png;base64,iVBORw0KGgo...)
    text = re.sub(
        r"data:image/[a-zA-Z0-9\+\-\.]+;base64,[A-Za-z0-9+/=]+",
        "[Embedded Image Omitted]",
        text,
    )
    # Strip null bytes and non-printable control characters except \n, \r, \t
    cleaned = []
    for char in text:
        code = ord(char)
        if char in ("\n", "\r", "\t") or code >= _MIN_PRINTABLE_ASCII:
            cleaned.append(char)
    return "".join(cleaned)


def _read_source_content(source: bytes | str | Path) -> tuple[str, str | None]:
    """Helper to read source input as text string and optional file stem."""
    if isinstance(source, Path):
        try:
            content = source.read_text(encoding="utf-8")
        except Exception as exc:
            msg = f"Failed to read file from path {source}"
            raise DocumentCorruptedError(msg) from exc
        else:
            return content, source.stem

    if isinstance(source, bytes):
        try:
            return source.decode("utf-8"), None
        except Exception as exc:
            msg = "Failed to decode bytes as UTF-8 text"
            raise DocumentCorruptedError(msg) from exc

    if isinstance(source, str):
        if len(source) < _MAX_PATH_LEN and "\n" not in source:
            path_obj = Path(source)
            if path_obj.is_file():
                try:
                    return path_obj.read_text(encoding="utf-8"), path_obj.stem
                except Exception as exc:
                    msg = f"Failed to read file from path {source}"
                    raise DocumentCorruptedError(msg) from exc
        return source, None

    msg = f"Unsupported source type: {type(source)}"
    raise ParserError(msg)


class BaseParser(ABC):
    """Abstract base class for document parsing strategies."""

    @abstractmethod
    def parse(
        self,
        source: bytes | str | Path,
        metadata: ContextMetadata | None = None,
    ) -> SourceDocument:
        """Parse source content into a SourceDocument."""

    @abstractmethod
    def supports(self, fmt: str) -> bool:
        """Check if this parser supports the given format extension or mime type."""


class TextParser(BaseParser):
    """Parser for plain text and Markdown files."""

    SUPPORTED_FORMATS: ClassVar[set[str]] = {
        "txt",
        "md",
        "markdown",
        "text",
        "text/plain",
        "text/markdown",
    }

    def supports(self, fmt: str) -> bool:
        if not fmt:
            return False
        cleaned_fmt = fmt.lstrip(".").lower().strip()
        return cleaned_fmt in self.SUPPORTED_FORMATS

    def parse(
        self,
        source: bytes | str | Path,
        metadata: ContextMetadata | None = None,
    ) -> SourceDocument:
        raw_text, stem = _read_source_content(source)
        cleaned_text = _sanitize_extracted_text(raw_text)

        title = metadata.title if metadata and metadata.title else ""
        if not title:
            # Try to extract title from first Markdown header or line
            for line in cleaned_text.splitlines():
                stripped = line.strip()
                if stripped.startswith("#"):
                    title = stripped.lstrip("#").strip()
                    break
                if stripped and not title:
                    title = stripped
                    break
            if not title and stem:
                title = stem
            if not title:
                title = "Untitled Document"

        if metadata is None:
            metadata = ContextMetadata(title=title)
        elif metadata.title != title:
            metadata = ContextMetadata(
                source_url=metadata.source_url,
                title=title,
                author=metadata.author,
                created_at=metadata.created_at,
                breadcrumbs=metadata.breadcrumbs,
            )

        doc_id = f"doc_{hashlib.sha256(cleaned_text.encode('utf-8')).hexdigest()[:12]}"
        return SourceDocument(
            id=doc_id,
            title=title,
            content=cleaned_text,
            metadata=metadata,
        )


class HTMLParserStrategy(BaseParser):
    """Parser strategy for HTML documents utilizing HTMLCleaner."""

    SUPPORTED_FORMATS: ClassVar[set[str]] = {
        "html",
        "htm",
        "xhtml",
        "text/html",
        "application/xhtml+xml",
    }

    def supports(self, fmt: str) -> bool:
        if not fmt:
            return False
        cleaned_fmt = fmt.lstrip(".").lower().strip()
        return cleaned_fmt in self.SUPPORTED_FORMATS

    def parse(
        self,
        source: bytes | str | Path,
        metadata: ContextMetadata | None = None,
    ) -> SourceDocument:
        raw_html, stem = _read_source_content(source)

        # Extract title tag from HTML if metadata title not set
        extracted_title = ""
        if raw_html and raw_html.strip():
            soup = BeautifulSoup(raw_html, "html.parser")
            title_tag = soup.find("title")
            if title_tag and title_tag.get_text():
                extracted_title = title_tag.get_text().strip()

        source_url = metadata.source_url if metadata else ""
        cleaned_markdown = clean_html_to_markdown(raw_html, url=source_url)
        sanitized_content = _sanitize_extracted_text(cleaned_markdown)

        title = metadata.title if metadata and metadata.title else extracted_title
        if not title and stem:
            title = stem
        if not title:
            title = "Untitled HTML Document"

        if metadata is None:
            metadata = ContextMetadata(source_url=source_url, title=title)
        elif metadata.title != title:
            metadata = ContextMetadata(
                source_url=metadata.source_url,
                title=title,
                author=metadata.author,
                created_at=metadata.created_at,
                breadcrumbs=metadata.breadcrumbs,
            )

        doc_id = f"doc_{hashlib.sha256(sanitized_content.encode('utf-8')).hexdigest()[:12]}"
        return SourceDocument(
            id=doc_id,
            title=title,
            content=sanitized_content,
            metadata=metadata,
        )

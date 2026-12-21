"""Document parsing strategy hierarchy and base implementations."""

import dataclasses
import hashlib
import io
import re
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, ClassVar

import docx.document
import openpyxl
import pdfplumber
from bs4 import BeautifulSoup
from docx.table import Table
from docx.text.paragraph import Paragraph
from pptx import Presentation

from notebookbridge.adapters.ocr_engine import OCREngineAdapter, OCRError
from notebookbridge.domain.exceptions import (
    DocumentCorruptedError,
    LegacyDocumentFormatError,
    ParserError,
    UnsupportedFormatError,
)
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.extractors.html_cleaner import clean_html_to_markdown

_MIN_PRINTABLE_ASCII = 32
_DEL_ASCII = 127
_MAX_PATH_LEN = 4096
_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_ZIP_MAGIC = b"\x50\x4b\x03\x04"
_WIN_DRIVE_PATH_RE = re.compile(r"^[A-Za-z]:[\\/]")
_KNOWN_FILE_EXTENSIONS = frozenset(
    {
        ".txt",
        ".md",
        ".markdown",
        ".text",
        ".html",
        ".htm",
        ".xhtml",
        ".xml",
        ".json",
        ".csv",
        ".pdf",
        ".doc",
        ".docx",
        ".ppt",
        ".pptx",
        ".xls",
        ".xlsx",
    }
)


def _looks_like_file_path(value: str) -> bool:
    """Return True if *value* looks like a local filesystem path rather than inline text."""
    stripped = value.strip()
    if (
        not stripped
        or len(stripped) >= _MAX_PATH_LEN
        or "\n" in stripped
        or "\r" in stripped
        or "<" in stripped
        or ">" in stripped
        or "://" in stripped
    ):
        return False
    if stripped.startswith(("/", "./", "../", "~/")) or _WIN_DRIVE_PATH_RE.match(stripped):
        return True
    if any(ch.isspace() for ch in stripped):
        return False
    return Path(stripped).suffix.lower() in _KNOWN_FILE_EXTENSIONS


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
    return re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)


def _read_str_source_content(source: str) -> tuple[str, str | None]:
    """Read a string source as a local file when it resolves or looks like a path."""
    if len(source) < _MAX_PATH_LEN and "\n" not in source:
        path_obj = Path(source)
        if path_obj.is_file():
            try:
                return path_obj.read_text(encoding="utf-8"), path_obj.stem
            except Exception as exc:
                msg = f"Failed to read file from path {source}"
                raise DocumentCorruptedError(msg) from exc
        if _looks_like_file_path(source):
            msg = f"File not found: {source}"
            raise FileNotFoundError(msg)
    return source, None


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
        return _read_str_source_content(source)

    msg = f"Unsupported source type: {type(source)}"
    raise ParserError(msg)


class BaseParser(ABC):
    """Abstract base class for document parsing strategies."""

    @abstractmethod
    def parse(
        self,
        source: bytes | str | Path,
        format_hint: str | None = None,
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
        format_hint: str | None = None,  # noqa: ARG002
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
        format_hint: str | None = None,  # noqa: ARG002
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

        if not sanitized_content.strip() and raw_html and raw_html.strip():
            fallback_text = BeautifulSoup(raw_html, "html.parser").get_text(
                separator="\n", strip=True
            )
            sanitized_content = _sanitize_extracted_text(fallback_text)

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


def _format_markdown_table(rows: list[list[str]]) -> str:
    """Format a 2D list of row strings into a Markdown table."""
    if not rows:
        return ""
    cleaned_rows = [
        [cell.strip().replace("\n", " ").replace("|", r"\|") for cell in row] for row in rows
    ]
    non_empty_rows = [r for r in cleaned_rows if any(cell for cell in r)]
    if not non_empty_rows:
        return ""
    max_cols = max(len(r) for r in non_empty_rows)
    if max_cols == 0:
        return ""
    padded_rows = [r + [""] * (max_cols - len(r)) for r in non_empty_rows]
    header = padded_rows[0]
    header_line = "| " + " | ".join(header) + " |"
    separator_line = "| " + " | ".join(["---"] * max_cols) + " |"
    data_lines = ["| " + " | ".join(r) + " |" for r in padded_rows[1:]]
    return "\n".join([header_line, separator_line, *data_lines])


def _get_binary_stream_and_stem(source: bytes | str | Path) -> tuple[io.BytesIO, str | None]:
    """Helper to convert input source to BytesIO binary stream and optional file stem."""
    if isinstance(source, Path):
        try:
            data = source.read_bytes()
        except Exception as exc:
            msg = f"Failed to read file from path {source}"
            raise DocumentCorruptedError(msg) from exc
        return io.BytesIO(data), source.stem

    if isinstance(source, bytes):
        return io.BytesIO(source), None

    if isinstance(source, str):
        if len(source) < _MAX_PATH_LEN and "\n" not in source:
            path_obj = Path(source)
            if path_obj.is_file():
                try:
                    data = path_obj.read_bytes()
                except Exception as exc:
                    msg = f"Failed to read file from path {source}"
                    raise DocumentCorruptedError(msg) from exc
                return io.BytesIO(data), path_obj.stem
        return io.BytesIO(source.encode("latin-1")), None

    msg = f"Unsupported source type: {type(source)}"
    raise ParserError(msg)


def _format_docx_paragraph(p: Paragraph) -> tuple[str, str]:
    """Extract markdown formatted line and optional title hint from a DOCX paragraph."""
    text = p.text.strip()
    if not text:
        return "", ""
    style_name = p.style.name if p.style else ""
    if style_name == "Title":
        return f"# {text}", text
    if style_name == "Subtitle":
        return f"## {text}", ""
    if style_name.startswith("Heading "):
        try:
            level = int(style_name.replace("Heading ", "").strip())
        except ValueError:
            return f"# {text}", text
        else:
            hashes = "#" * max(1, min(level, 6))
            return f"{hashes} {text}", text
    return text, ""


def _extract_docx_content(doc: docx.document.Document) -> tuple[str, str]:
    """Extract markdown content lines and title hint from a DOCX document."""
    extracted_lines: list[str] = []
    first_heading = ""
    for child in doc.element.body:
        if child.tag.endswith("p"):
            line, title_hint = _format_docx_paragraph(Paragraph(child, doc))
            if line:
                if title_hint and not first_heading:
                    first_heading = title_hint
                extracted_lines.append(line)
        elif child.tag.endswith("tbl"):
            t = Table(child, doc)
            rows = [[cell.text for cell in row.cells] for row in t.rows]
            tbl_md = _format_markdown_table(rows)
            if tbl_md:
                extracted_lines.append(tbl_md)
    return "\n\n".join(extracted_lines), first_heading


class DocxParser(BaseParser):
    """Parser for Microsoft Word (.docx) documents."""

    SUPPORTED_FORMATS: ClassVar[set[str]] = {
        "docx",
        "doc",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/msword",
    }

    def supports(self, fmt: str) -> bool:
        if not fmt:
            return False
        cleaned_fmt = fmt.lstrip(".").lower().strip()
        return cleaned_fmt in self.SUPPORTED_FORMATS

    def parse(
        self,
        source: bytes | str | Path,
        format_hint: str | None = None,  # noqa: ARG002
        metadata: ContextMetadata | None = None,
    ) -> SourceDocument:
        stream, stem = _get_binary_stream_and_stem(source)
        header = stream.read(len(_OLE2_MAGIC))
        stream.seek(0)
        if not header:
            msg = (
                "Document stream is empty (0 bytes) and may still be downloading. "
                "This error is retryable; wait for the download to finish and try again."
            )
            raise DocumentCorruptedError(msg)
        if header.startswith(_OLE2_MAGIC):
            raise LegacyDocumentFormatError
        if not header.startswith(_ZIP_MAGIC):
            msg = (
                "This Word document appears damaged or incomplete and cannot be opened. "
                "Please check the file or save a fresh copy as .docx and try again."
            )
            raise DocumentCorruptedError(msg)
        try:
            doc = docx.Document(stream)
            raw_text, first_heading = _extract_docx_content(doc)
            cleaned_text = _sanitize_extracted_text(raw_text)

            title = metadata.title if metadata and metadata.title else first_heading
            if not title and stem:
                title = stem
            if not title:
                title = "Untitled Word Document"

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
        except ParserError:
            raise
        except Exception as exc:
            msg = (
                "This Word document appears damaged or incomplete and cannot be opened. "
                "Please check the file or save a fresh copy as .docx and try again."
            )
            raise DocumentCorruptedError(msg) from exc


def _extract_pptx_shape_content(shape: object, slide_title: str) -> list[str]:
    """Extract text lines or tables from a PowerPoint shape."""
    lines: list[str] = []
    has_text_frame = getattr(shape, "has_text_frame", False)
    has_table = getattr(shape, "has_table", False)

    if has_text_frame:
        text_frame = getattr(shape, "text_frame", None)
        if text_frame:
            for paragraph in text_frame.paragraphs:
                text = paragraph.text.strip()
                if text and text != slide_title:
                    formatted = text if text.startswith(("- ", "* ")) else f"- {text}"
                    lines.append(formatted)
    elif has_table:
        table = getattr(shape, "table", None)
        if table:
            rows = [[cell.text for cell in row.cells] for row in table.rows]
            tbl_md = _format_markdown_table(rows)
            if tbl_md:
                lines.append(tbl_md)
    return lines


def _extract_pptx_content(prs: object) -> tuple[str, str]:
    """Extract markdown content and title hint from a PPTX presentation."""
    extracted_sections: list[str] = []
    first_title = ""
    slides = getattr(prs, "slides", [])
    for idx, slide in enumerate(slides, start=1):
        slide_lines: list[str] = []
        slide_title = ""
        shapes = getattr(slide, "shapes", [])
        title_shape = getattr(shapes, "title", None)
        if title_shape and getattr(title_shape, "text", None):
            slide_title = title_shape.text.strip()

        if slide_title:
            slide_lines.append(f"# Slide {idx}: {slide_title}")
            if not first_title:
                first_title = slide_title
        else:
            slide_lines.append(f"# Slide {idx}")

        for shape in shapes:
            if title_shape and shape == title_shape:
                continue
            slide_lines.extend(_extract_pptx_shape_content(shape, slide_title))

        extracted_sections.append("\n".join(slide_lines))
    return "\n\n".join(extracted_sections), first_title


class PptxParser(BaseParser):
    """Parser for Microsoft PowerPoint (.pptx) presentations."""

    SUPPORTED_FORMATS: ClassVar[set[str]] = {
        "pptx",
        "ppt",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/vnd.ms-powerpoint",
    }

    def supports(self, fmt: str) -> bool:
        if not fmt:
            return False
        cleaned_fmt = fmt.lstrip(".").lower().strip()
        return cleaned_fmt in self.SUPPORTED_FORMATS

    def parse(
        self,
        source: bytes | str | Path,
        format_hint: str | None = None,  # noqa: ARG002
        metadata: ContextMetadata | None = None,
    ) -> SourceDocument:
        stream, stem = _get_binary_stream_and_stem(source)
        try:
            prs = Presentation(stream)
            raw_text, first_title = _extract_pptx_content(prs)
            cleaned_text = _sanitize_extracted_text(raw_text)

            title = metadata.title if metadata and metadata.title else first_title
            if not title and stem:
                title = stem
            if not title:
                title = "Untitled Presentation"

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
        except ParserError:
            raise
        except Exception as exc:
            msg = "Failed to parse PPTX presentation"
            raise DocumentCorruptedError(msg) from exc


def _extract_xlsx_content(wb: openpyxl.Workbook) -> tuple[str, str]:
    """Extract markdown tabular content and title hint from an XLSX workbook."""
    sheet_blocks: list[str] = []
    first_sheet_title = ""
    for sheet in wb.worksheets:
        if sheet.sheet_state != "visible":
            continue
        rows: list[list[str]] = []
        for row in sheet.iter_rows(values_only=True):
            row_strs = [str(cell) if cell is not None else "" for cell in row]
            if any(cell.strip() for cell in row_strs):
                rows.append(row_strs)

        if rows:
            if not first_sheet_title:
                first_sheet_title = sheet.title
            tbl_md = _format_markdown_table(rows)
            sheet_block = f"## {sheet.title}\n\n{tbl_md}"
            sheet_blocks.append(sheet_block)
    return "\n\n".join(sheet_blocks), first_sheet_title


class XlsxParser(BaseParser):
    """Parser for Microsoft Excel (.xlsx) workbooks."""

    SUPPORTED_FORMATS: ClassVar[set[str]] = {
        "xlsx",
        "xlsm",
        "xltx",
        "xltm",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/vnd.ms-excel",
    }

    def supports(self, fmt: str) -> bool:
        if not fmt:
            return False
        cleaned_fmt = fmt.lstrip(".").lower().strip()
        return cleaned_fmt in self.SUPPORTED_FORMATS

    def parse(
        self,
        source: bytes | str | Path,
        format_hint: str | None = None,  # noqa: ARG002
        metadata: ContextMetadata | None = None,
    ) -> SourceDocument:
        stream, stem = _get_binary_stream_and_stem(source)
        try:
            wb = openpyxl.load_workbook(stream, data_only=True)
            raw_text, first_sheet_title = _extract_xlsx_content(wb)
            cleaned_text = _sanitize_extracted_text(raw_text)

            title = metadata.title if metadata and metadata.title else first_sheet_title
            if not title and stem:
                title = stem
            if not title:
                title = "Untitled Workbook"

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
        except ParserError:
            raise
        except Exception as exc:
            msg = "Failed to parse XLSX workbook"
            raise DocumentCorruptedError(msg) from exc


class PDFParser(BaseParser):
    """Parser for Portable Document Format (.pdf) files."""

    SUPPORTED_FORMATS: ClassVar[set[str]] = {
        "pdf",
        "application/pdf",
    }

    def __init__(
        self,
        ocr_adapter: OCREngineAdapter | None = None,
        enable_ocr_fallback: bool = True,  # noqa: FBT001, FBT002
    ) -> None:
        self.ocr_adapter = ocr_adapter
        self.enable_ocr_fallback = enable_ocr_fallback

    def supports(self, fmt: str) -> bool:
        if not fmt:
            return False
        cleaned_fmt = fmt.lstrip(".").lower().strip()
        return cleaned_fmt in self.SUPPORTED_FORMATS

    def _extract_pages_via_ocr(self, pages: list[Any]) -> list[str]:
        """Render PDF pages to PNG bytes and extract text via OCREngineAdapter."""
        adapter = self.ocr_adapter if self.ocr_adapter is not None else OCREngineAdapter()
        ocr_pages: list[str] = []
        for idx, page in enumerate(pages, start=1):
            to_image = getattr(page, "to_image", None)
            if to_image is None:
                continue
            page_image = to_image(resolution=150)
            pil_image = getattr(page_image, "original", None)
            if pil_image is None:
                continue
            buf = io.BytesIO()
            pil_image.save(buf, format="PNG")
            ocr_text = adapter.extract_text(buf.getvalue())
            stripped = ocr_text.strip() if ocr_text else ""
            if stripped:
                ocr_pages.append(f"## Page {idx}\n\n{stripped}")
        return ocr_pages

    def _build_pdf_metadata(
        self,
        metadata: ContextMetadata | None,
        title: str,
        *,
        ocr_applied: bool,
    ) -> ContextMetadata:
        """Build or update ContextMetadata while preserving existing provenance fields."""
        notice = "OCR ran locally via Tesseract." if ocr_applied else ""
        if metadata is None:
            return ContextMetadata(
                title=title,
                ocr_applied=ocr_applied,
                jit_fallback_notice=notice,
            )

        replace_kwargs: dict[str, Any] = {}
        if metadata.title != title:
            replace_kwargs["title"] = title
        if ocr_applied:
            replace_kwargs["ocr_applied"] = True
            if not metadata.jit_fallback_notice:
                replace_kwargs["jit_fallback_notice"] = notice
        if replace_kwargs:
            return dataclasses.replace(metadata, **replace_kwargs)
        return metadata

    def _resolve_pdf_title(
        self,
        pdf: object,
        metadata: ContextMetadata | None,
        stem: str | None,
    ) -> str:
        """Resolve document title from metadata, PDF info dict, file stem, or default."""
        pdf_meta_title = ""
        pdf_metadata = getattr(pdf, "metadata", None)
        if isinstance(pdf_metadata, dict):
            pdf_meta_title = str(
                pdf_metadata.get("Title") or pdf_metadata.get("title") or ""
            ).strip()
        title = metadata.title if metadata and metadata.title else pdf_meta_title
        if not title and stem:
            title = stem
        return title or "Untitled PDF Document"

    def parse(
        self,
        source: bytes | str | Path,
        format_hint: str | None = None,  # noqa: ARG002
        metadata: ContextMetadata | None = None,
    ) -> SourceDocument:
        stream, stem = _get_binary_stream_and_stem(source)
        try:
            with pdfplumber.open(stream) as pdf:
                extracted_pages: list[str] = []
                for idx, page in enumerate(pdf.pages, start=1):
                    page_text = page.extract_text() or ""
                    stripped = page_text.strip()
                    if stripped:
                        extracted_pages.append(f"## Page {idx}\n\n{stripped}")

                ocr_applied = False
                if not extracted_pages and self.enable_ocr_fallback and pdf.pages:
                    try:
                        ocr_pages = self._extract_pages_via_ocr(list(pdf.pages))
                    except OCRError:
                        ocr_pages = []
                    if ocr_pages:
                        extracted_pages = ocr_pages
                        ocr_applied = True

                raw_content = "\n\n".join(extracted_pages)
                sanitized_content = _sanitize_extracted_text(raw_content)
                title = self._resolve_pdf_title(pdf, metadata, stem)
                resolved_meta = self._build_pdf_metadata(
                    metadata,
                    title,
                    ocr_applied=ocr_applied,
                )

                doc_id = f"doc_{hashlib.sha256(sanitized_content.encode('utf-8')).hexdigest()[:12]}"
                return SourceDocument(
                    id=doc_id,
                    title=title,
                    content=sanitized_content,
                    metadata=resolved_meta,
                )
        except ParserError:
            raise
        except Exception as exc:
            msg = "Failed to parse PDF document"
            raise DocumentCorruptedError(msg) from exc


class CompositeDocumentParser(BaseParser):
    """Composite parser that auto-detects format and dispatches strategy."""

    def __init__(self, parsers: list[BaseParser] | None = None) -> None:
        self._parsers: list[BaseParser]
        if parsers is not None:
            self._parsers = list(parsers)
        else:
            self._parsers = [
                TextParser(),
                HTMLParserStrategy(),
                DocxParser(),
                PptxParser(),
                XlsxParser(),
                PDFParser(),
            ]

    def register(self, parser: BaseParser) -> None:
        """Register a new parser strategy at the front of the parser list."""
        self._parsers.insert(0, parser)

    def supports(self, fmt: str) -> bool:
        if not fmt:
            return False
        return any(p.supports(fmt) for p in self._parsers)

    def _detect_format(
        self,
        source: bytes | str | Path,
        format_hint: str | None = None,
    ) -> str | None:
        """Helper to determine candidate format extension from hint or source path."""
        if format_hint and format_hint.strip():
            return format_hint.strip()

        if isinstance(source, Path):
            return source.suffix.lstrip(".")

        if isinstance(source, str) and len(source) < _MAX_PATH_LEN and "\n" not in source:
            path_obj = Path(source)
            if path_obj.suffix and path_obj.is_file():
                return path_obj.suffix.lstrip(".")

        return None

    def _fallback_parse_str(
        self,
        source: str,
        metadata: ContextMetadata | None = None,
    ) -> SourceDocument:
        lowered = source.strip().lower()
        fmt = "html" if lowered.startswith(("<html", "<!doctype html", "<head", "<body")) else "txt"
        for parser in self._parsers:
            if parser.supports(fmt):
                return parser.parse(source, metadata=metadata)
        msg = f"Unsupported fallback format: {fmt}"
        raise UnsupportedFormatError(msg)

    def _fallback_parse_bytes(
        self,
        source: bytes,
        metadata: ContextMetadata | None = None,
    ) -> SourceDocument:
        try:
            decoded = source.decode("utf-8")
        except UnicodeDecodeError as exc:
            msg = "Cannot auto-detect format for non-UTF8 raw bytes without format_hint"
            raise UnsupportedFormatError(msg) from exc

        return self._fallback_parse_str(decoded, metadata=metadata)

    def parse(
        self,
        source: bytes | str | Path,
        format_hint: str | None = None,
        metadata: ContextMetadata | None = None,
    ) -> SourceDocument:
        candidate_format = self._detect_format(source, format_hint=format_hint)

        if candidate_format:
            for parser in self._parsers:
                if parser.supports(candidate_format):
                    return parser.parse(source, metadata=metadata)
            msg = f"Unsupported format or extension: {candidate_format}"
            raise UnsupportedFormatError(msg)

        if isinstance(source, str):
            return self._fallback_parse_str(source, metadata=metadata)

        if isinstance(source, bytes):
            return self._fallback_parse_bytes(source, metadata=metadata)

        msg = "Unsupported format or extension: unknown"
        raise UnsupportedFormatError(msg)


def parse_document(
    source: bytes | str | Path,
    format_hint: str | None = None,
    metadata: ContextMetadata | None = None,
) -> SourceDocument:
    """Parse a document using CompositeDocumentParser auto-detection."""
    return CompositeDocumentParser().parse(source, format_hint=format_hint, metadata=metadata)


DOCXParserStrategy = DocxParser

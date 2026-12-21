"""Document parsing strategy hierarchy and base implementations."""

import dataclasses
import hashlib
import io
import logging
import re
import zipfile
from abc import ABC, abstractmethod
from collections.abc import Sequence
from pathlib import Path
from typing import Any, ClassVar, Protocol
from xml.etree import ElementTree as ET

try:
    from charset_normalizer import from_bytes as _detect_bytes_encoding
except ImportError:  # pragma: no cover - optional runtime fallback
    _detect_bytes_encoding = None  # type: ignore[assignment]

import docx.document
import openpyxl
import pdfplumber
from bs4 import BeautifulSoup
from docx.table import Table
from docx.text.paragraph import Paragraph
from pptx import Presentation

from notebookbridge.adapters.ocr_engine import (
    ImagePreprocessingOptions,
    OCREngineAdapter,
    OCRError,
)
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
_PDF_LOW_YIELD_CHAR_THRESHOLD = 80
_PDF_OCR_DPI = 200
_MIN_OUTLINE_TUPLE_LEN = 2
_MONOSPACE_FONTS = frozenset(
    {"consolas", "courier", "courier new", "menlo", "monaco", "monospace", "fira code"}
)
_W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_R_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_WP_NS = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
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


def _is_existing_file(path_obj: Path) -> bool:
    """Return True if *path_obj* exists and is a regular file, guarding OS/null-byte errors."""
    try:
        return path_obj.is_file()
    except (OSError, ValueError):
        return False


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
    if stripped.startswith(("/", "./", "../", "~/", "\\\\")) or _WIN_DRIVE_PATH_RE.match(stripped):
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


def _decode_text_bytes(raw: bytes) -> str:
    """Decode raw text/HTML bytes trying UTF-8, detected legacy charset, then replacement."""
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        if _detect_bytes_encoding is not None:
            best = _detect_bytes_encoding(raw).best()
            if best is not None:
                return str(best)
        return raw.decode("utf-8", errors="replace")


def _read_str_source_content(source: str) -> tuple[str, str | None]:
    """Read a string source as a local file when it resolves or looks like a path."""
    if len(source) < _MAX_PATH_LEN and "\n" not in source:
        path_obj = Path(source)
        if _is_existing_file(path_obj):
            try:
                return _decode_text_bytes(path_obj.read_bytes()), path_obj.stem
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
            content = _decode_text_bytes(source.read_bytes())
        except Exception as exc:
            msg = f"Failed to read file from path {source}"
            raise DocumentCorruptedError(msg) from exc
        else:
            return content, source.stem

    if isinstance(source, bytes):
        try:
            return _decode_text_bytes(source), None
        except Exception as exc:
            msg = "Failed to decode bytes as text"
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
        "json",
        "text",
        "text/plain",
        "text/markdown",
        "application/json",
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
        [
            cell.strip()
            .replace("\r\n", " ")
            .replace("\r", " ")
            .replace("\n", " ")
            .replace("|", r"\|")
            for cell in row
        ]
        for row in rows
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
            if _is_existing_file(path_obj):
                try:
                    data = path_obj.read_bytes()
                except Exception as exc:
                    msg = f"Failed to read file from path {source}"
                    raise DocumentCorruptedError(msg) from exc
                return io.BytesIO(data), path_obj.stem
            if _looks_like_file_path(source):
                msg = f"File not found: {source}"
                raise FileNotFoundError(msg)
        return io.BytesIO(source.encode("latin-1")), None

    msg = f"Unsupported source type: {type(source)}"
    raise ParserError(msg)


class _XmlElement(Protocol):
    """Structural protocol covering lxml and stdlib ElementTree elements."""

    text: str | None

    def find(self, path: str) -> "_XmlElement | None": ...
    def findall(self, path: str) -> Sequence["_XmlElement"]: ...
    def get(self, key: str, default: str | None = None) -> str | None: ...


def _extract_docx_run_image_captions(run_el: _XmlElement) -> list[str]:
    """Extract alt-text captions from wp:docPr elements inside a DOCX run."""
    captions: list[str] = []
    for doc_pr in run_el.findall(f".//{_WP_NS}docPr"):
        descr = (doc_pr.get("descr") or "").strip()
        title = (doc_pr.get("title") or "").strip()
        label = f"{title}: {descr}" if (descr and title and title != descr) else (descr or title)
        if label:
            captions.append(f"[Image: {label}]")
    return captions


def _docx_rpr_flag(rpr: _XmlElement, tag: str) -> bool:
    """Return True if a DOCX run-property boolean flag (b/i) is enabled."""
    el = rpr.find(f"{_W_NS}{tag}")
    return el is not None and (el.get(f"{_W_NS}val", "true") or "true") not in {"0", "false"}


def _docx_rpr_is_monospace(rpr: _XmlElement) -> bool:
    """Return True if a DOCX run specifies a known monospace font."""
    rfonts = rpr.find(f"{_W_NS}rFonts")
    if rfonts is None:
        return False
    return any(
        (rfonts.get(f"{_W_NS}{attr}") or "").strip().lower() in _MONOSPACE_FONTS
        for attr in ("ascii", "hAnsi", "cs")
    )


def _format_docx_run_emphasis(core: str, rpr: _XmlElement | None) -> str:
    """Wrap trimmed DOCX run text with Markdown emphasis or inline code markers."""
    if rpr is None:
        return core
    if _docx_rpr_is_monospace(rpr):
        return f"`{core}`"
    is_bold = _docx_rpr_flag(rpr, "b")
    is_italic = _docx_rpr_flag(rpr, "i")
    if is_bold and is_italic:
        return f"***{core}***"
    if is_bold:
        return f"**{core}**"
    if is_italic:
        return f"*{core}*"
    return core


def _extract_docx_run_markdown(run_el: _XmlElement) -> str:
    """Format a single w:r XML element preserving bold, italic, code, and image alt-text."""
    parts = _extract_docx_run_image_captions(run_el)
    text_chunks = [t.text for t in run_el.findall(f"{_W_NS}t") if t.text]
    if not text_chunks:
        return "".join(parts)

    raw_text = "".join(text_chunks)
    core = raw_text.strip()
    if not core:
        parts.append(raw_text)
        return "".join(parts)

    leading_len = len(raw_text) - len(raw_text.lstrip())
    trailing_len = len(raw_text) - len(raw_text.rstrip())
    leading = raw_text[:leading_len]
    trailing = raw_text[len(raw_text) - trailing_len :] if trailing_len else ""
    styled = _format_docx_run_emphasis(core, run_el.find(f"{_W_NS}rPr"))
    parts.append(f"{leading}{styled}{trailing}")
    return "".join(parts)


def _extract_docx_paragraph_rich_text(p: Paragraph) -> str:
    """Extract paragraph text retaining hyperlinks, inline formatting, and image alt-text."""
    part = getattr(p, "part", None)
    rels = getattr(part, "rels", {}) if part is not None else {}
    chunks: list[str] = []
    for child in p._p:  # noqa: SLF001
        if child.tag == f"{_W_NS}r":
            chunks.append(_extract_docx_run_markdown(child))
        elif child.tag == f"{_W_NS}hyperlink":
            rid = child.get(f"{_R_NS}id") or ""
            link_text = "".join(t.text for t in child.findall(f".//{_W_NS}t") if t.text).strip()
            rel = rels.get(rid) if rid and isinstance(rels, dict) else None
            target = str(getattr(rel, "target_ref", "") or "").strip() if rel is not None else ""
            if link_text and target:
                chunks.append(f"[{link_text}]({target})")
            elif link_text:
                chunks.append(link_text)
    return "".join(chunks).strip()


def _format_docx_heading(style_name: str, text: str) -> tuple[str, str] | None:
    """Format a DOCX Title, Subtitle, or Heading paragraph, or return None."""
    if style_name == "Title":
        return f"# {text}", text
    if style_name == "Subtitle":
        return f"## {text}", ""
    if not style_name.startswith("Heading "):
        return None
    try:
        level = int(style_name.replace("Heading ", "").strip())
    except ValueError:
        return f"# {text}", text
    hashes = "#" * max(1, min(level, 6))
    return f"{hashes} {text}", text


def _format_docx_list_item(p: Paragraph, style_name: str, text: str) -> str:
    """Prefix DOCX bullet or numbered list paragraphs with Markdown list markers."""
    style_lower = style_name.lower()
    has_num_pr = p._p.find(f".//{_W_NS}numPr") is not None  # noqa: SLF001
    if "list bullet" in style_lower and not text.startswith(("- ", "* ")):
        return f"- {text}"
    if ("list number" in style_lower or has_num_pr) and not re.match(r"^\d+[.)]\s", text):
        return f"1. {text}"
    return text


def _format_docx_paragraph(p: Paragraph) -> tuple[str, str]:
    """Extract markdown formatted line and optional title hint from a DOCX paragraph."""
    text = _extract_docx_paragraph_rich_text(p) or p.text.strip()
    if not text:
        return "", ""
    style_name = p.style.name if p.style else ""
    heading = _format_docx_heading(style_name, text)
    if heading is not None:
        return heading
    return _format_docx_list_item(p, style_name, text), ""


def _extract_docx_notes_xml(raw_bytes: bytes, member_name: str, element_tag: str) -> list[str]:
    """Extract footnote or endnote entries from a DOCX ZIP XML member."""
    if not raw_bytes:
        return []
    notes: list[str] = []
    try:
        with zipfile.ZipFile(io.BytesIO(raw_bytes), "r") as zf:
            if member_name not in zf.namelist():
                return []
            root = ET.fromstring(zf.read(member_name))  # noqa: S314
    except Exception:  # noqa: BLE001
        return []

    for note_el in root.findall(f"{_W_NS}{element_tag}"):
        note_id = (note_el.get(f"{_W_NS}id") or "").strip()
        if note_id in {"-1", "0"}:
            continue
        texts = [t.text for t in note_el.findall(f".//{_W_NS}t") if t.text]
        joined = "".join(texts).strip()
        if joined:
            prefix = f"[{note_id}] " if note_id else ""
            notes.append(f"- {prefix}{joined}")
    return notes


def _extract_docx_headers_footers(doc: docx.document.Document) -> tuple[list[str], list[str]]:
    """Collect deduplicated non-empty header and footer lines across DOCX sections."""
    headers: list[str] = []
    footers: list[str] = []
    seen_h: set[str] = set()
    seen_f: set[str] = set()
    for section in getattr(doc, "sections", []):
        header = getattr(section, "header", None)
        if header is not None:
            for p in getattr(header, "paragraphs", []):
                t = p.text.strip()
                if t and t not in seen_h:
                    seen_h.add(t)
                    headers.append(t)
        footer = getattr(section, "footer", None)
        if footer is not None:
            for p in getattr(footer, "paragraphs", []):
                t = p.text.strip()
                if t and t not in seen_f:
                    seen_f.add(t)
                    footers.append(t)
    return headers, footers


def _extract_docx_body_blocks(doc: docx.document.Document) -> tuple[list[str], str]:
    """Extract ordered Markdown paragraph and table blocks from a DOCX body."""
    lines: list[str] = []
    first_heading = ""
    for child in doc.element.body:
        if child.tag.endswith("p"):
            line, title_hint = _format_docx_paragraph(Paragraph(child, doc))
            if line:
                if title_hint and not first_heading:
                    first_heading = title_hint
                lines.append(line)
        elif child.tag.endswith("tbl"):
            t = Table(child, doc)
            rows = [[cell.text for cell in row.cells] for row in t.rows]
            tbl_md = _format_markdown_table(rows)
            if tbl_md:
                lines.append(tbl_md)
    return lines, first_heading


def _extract_docx_content(
    doc: docx.document.Document,
    raw_bytes: bytes = b"",
) -> tuple[str, str]:
    """Extract markdown content lines and title hint from a DOCX document."""
    extracted_lines: list[str] = []
    headers, footers = _extract_docx_headers_footers(doc)
    if headers:
        extracted_lines.append("\n".join(headers))

    body_lines, first_heading = _extract_docx_body_blocks(doc)
    extracted_lines.extend(body_lines)

    for member_name, element_tag, heading in (
        ("word/footnotes.xml", "footnote", "## Footnotes"),
        ("word/endnotes.xml", "endnote", "## Endnotes"),
    ):
        notes = _extract_docx_notes_xml(raw_bytes, member_name, element_tag)
        if notes:
            extracted_lines.append(f"{heading}\n\n" + "\n".join(notes))

    if footers:
        extracted_lines.append("\n".join(footers))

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
            raw_bytes = stream.read()
            stream.seek(0)
            doc = docx.Document(stream)
            raw_text, first_heading = _extract_docx_content(doc, raw_bytes=raw_bytes)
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


def _extract_pptx_chart_title(chart: object) -> str | None:
    """Return formatted chart title line when present on a PPTX chart."""
    try:
        if not getattr(chart, "has_title", False):
            return None
        title_obj = getattr(chart, "chart_title", None)
        tf = getattr(title_obj, "text_frame", None) if title_obj is not None else None
        title_text = (getattr(tf, "text", "") or "").strip() if tf is not None else ""
    except Exception:  # noqa: BLE001
        return None
    else:
        return f"Chart: {title_text}" if title_text else None


def _extract_pptx_plot_lines(plot: object) -> list[str]:
    """Extract category/value series lines from a single PPTX chart plot."""
    lines: list[str] = []
    categories = [
        label
        for cat in (getattr(plot, "categories", []) or [])
        if (label := str(getattr(cat, "label", cat)).strip())
    ]
    for series in getattr(plot, "series", []) or []:
        s_name = str(getattr(series, "name", "") or "").strip()
        values = [str(v) for v in (getattr(series, "values", []) or [])]
        prefix = f"- {s_name}: " if s_name else "- "
        if categories and len(categories) == len(values):
            pairs = ", ".join(f"{cat}: {val}" for cat, val in zip(categories, values, strict=True))
            lines.append(f"{prefix}{pairs}")
        elif values:
            lines.append(f"{prefix}{', '.join(values)}")
    return lines


def _extract_pptx_chart_content(chart: object) -> list[str]:
    """Extract chart title, categories, and series data labels from a PPTX chart."""
    lines: list[str] = []
    title_line = _extract_pptx_chart_title(chart)
    if title_line:
        lines.append(title_line)
    try:
        for plot in getattr(chart, "plots", []) or []:
            lines.extend(_extract_pptx_plot_lines(plot))
    except Exception as exc:  # noqa: BLE001
        logging.getLogger(__name__).debug("Skipping unreadable PPTX chart plot: %s", exc)
    return lines


def _extract_pptx_text_frame_lines(text_frame: object, slide_title: str) -> list[str]:
    """Extract non-empty bullet lines from a PPTX text frame, skipping the slide title."""
    if not text_frame:
        return []
    lines: list[str] = []
    for paragraph in getattr(text_frame, "paragraphs", []):
        text = paragraph.text.strip()
        if text and text != slide_title:
            lines.append(text if text.startswith(("- ", "* ")) else f"- {text}")
    return lines


def _extract_pptx_shape_content(shape: object, slide_title: str) -> list[str]:
    """Extract text lines, tables, charts, and grouped shapes from a PowerPoint shape."""
    if getattr(shape, "has_text_frame", False):
        return _extract_pptx_text_frame_lines(getattr(shape, "text_frame", None), slide_title)
    if getattr(shape, "has_table", False):
        table = getattr(shape, "table", None)
        if table:
            rows = [[cell.text for cell in row.cells] for row in table.rows]
            tbl_md = _format_markdown_table(rows)
            return [tbl_md] if tbl_md else []
        return []
    if getattr(shape, "has_chart", False):
        chart = getattr(shape, "chart", None)
        return _extract_pptx_chart_content(chart) if chart is not None else []
    child_shapes = getattr(shape, "shapes", None)
    if child_shapes is not None:
        lines: list[str] = []
        for child in child_shapes:
            lines.extend(_extract_pptx_shape_content(child, slide_title))
        return lines
    return []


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

        if getattr(slide, "has_notes_slide", False):
            try:
                notes_slide = getattr(slide, "notes_slide", None)
                notes_tf = (
                    getattr(notes_slide, "notes_text_frame", None)
                    if notes_slide is not None
                    else None
                )
                notes_text = (
                    (getattr(notes_tf, "text", "") or "").strip() if notes_tf is not None else ""
                )
                if notes_text:
                    slide_lines.append(f"Notes: {notes_text}")
            except Exception as exc:  # noqa: BLE001
                logging.getLogger(__name__).debug("Skipping unreadable PPTX notes slide: %s", exc)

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


def _extract_xlsx_cell_comment(cell: object) -> str | None:
    """Format a single XLSX cell comment as a Markdown bullet, or return None."""
    comment = getattr(cell, "comment", None)
    if comment is None or not getattr(comment, "text", None):
        return None
    comment_text = str(comment.text).strip()
    if not comment_text:
        return None
    author = str(getattr(comment, "author", "") or "").strip()
    author_prefix = f" ({author})" if author else ""
    coord = getattr(cell, "coordinate", "")
    return f"- {coord}{author_prefix}: {comment_text}"


class _XlsxCell(Protocol):
    """Minimal protocol for an openpyxl worksheet cell."""

    value: object
    coordinate: str


class _XlsxSheet(Protocol):
    """Minimal protocol for an openpyxl worksheet."""

    title: str

    def iter_rows(self) -> Sequence[Sequence[_XlsxCell]]: ...
    def __getitem__(self, key: str) -> _XlsxCell: ...


def _extract_xlsx_sheet_block(
    sheet: _XlsxSheet,
    formula_sheet: _XlsxSheet | None,
    fidelity_warnings: list[str],
) -> str | None:
    """Extract Markdown block for a single visible XLSX sheet and record formula warnings."""
    sheet_title = sheet.title
    rows: list[list[str]] = []
    comments: list[str] = []
    for row_cells in sheet.iter_rows():
        row_strs: list[str] = []
        for cell in row_cells:
            val = cell.value
            row_strs.append(str(val) if val is not None else "")
            formatted_comment = _extract_xlsx_cell_comment(cell)
            if formatted_comment:
                comments.append(formatted_comment)
            if val is None and formula_sheet is not None:
                f_val = formula_sheet[cell.coordinate].value
                if isinstance(f_val, str) and f_val.startswith("="):
                    fidelity_warnings.append(
                        f"Uncalculated formula at '{sheet_title}!{cell.coordinate}': {f_val}"
                    )
        if any(cell_str.strip() for cell_str in row_strs):
            rows.append(row_strs)

    if not rows and not comments:
        return None
    parts: list[str] = [f"## {sheet_title}"]
    if rows:
        parts.append(_format_markdown_table(rows))
    if comments:
        parts.append("### Cell Comments\n\n" + "\n".join(comments))
    return "\n\n".join(parts)


def _extract_xlsx_content(
    wb: openpyxl.Workbook,
    wb_formulas: openpyxl.Workbook | None = None,
) -> tuple[str, str, list[str]]:
    """Extract markdown tables, comments, title hint, and warnings from an XLSX workbook."""
    sheet_blocks: list[str] = []
    first_sheet_title = ""
    fidelity_warnings: list[str] = []
    for sheet in wb.worksheets:
        if sheet.sheet_state != "visible":
            fidelity_warnings.append(f"Hidden sheet omitted: '{sheet.title}'.")
            continue
        formula_sheet = (
            wb_formulas[sheet.title]
            if wb_formulas is not None and sheet.title in wb_formulas.sheetnames
            else None
        )
        block = _extract_xlsx_sheet_block(sheet, formula_sheet, fidelity_warnings)
        if block:
            if not first_sheet_title:
                first_sheet_title = sheet.title
            sheet_blocks.append(block)
    return "\n\n".join(sheet_blocks), first_sheet_title, fidelity_warnings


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
        raw_bytes = stream.read()
        if raw_bytes.startswith(_OLE2_MAGIC):
            msg = "XLSX workbook is encrypted or password-protected"
            raise DocumentCorruptedError(msg)
        try:
            wb = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=True)
            wb_formulas = openpyxl.load_workbook(io.BytesIO(raw_bytes), data_only=False)
            raw_text, first_sheet_title, fidelity_warnings = _extract_xlsx_content(
                wb,
                wb_formulas=wb_formulas,
            )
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

            extraction_quality = "degraded" if fidelity_warnings else "full"
            object.__setattr__(metadata, "fidelity_warnings", fidelity_warnings)
            object.__setattr__(metadata, "extraction_quality", extraction_quality)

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


def _decode_pdf_value(value: object) -> str:
    """Decode bytes or stringify a PDF annotation/outline text value."""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace").strip()
    if isinstance(value, str):
        return value.strip()
    return ""


def _extract_pdf_outlines(pdf: object) -> list[str]:
    """Extract PDF outline/bookmark headings when available on the reader."""
    outline_lines: list[str] = []
    raw_outlines: Any = None
    pdf_doc = getattr(pdf, "doc", None)
    get_outlines = getattr(pdf_doc, "get_outlines", None) if pdf_doc is not None else None
    if callable(get_outlines):
        try:
            raw_outlines = list(get_outlines())
        except Exception:  # noqa: BLE001
            raw_outlines = None
    if raw_outlines is None:
        raw_outlines = getattr(pdf, "outlines", None)
    if not raw_outlines:
        return []

    for entry in raw_outlines:
        if isinstance(entry, tuple) and len(entry) >= _MIN_OUTLINE_TUPLE_LEN:
            level = entry[0] if isinstance(entry[0], int) else 1
            title = _decode_pdf_value(entry[1])
            if title:
                hashes = "#" * max(1, min(level + 1, 6))
                outline_lines.append(f"{hashes} {title}")
        elif isinstance(entry, dict):
            title = _decode_pdf_value(entry.get("title") or entry.get("Title"))
            if title:
                outline_lines.append(f"## {title}")
    return outline_lines


def _extract_pdf_page_annotations(page: object) -> list[str]:
    """Extract text annotations and URIs from a PDF page."""
    annots = getattr(page, "annots", None)
    if not annots:
        return []
    notes: list[str] = []
    for annot in annots:
        if not isinstance(annot, dict):
            continue
        data = annot.get("data") if isinstance(annot.get("data"), dict) else {}
        contents = _decode_pdf_value(
            data.get("Contents") or data.get("contents") or annot.get("contents")
        )
        uri = _decode_pdf_value(data.get("URI") or data.get("uri") or annot.get("uri"))
        if contents:
            notes.append(f"- {contents}")
        if uri and uri not in contents:
            notes.append(f"- {uri}")
    return notes


def _extract_pdf_page_tables(page: object) -> list[str]:
    """Extract embedded tables on a PDF page as Markdown tables."""
    extract_tables = getattr(page, "extract_tables", None)
    if not callable(extract_tables):
        return []
    try:
        raw_tables = extract_tables() or []
    except Exception:  # noqa: BLE001
        return []

    md_tables: list[str] = []
    for table in raw_tables:
        if not table:
            continue
        rows = [[str(cell) if cell is not None else "" for cell in row] for row in table if row]
        tbl_md = _format_markdown_table(rows)
        if tbl_md:
            md_tables.append(tbl_md)
    return md_tables


@dataclasses.dataclass(frozen=True)
class _PDFExtractionStats:
    """Computed yield and fidelity metadata attached to a parsed PDF SourceDocument."""

    ocr_applied: bool
    char_count: int
    page_count: int
    chars_per_page: float
    low_yield_warning: bool
    extraction_quality: str
    fidelity_warnings: list[str]
    raw_pdf_passthrough: bool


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
        *,
        raw_pdf_passthrough: bool = False,
    ) -> None:
        self.ocr_adapter = ocr_adapter
        self.enable_ocr_fallback = enable_ocr_fallback
        self.raw_pdf_passthrough = raw_pdf_passthrough

    def supports(self, fmt: str) -> bool:
        if not fmt:
            return False
        cleaned_fmt = fmt.lstrip(".").lower().strip()
        return cleaned_fmt in self.SUPPORTED_FORMATS

    def _ocr_single_page(self, page: object, adapter: OCREngineAdapter) -> str:
        """Render a single PDF page at 200+ DPI and extract text with preprocessing."""
        to_image = getattr(page, "to_image", None)
        if to_image is None:
            return ""
        page_image = to_image(resolution=_PDF_OCR_DPI)
        pil_image = getattr(page_image, "original", None)
        if pil_image is None:
            return ""
        buf = io.BytesIO()
        pil_image.save(buf, format="PNG")
        ocr_text = adapter.extract_text(buf.getvalue(), options=ImagePreprocessingOptions())
        return ocr_text.strip() if ocr_text else ""

    def _extract_pages_via_ocr(self, pages: list[object]) -> list[str]:
        """Render PDF pages to PNG bytes and extract text via OCREngineAdapter."""
        adapter = self.ocr_adapter if self.ocr_adapter is not None else OCREngineAdapter()
        ocr_pages: list[str] = []
        for idx, page in enumerate(pages, start=1):
            stripped = self._ocr_single_page(page, adapter)
            if stripped:
                ocr_pages.append(f"## Page {idx}\n\n{stripped}")
        return ocr_pages

    def _build_pdf_metadata(
        self,
        metadata: ContextMetadata | None,
        title: str,
        stats: _PDFExtractionStats,
    ) -> ContextMetadata:
        """Build or update ContextMetadata while preserving existing provenance fields."""
        notice = "OCR ran locally via Tesseract." if stats.ocr_applied else ""
        if metadata is None:
            resolved = ContextMetadata(
                title=title,
                ocr_applied=stats.ocr_applied,
                jit_fallback_notice=notice,
            )
        else:
            replace_kwargs: dict[str, Any] = {}
            if metadata.title != title:
                replace_kwargs["title"] = title
            if stats.ocr_applied:
                replace_kwargs["ocr_applied"] = True
                if not metadata.jit_fallback_notice:
                    replace_kwargs["jit_fallback_notice"] = notice
            resolved = (
                dataclasses.replace(metadata, **replace_kwargs) if replace_kwargs else metadata
            )

        object.__setattr__(resolved, "char_count", stats.char_count)
        object.__setattr__(resolved, "page_count", stats.page_count)
        object.__setattr__(resolved, "chars_per_page", stats.chars_per_page)
        object.__setattr__(resolved, "low_yield_warning", stats.low_yield_warning)
        object.__setattr__(resolved, "extraction_quality", stats.extraction_quality)
        object.__setattr__(resolved, "fidelity_warnings", list(stats.fidelity_warnings))
        object.__setattr__(resolved, "raw_pdf_passthrough", stats.raw_pdf_passthrough)
        return resolved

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

    def _extract_single_pdf_page(
        self,
        page: object,
        idx: int,
        ocr_adapter: OCREngineAdapter | None,
        fidelity_warnings: list[str],
    ) -> tuple[str, OCREngineAdapter | None, bool]:
        """Extract text, tables, annotations, and optional OCR fallback for one PDF page."""
        extract_text = getattr(page, "extract_text", None)
        page_text = (extract_text() or "").strip() if callable(extract_text) else ""
        page_non_ws = len("".join(page_text.split()))
        has_images = bool(getattr(page, "images", None))
        ocr_applied = False

        if self.enable_ocr_fallback and page_non_ws < _PDF_LOW_YIELD_CHAR_THRESHOLD and has_images:
            if ocr_adapter is None:
                ocr_adapter = (
                    self.ocr_adapter if self.ocr_adapter is not None else OCREngineAdapter()
                )
            try:
                ocr_text = self._ocr_single_page(page, ocr_adapter)
            except OCRError:
                ocr_text = ""
                fidelity_warnings.append(f"OCR fallback unavailable or failed for page {idx}.")
            if ocr_text and len("".join(ocr_text.split())) > page_non_ws:
                page_text = ocr_text
                ocr_applied = True

        page_parts: list[str] = []
        if page_text:
            page_parts.append(page_text)
        page_parts.extend(_extract_pdf_page_tables(page))
        page_annots = _extract_pdf_page_annotations(page)
        if page_annots:
            page_parts.append("### Annotations\n\n" + "\n".join(page_annots))

        section = f"## Page {idx}\n\n" + "\n\n".join(page_parts) if page_parts else ""
        return section, ocr_adapter, ocr_applied

    def _compute_pdf_stats(
        self,
        sanitized_content: str,
        page_count: int,
        fidelity_warnings: list[str],
        metadata: ContextMetadata | None,
        *,
        ocr_applied: bool,
    ) -> _PDFExtractionStats:
        """Compute yield metrics, quality tier, warnings, and passthrough flag."""
        char_count = len("".join(sanitized_content.split()))
        chars_per_page = round(char_count / page_count, 2) if page_count > 0 else 0.0
        low_yield_warning = bool(page_count > 0 and chars_per_page < _PDF_LOW_YIELD_CHAR_THRESHOLD)
        if low_yield_warning:
            fidelity_warnings.append(
                f"Low text yield ({chars_per_page:.1f} chars/page). "
                "Consider enabling raw_pdf_passthrough to upload the original PDF directly."
            )
            extraction_quality = "low_yield"
        elif fidelity_warnings:
            extraction_quality = "degraded"
        else:
            extraction_quality = "full"

        raw_pdf_passthrough = bool(
            self.raw_pdf_passthrough
            or (metadata is not None and getattr(metadata, "raw_pdf_passthrough", False))
        )
        return _PDFExtractionStats(
            ocr_applied=ocr_applied,
            char_count=char_count,
            page_count=page_count,
            chars_per_page=chars_per_page,
            low_yield_warning=low_yield_warning,
            extraction_quality=extraction_quality,
            fidelity_warnings=fidelity_warnings,
            raw_pdf_passthrough=raw_pdf_passthrough,
        )

    def _parse_pdf_stream(
        self,
        pdf: object,
        metadata: ContextMetadata | None,
        stem: str | None,
    ) -> SourceDocument:
        """Extract all pages, outlines, stats, and metadata from an open PDF reader."""
        extracted_pages: list[str] = []
        fidelity_warnings: list[str] = []
        ocr_applied = False
        pages_list = list(getattr(pdf, "pages", []))
        ocr_adapter: OCREngineAdapter | None = None

        outline_lines = _extract_pdf_outlines(pdf)
        if outline_lines:
            extracted_pages.append("## Outlines\n\n" + "\n".join(outline_lines))

        body_pages_count = 0
        for idx, page in enumerate(pages_list, start=1):
            section, ocr_adapter, page_ocr = self._extract_single_pdf_page(
                page,
                idx,
                ocr_adapter,
                fidelity_warnings,
            )
            ocr_applied = ocr_applied or page_ocr
            if section:
                body_pages_count += 1
                extracted_pages.append(section)

        if body_pages_count == 0 and self.enable_ocr_fallback and pages_list:
            try:
                ocr_pages = self._extract_pages_via_ocr(pages_list)
            except OCRError:
                ocr_pages = []
            if ocr_pages:
                extracted_pages.extend(ocr_pages)
                ocr_applied = True

        sanitized_content = _sanitize_extracted_text("\n\n".join(extracted_pages))
        stats = self._compute_pdf_stats(
            sanitized_content,
            len(pages_list),
            fidelity_warnings,
            metadata,
            ocr_applied=ocr_applied,
        )
        title = self._resolve_pdf_title(pdf, metadata, stem)
        resolved_meta = self._build_pdf_metadata(metadata, title, stats)
        doc_id = f"doc_{hashlib.sha256(sanitized_content.encode('utf-8')).hexdigest()[:12]}"
        return SourceDocument(
            id=doc_id,
            title=title,
            content=sanitized_content,
            metadata=resolved_meta,
        )

    def parse(
        self,
        source: bytes | str | Path,
        format_hint: str | None = None,  # noqa: ARG002
        metadata: ContextMetadata | None = None,
    ) -> SourceDocument:
        stream, stem = _get_binary_stream_and_stem(source)
        try:
            with pdfplumber.open(stream) as pdf:
                return self._parse_pdf_stream(pdf, metadata, stem)
        except ParserError:
            raise
        except Exception as exc:
            cause_text = f"{type(exc).__name__} {exc!r} {exc.__cause__!r}"
            if "PDFPasswordIncorrect" in cause_text or "PDFEncryptionError" in cause_text:
                msg = "PDF document is encrypted or password-protected"
                raise DocumentCorruptedError(msg) from exc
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
            if path_obj.suffix and _is_existing_file(path_obj):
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

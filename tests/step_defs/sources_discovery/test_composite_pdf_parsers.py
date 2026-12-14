"""BDD step definitions for PDFParser, CompositeDocumentParser, and text sanitization."""

from pathlib import Path
from typing import Any, Self

import docx
import pytest
from pytest_bdd import given, scenario, scenarios, then, when

import notebookbridge.extractors.parsers as parsers_mod
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.extractors.parsers import (
    BaseParser,
    CompositeDocumentParser,
    DocumentCorruptedError,
    PDFParser,
    TextParser,
    UnsupportedFormatError,
    parse_document,
)

FEATURE_FILE = "../../features/sources_discovery/composite_pdf_parsers.feature"


class MockPage:
    """Mock page object for pdfplumber page text extraction testing."""

    def __init__(self, text: str) -> None:
        self._text = text

    def extract_text(self) -> str:
        return self._text


class MockPDF:
    """Mock PDF object for pdfplumber open context manager testing."""

    def __init__(
        self,
        pages: list[MockPage],
        metadata: dict[str, str] | None = None,
    ) -> None:
        self.pages = pages
        self.metadata = metadata or {}

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        pass


@given("a PDF document with multiple pages of text", target_fixture="context")
def given_pdf_document(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    pages = [
        MockPage("First page content of the PDF document."),
        MockPage("Second page content with additional details."),
    ]
    mock_pdf = MockPDF(pages, metadata={"Title": "Sample PDF Title"})

    def fake_open(_stream: Any) -> MockPDF:
        return mock_pdf

    monkeypatch.setattr(parsers_mod.pdfplumber, "open", fake_open)

    return {
        "source": b"%PDF-1.4 mock content",
        "parser": PDFParser(),
        "mock_pdf": mock_pdf,
    }


@when("parsed with PDFParser")
def when_parsed_with_pdf_parser(context: dict[str, Any]) -> None:
    parser = context["parser"]
    context["doc"] = parser.parse(context["source"])


@then("the resulting SourceDocument should contain text from all pages")
def then_check_pdf_doc(context: dict[str, Any]) -> None:
    doc = context["doc"]
    assert doc is not None
    assert doc.title == "Sample PDF Title"
    assert "First page content" in doc.content
    assert "Second page content" in doc.content
    assert "## Page 1" in doc.content
    assert "## Page 2" in doc.content


@given('a file path ending in ".docx"', target_fixture="context")
def given_docx_filepath(tmp_path: Path) -> dict[str, Any]:
    docx_file = tmp_path / "test_document.docx"
    doc = docx.Document()
    doc.add_heading("Docx Title", level=0)
    doc.add_paragraph("Hello from Composite Docx Parser")
    doc.save(str(docx_file))

    return {"path": docx_file, "composite_parser": CompositeDocumentParser()}


@when("parsing via CompositeDocumentParser")
def when_parsing_via_composite(context: dict[str, Any]) -> None:
    parser = context.get("composite_parser") or CompositeDocumentParser()
    source = context.get("path") or context.get("buffer") or context.get("raw_text")
    format_hint = context.get("format_hint")

    assert source is not None
    context["error"] = None
    try:
        context["doc"] = parser.parse(source, format_hint=format_hint)
    except Exception as exc:  # noqa: BLE001
        context["error"] = exc


@then("it should select DocxParser and parse successfully")
def then_check_docx_composite(context: dict[str, Any]) -> None:
    assert context["error"] is None
    doc = context["doc"]
    assert doc is not None
    assert "Hello from Composite Docx Parser" in doc.content


@given('a file buffer with extension ".unknown_format"', target_fixture="context")
def given_unknown_format_buffer() -> dict[str, Any]:
    return {
        "buffer": b"some binary data",
        "format_hint": ".unknown_format",
        "composite_parser": CompositeDocumentParser(),
    }


@then("it should raise UnsupportedFormatError")
def then_check_unsupported_error(context: dict[str, Any]) -> None:
    assert isinstance(context["error"], UnsupportedFormatError)


_RAW_ARTIFACT_TEXT = (
    "Header Text\x00\x01\x02\n"
    "An image: data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9Q"  # pragma: allowlist secret
    "DwADhgGAWjR9awAAAABJRU5ErkJggg==\n"
    "Footer Text\x07\x0b"
)


@given(
    'a raw document containing base64 data URIs "data:image/png;base64,iVBORw0K..." '
    "and null control chars",
    target_fixture="context",
)
def given_raw_doc_with_artifacts() -> dict[str, Any]:
    return {
        "raw_text": _RAW_ARTIFACT_TEXT,
        "parser": TextParser(),
    }


@when("parsed through any parser strategy")
def when_parsed_through_any_parser(context: dict[str, Any]) -> None:
    if "parser" in context:
        context["doc"] = context["parser"].parse(context["raw_text"])
    else:
        when_parsing_via_composite(context)


@then(
    "the returned SourceDocument content should have non-printable control chars"
    " and large base64 data URIs stripped"
)
def then_check_sanitized_content(context: dict[str, Any]) -> None:
    doc = context["doc"]
    assert doc is not None
    assert "\x00" not in doc.content
    assert "\x01" not in doc.content
    assert "data:image/png;base64," not in doc.content
    assert "[Embedded Image Omitted]" in doc.content
    assert "Header Text" in doc.content
    assert "Footer Text" in doc.content


# Additional BDD scenarios for complete branch & edge case coverage


@scenario(
    FEATURE_FILE,
    "PDFParser handles format detection, title fallbacks, and corrupt streams",
)
def test_pdf_parser_edge_cases() -> None:
    """Scenario: PDFParser format checks, title fallback, and corrupt PDF handling."""


@scenario(
    FEATURE_FILE,
    "CompositeDocumentParser and parse_document helper handle custom parsers, formats, and errors",
)
def test_composite_parser_and_parse_document_helper() -> None:
    """Scenario: CompositeDocumentParser and parse_document helper edge cases."""


@given("a PDFParser instance and sample PDF inputs", target_fixture="pdf_edge_context")
def given_pdf_parser_edge_inputs(tmp_path: Path) -> dict[str, Any]:
    return {"pdf_parser": PDFParser(), "tmp_path": tmp_path}


@when("checking supported PDF MIME types, title fallbacks, and corrupt PDF streams")
def when_checking_pdf_edge_cases(
    pdf_edge_context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    pdf_parser: PDFParser = pdf_edge_context["pdf_parser"]
    tmp_path: Path = pdf_edge_context["tmp_path"]

    pdf_edge_context["supports"] = {
        "pdf": pdf_parser.supports("pdf"),
        "upper_pdf": pdf_parser.supports(".PDF"),
        "mime": pdf_parser.supports("application/pdf"),
        "empty": pdf_parser.supports(""),
    }

    mock_pdf_no_title = MockPDF([MockPage("No title content")])
    monkeypatch.setattr(parsers_mod.pdfplumber, "open", lambda _stream: mock_pdf_no_title)

    pdf_file = tmp_path / "custom_pdf.pdf"
    pdf_file.write_bytes(b"%PDF mock")

    pdf_edge_context["doc_from_file"] = pdf_parser.parse(pdf_file)
    meta = ContextMetadata(title="Override Title")
    pdf_edge_context["doc_from_meta"] = pdf_parser.parse(b"%PDF mock", metadata=meta)

    def corrupt_open(_stream: Any) -> Any:
        msg = "Bad PDF structure"
        raise ValueError(msg)

    monkeypatch.setattr(parsers_mod.pdfplumber, "open", corrupt_open)
    pdf_edge_context["corrupt_parser"] = pdf_parser


@then("PDFParser should resolve titles cleanly and raise DocumentCorruptedError on invalid streams")
def then_verify_pdf_edge_cases(pdf_edge_context: dict[str, Any]) -> None:
    supports = pdf_edge_context["supports"]
    assert supports["pdf"] is True
    assert supports["upper_pdf"] is True
    assert supports["mime"] is True
    assert supports["empty"] is False

    doc = pdf_edge_context["doc_from_file"]
    assert doc.title == "custom_pdf"
    assert "No title content" in doc.content

    doc_meta = pdf_edge_context["doc_from_meta"]
    assert doc_meta.title == "Override Title"

    with pytest.raises(DocumentCorruptedError):
        pdf_edge_context["corrupt_parser"].parse(b"invalid pdf binary")


class CustomDummyParser(BaseParser):
    def supports(self, fmt: str) -> bool:
        return fmt == "dummy"

    def parse(
        self,
        source: bytes | str | Path,
        format_hint: str | None = None,  # noqa: ARG002
        metadata: ContextMetadata | None = None,  # noqa: ARG002
    ) -> SourceDocument:
        _ = source
        return SourceDocument(id="custom", title="Custom", content="custom content")


@given(
    "a CompositeDocumentParser with a custom dummy parser registered",
    target_fixture="composite_edge_context",
)
def given_composite_with_custom_parser(tmp_path: Path) -> dict[str, Any]:
    composite = CompositeDocumentParser()
    assert composite.supports("pdf") is True
    assert composite.supports("docx") is True
    assert composite.supports("txt") is True
    assert composite.supports("unknown_ext") is False
    assert composite.supports("") is False

    composite.register(CustomDummyParser())
    return {"composite": composite, "tmp_path": tmp_path}


@when("parsing HTML, plain text, binary payloads, and file paths via parse_document")
def when_parsing_various_inputs(composite_edge_context: dict[str, Any]) -> None:
    composite: CompositeDocumentParser = composite_edge_context["composite"]
    tmp_path: Path = composite_edge_context["tmp_path"]

    composite_edge_context["dummy_supports"] = composite.supports("dummy")
    composite_edge_context["custom_doc"] = composite.parse("content", format_hint="dummy")
    composite_edge_context["html_doc"] = parse_document(
        "<html><body><h1>Hello HTML</h1></body></html>"
    )
    composite_edge_context["txt_doc"] = parse_document("Plain text content line")
    composite_edge_context["bytes_txt_doc"] = parse_document(b"UTF-8 text bytes content")
    composite_edge_context["bytes_html_doc"] = parse_document(
        b"<html><body><h1>Bytes HTML</h1></body></html>"
    )

    sample_txt = tmp_path / "test.txt"
    sample_txt.write_text("Text file on disk")
    composite_edge_context["path_doc"] = parse_document(sample_txt)
    composite_edge_context["str_path_doc"] = parse_document(str(sample_txt))


@then(
    "supported formats should parse cleanly and invalid binary payloads should raise "
    "UnsupportedFormatError"
)
def then_verify_composite_and_helper(composite_edge_context: dict[str, Any]) -> None:
    assert composite_edge_context["dummy_supports"] is True
    assert composite_edge_context["custom_doc"].title == "Custom"
    assert "Hello HTML" in composite_edge_context["html_doc"].content
    assert "Plain text content line" in composite_edge_context["txt_doc"].content
    assert "UTF-8 text bytes content" in composite_edge_context["bytes_txt_doc"].content
    assert "Bytes HTML" in composite_edge_context["bytes_html_doc"].content

    with pytest.raises(UnsupportedFormatError):
        parse_document(b"\x80\x81\x82\xff\xfe")

    assert "Text file on disk" in composite_edge_context["path_doc"].content
    assert "Text file on disk" in composite_edge_context["str_path_doc"].content


scenarios(FEATURE_FILE)

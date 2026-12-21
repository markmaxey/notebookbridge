"""BDD step definitions for Cap 40 PDF low-yield guard and NotebookLM-parity parser fidelity."""

from __future__ import annotations

import io
import zipfile
from typing import TYPE_CHECKING, Any, Self
from xml.etree import ElementTree as ET

import docx
import openpyxl
from openpyxl.comments import Comment
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches
from pytest_bdd import given, scenario, then, when

import notebookbridge.extractors.parsers as parsers_mod
from notebookbridge.adapters.ocr_engine import ImagePreprocessingOptions, OCREngineUnavailableError
from notebookbridge.domain.models import ContextMetadata
from notebookbridge.extractors.parsers import (
    DocxParser,
    PDFParser,
    PptxParser,
    XlsxParser,
)

if TYPE_CHECKING:
    import pytest

FEATURE = "../../features/sources_discovery/cap40_pdf_preview_and_low_yield_guard.feature"


@scenario(
    FEATURE,
    "Trigger per-page OCR fallback and offer raw-PDF passthrough for low-yield PDFs",
)
def test_low_yield_pdf_ocr_and_passthrough() -> None:
    """Scenario: Per-page OCR fallback and raw-PDF passthrough metadata for low-yield PDFs."""


@scenario(
    FEATURE,
    "Preserve NotebookLM-parity structure across PDF tables, DOCX notes/lists, "
    "PPTX speaker notes, and XLSX comments",
)
def test_notebooklm_parity_office_and_pdf_parsers() -> None:
    """Scenario: Retain tables, notes, lists, emphasis, captions, comments, and warnings."""


# ---------------------------------------------------------------------------
# Helpers for synthetic PDF / DOCX / PPTX / XLSX fixtures
# ---------------------------------------------------------------------------


class _FakePageImage:
    """Minimal stand-in for pdfplumber PageImage."""

    def __init__(self) -> None:
        from PIL import Image

        self.original = Image.new("RGB", (64, 64), color=(255, 255, 255))


class _FakePDFPage:
    """Mock pdfplumber page supporting text, tables, images, annots, and to_image."""

    def __init__(
        self,
        text: str,
        *,
        tables: list[list[list[str | None]]] | None = None,
        images: list[dict[str, object]] | None = None,
        annots: list[dict[str, object]] | None = None,
    ) -> None:
        self._text = text
        self._tables = tables if tables is not None else []
        self.images = images if images is not None else []
        self.annots = annots if annots is not None else []
        self.recorded_resolutions: list[int] = []

    def extract_text(self) -> str:
        return self._text

    def extract_tables(self) -> list[list[list[str | None]]]:
        return self._tables

    def to_image(self, resolution: int = 150) -> _FakePageImage:
        self.recorded_resolutions.append(resolution)
        return _FakePageImage()


class _FakePDFDoc:
    """Mock pdfminer PDFDocument exposing get_outlines()."""

    def __init__(self, outlines: list[tuple[int, str, object, object, object]]) -> None:
        self._outlines = outlines

    def get_outlines(self) -> list[tuple[int, str, object, object, object]]:
        return self._outlines


class _FakePDF:
    """Mock pdfplumber PDF context manager."""

    def __init__(
        self,
        pages: list[_FakePDFPage],
        *,
        metadata: dict[str, str] | None = None,
        outlines: list[tuple[int, str, object, object, object]] | None = None,
    ) -> None:
        self.pages = pages
        self.metadata = metadata or {}
        self.doc = _FakePDFDoc(outlines or [])

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        pass


class _RecordingOCRAdapter:
    """Fake OCR adapter that records options and raises unavailable."""

    def __init__(self) -> None:
        self.calls: list[ImagePreprocessingOptions | None] = []

    def extract_text(
        self,
        image: bytes,  # noqa: ARG002
        options: ImagePreprocessingOptions | None = None,
        timeout: float | None = None,  # noqa: ARG002
    ) -> str:
        self.calls.append(options)
        msg = "Tesseract unavailable in test"
        raise OCREngineUnavailableError(msg)


def _inject_docx_xml_parts(docx_bytes: bytes) -> bytes:
    """Inject footnotes, endnotes, hyperlink, and image docPr alt-text into a DOCX zip."""
    w_ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    r_ns = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    wp_ns = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"

    footnotes_xml = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:footnotes xmlns:w="{w_ns}">'
        f'  <w:footnote w:id="1">'
        f"    <w:p><w:r><w:t>Footnoted citation source.</w:t></w:r></w:p>"
        f"  </w:footnote>"
        f"</w:footnotes>"
    ).encode()

    endnotes_xml = (
        f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        f'<w:endnotes xmlns:w="{w_ns}">'
        f'  <w:endnote w:id="1">'
        f"    <w:p><w:r><w:t>Endnote archival reference.</w:t></w:r></w:p>"
        f"  </w:endnote>"
        f"</w:endnotes>"
    ).encode()

    in_buf = io.BytesIO(docx_bytes)
    out_buf = io.BytesIO()
    with (
        zipfile.ZipFile(in_buf, "r") as zin,
        zipfile.ZipFile(out_buf, "w", zipfile.ZIP_DEFLATED) as zout,
    ):
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "word/_rels/document.xml.rels":
                pkg_rels_ns = "http://schemas.openxmlformats.org/package/2006/relationships"
                ET.register_namespace("", pkg_rels_ns)
                rels_root = ET.fromstring(data)  # noqa: S314
                ET.SubElement(
                    rels_root,
                    f"{{{pkg_rels_ns}}}Relationship",
                    attrib={
                        "Id": "rIdLink99",
                        "Type": (
                            "http://schemas.openxmlformats.org/officeDocument/2006/"
                            "relationships/hyperlink"
                        ),
                        "Target": "https://example.org/spec",
                        "TargetMode": "External",
                    },
                )
                data = ET.tostring(rels_root, encoding="utf-8", xml_declaration=True)
            elif item.filename == "word/document.xml":
                doc_xml = data.decode("utf-8")
                extra_xml = (
                    f'<w:p xmlns:w="{w_ns}" xmlns:r="{r_ns}">'
                    f'<w:hyperlink r:id="rIdLink99">'
                    f"<w:r><w:t>Spec Link</w:t></w:r>"
                    f"</w:hyperlink>"
                    f"</w:p>"
                    f'<w:p xmlns:w="{w_ns}" xmlns:wp="{wp_ns}">'
                    f"<w:r><w:drawing><wp:inline>"
                    f'<wp:docPr id="1" name="Diagram 1" descr="System architecture diagram" '
                    f'title="Architecture Caption"/>'
                    f"</wp:inline></w:drawing></w:r>"
                    f"</w:p>"
                )
                doc_xml = doc_xml.replace("</w:body>", f"{extra_xml}</w:body>")
                data = doc_xml.encode("utf-8")
            zout.writestr(item, data)
        zout.writestr("word/footnotes.xml", footnotes_xml)
        zout.writestr("word/endnotes.xml", endnotes_xml)
    return out_buf.getvalue()


def _build_rich_docx_bytes() -> bytes:
    """Create a DOCX with headers, footers, lists, emphasis, code, table, notes, link, image."""
    doc = docx.Document()
    section = doc.sections[0]
    section.header.paragraphs[0].text = "Corporate Header Banner"
    section.footer.paragraphs[0].text = "Confidential Footer Note"

    doc.add_heading("Parity Spec", level=1)

    p = doc.add_paragraph()
    bold_run = p.add_run("Important")
    bold_run.bold = True
    p.add_run(" and ")
    italic_run = p.add_run("nuanced")
    italic_run.italic = True
    p.add_run(" plus ")
    code_run = p.add_run("run_sync()")
    code_run.font.name = "Consolas"

    doc.add_paragraph("Bullet item alpha", style="List Bullet")
    doc.add_paragraph("Numbered item one", style="List Number")

    tbl = doc.add_table(rows=2, cols=2)
    tbl.cell(0, 0).text = "Key"
    tbl.cell(0, 1).text = "Value"
    tbl.cell(1, 0).text = "Mode"
    tbl.cell(1, 1).text = "A | B"

    buf = io.BytesIO()
    doc.save(buf)
    return _inject_docx_xml_parts(buf.getvalue())


def _build_rich_pptx_bytes() -> bytes:
    """Create a PPTX with speaker notes, grouped shapes, table, and chart with title/labels."""
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    if slide.shapes.title:
        slide.shapes.title.text = "Quarterly Review"

    notes_frame = slide.notes_slide.notes_text_frame
    notes_frame.text = "Presenter talking point about margin expansion."

    group = slide.shapes.add_group_shape()
    tb = group.shapes.add_textbox(Inches(1), Inches(1), Inches(3), Inches(1))
    tb.text_frame.text = "Grouped Shape Text"

    tbl_shape = slide.shapes.add_table(2, 2, Inches(1), Inches(2.5), Inches(4), Inches(1.2))
    tbl_shape.table.cell(0, 0).text = "Region"
    tbl_shape.table.cell(0, 1).text = "Revenue"
    tbl_shape.table.cell(1, 0).text = "NA"
    tbl_shape.table.cell(1, 1).text = "120M"

    chart_data = CategoryChartData()
    chart_data.categories = ["Q1", "Q2"]
    chart_data.add_series("Sales", (10, 20))
    chart_frame = slide.shapes.add_chart(
        XL_CHART_TYPE.COLUMN_CLUSTERED,
        Inches(5.5),
        Inches(1.5),
        Inches(4),
        Inches(3),
        chart_data,
    )
    chart = chart_frame.chart
    chart.has_title = True
    chart.chart_title.text_frame.text = "Revenue Trend"
    plot = chart.plots[0]
    plot.has_data_labels = True

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def _build_rich_xlsx_bytes() -> bytes:
    """Create an XLSX with visible table, cell comment, uncalculated formula, and hidden sheet."""
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Metrics"
    ws.append(["Item", "Amount"])
    ws.append(["Widget", 42])
    ws["B2"].comment = Comment("Verified by finance team", "Analyst")
    ws.append(["Total", "=SUM(B2:B2)"])

    hidden_ws = wb.create_sheet(title="InternalAudit")
    hidden_ws.sheet_state = "hidden"
    hidden_ws.append(["Secret", "Flag"])

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


# ---------------------------------------------------------------------------
# Scenario 3: Low-yield PDF guard & per-page OCR fallback
# ---------------------------------------------------------------------------


@given(
    "an image-heavy PDF with a sparse header yielding fewer than 80 "
    "non-whitespace characters per page",
    target_fixture="ctx",
)
def given_low_yield_pdf(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    page1 = _FakePDFPage(
        "Scan Header 01",
        images=[{"name": "Im0", "x0": 0, "y0": 0}],
    )
    page2 = _FakePDFPage(
        "Page 2 stub",
        images=[{"name": "Im1", "x0": 0, "y0": 0}],
    )
    mock_pdf = _FakePDF([page1, page2], metadata={"Title": "Scanned Report"})
    monkeypatch.setattr(parsers_mod.pdfplumber, "open", lambda _stream: mock_pdf)

    ocr_adapter = _RecordingOCRAdapter()
    return {
        "source": b"%PDF-1.4 fake scanned content",
        "mock_pdf": mock_pdf,
        "ocr_adapter": ocr_adapter,
        "pages": [page1, page2],
    }


@when("PDFParser parses the document with OCR unavailable or still returning low yield")
def when_pdf_parser_runs_low_yield(ctx: dict[str, Any]) -> None:
    parser = PDFParser(ocr_adapter=ctx["ocr_adapter"], enable_ocr_fallback=True)
    ctx["doc"] = parser.parse(ctx["source"])


@then("extraction metadata attaches char_count, page_count, chars_per_page, and low_yield_warning")
def then_low_yield_metadata_attached(ctx: dict[str, Any]) -> None:
    doc = ctx["doc"]
    meta = doc.metadata
    assert meta.page_count == 2
    assert isinstance(meta.char_count, int)
    assert meta.char_count < 160
    assert meta.chars_per_page < 80
    assert meta.low_yield_warning is True
    assert meta.extraction_quality == "low_yield"
    warnings = meta.fidelity_warnings
    assert isinstance(warnings, list)
    assert len(warnings) >= 1
    assert meta.raw_pdf_passthrough is False

    # Verify per-page OCR fallback attempted at 200+ DPI with ImagePreprocessingOptions
    for page in ctx["pages"]:
        assert page.recorded_resolutions
        assert all(dpi >= 200 for dpi in page.recorded_resolutions)
    assert ctx["ocr_adapter"].calls
    assert all(isinstance(opt, ImagePreprocessingOptions) for opt in ctx["ocr_adapter"].calls)


@then("Source Preview displays the amber low-yield warning banner")
def then_amber_banner_contract(ctx: dict[str, Any]) -> None:
    # GUI banner rendering is covered in GUI tests; verify parser emits the trigger fields.
    meta = ctx["doc"].metadata
    assert meta.low_yield_warning is True
    assert meta.extraction_quality == "low_yield"


@then('toggling "Upload original PDF directly" persists raw_pdf_passthrough on the candidate')
def then_raw_pdf_passthrough_preserved(ctx: dict[str, Any]) -> None:
    requested_meta = ContextMetadata(title="Scanned Report")
    object.__setattr__(requested_meta, "raw_pdf_passthrough", True)
    parser = PDFParser(ocr_adapter=ctx["ocr_adapter"], enable_ocr_fallback=True)
    doc_with_passthrough = parser.parse(ctx["source"], metadata=requested_meta)
    meta: Any = doc_with_passthrough.metadata
    assert meta.raw_pdf_passthrough is True


# ---------------------------------------------------------------------------
# Scenario 4: NotebookLM-parity across PDF, DOCX, PPTX, XLSX
# ---------------------------------------------------------------------------


@given(
    "representative PDF, DOCX, PPTX, and XLSX sources containing embedded tables, "
    "headers/footers, footnotes, hyperlinks, list markers, speaker notes, grouped shapes, "
    "cell comments, and uncalculated formulas",
    target_fixture="ctx",
)
def given_parity_sources(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    pdf_page = _FakePDFPage(
        "Executive summary discussing quarterly performance metrics and strategic outlook.",
        tables=[[["Metric", "Value"], ["ARR", "12M"]]],
        annots=[{"data": {"Contents": b"Check appendix figures."}}],
    )
    mock_pdf = _FakePDF(
        [pdf_page],
        metadata={"Title": "Parity PDF"},
        outlines=[(1, "Financial Overview", None, None, None)],
    )
    monkeypatch.setattr(parsers_mod.pdfplumber, "open", lambda _stream: mock_pdf)

    return {
        "pdf_bytes": b"%PDF-1.4 parity",
        "docx_bytes": _build_rich_docx_bytes(),
        "pptx_bytes": _build_rich_pptx_bytes(),
        "xlsx_bytes": _build_rich_xlsx_bytes(),
    }


@when("the corresponding parsers extract context into SourceDocument instances")
def when_parsers_extract_parity(ctx: dict[str, Any]) -> None:
    ctx["pdf_doc"] = PDFParser(enable_ocr_fallback=False).parse(ctx["pdf_bytes"])
    ctx["docx_doc"] = DocxParser().parse(ctx["docx_bytes"])
    ctx["pptx_doc"] = PptxParser().parse(ctx["pptx_bytes"])
    ctx["xlsx_doc"] = XlsxParser().parse(ctx["xlsx_bytes"])


@then("PDF and Office tables are preserved as Markdown tables")
def then_markdown_tables_preserved(ctx: dict[str, Any]) -> None:
    assert "| Metric | Value |" in ctx["pdf_doc"].content
    assert "| --- | --- |" in ctx["pdf_doc"].content
    assert "| ARR | 12M |" in ctx["pdf_doc"].content
    assert "Financial Overview" in ctx["pdf_doc"].content
    assert "Check appendix figures." in ctx["pdf_doc"].content

    assert "| Key | Value |" in ctx["docx_doc"].content
    assert r"A \| B" in ctx["docx_doc"].content

    assert "| Region | Revenue |" in ctx["pptx_doc"].content
    assert "| Item | Amount |" in ctx["xlsx_doc"].content


@then(
    "DOCX headers/footers, footnotes, hyperlinks, list markers, inline emphasis, "
    "and image captions are retained"
)
def then_docx_parity_retained(ctx: dict[str, Any]) -> None:
    content = ctx["docx_doc"].content
    assert "Corporate Header Banner" in content
    assert "Confidential Footer Note" in content
    assert "Footnoted citation source." in content
    assert "Endnote archival reference." in content
    assert "[Spec Link](https://example.org/spec)" in content
    assert "- Bullet item alpha" in content
    assert "1. Numbered item one" in content
    assert "**Important**" in content
    assert "*nuanced*" in content
    assert "`run_sync()`" in content
    assert "System architecture diagram" in content


@then("PPTX speaker notes, grouped shape text, and chart labels are retained")
def then_pptx_parity_retained(ctx: dict[str, Any]) -> None:
    content = ctx["pptx_doc"].content
    assert "Presenter talking point about margin expansion." in content
    assert "Grouped Shape Text" in content
    assert "Revenue Trend" in content
    assert "Q1" in content
    assert "Sales" in content


@then(
    "XLSX cell comments are retained while uncalculated formulas and hidden sheets "
    "emit fidelity_warnings"
)
def then_xlsx_parity_retained(ctx: dict[str, Any]) -> None:
    xlsx_doc = ctx["xlsx_doc"]
    assert "Verified by finance team" in xlsx_doc.content
    warnings = xlsx_doc.metadata.fidelity_warnings
    assert isinstance(warnings, list)
    assert any("formula" in w.lower() for w in warnings)
    assert any("hidden" in w.lower() for w in warnings)

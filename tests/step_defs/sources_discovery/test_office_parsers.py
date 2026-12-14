"""BDD step definitions for Office document parsers (DOCX, PPTX, XLSX)."""

import io
from pathlib import Path
from typing import Any, cast

import docx
import openpyxl
import pytest
from pptx import Presentation
from pptx.util import Inches
from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.models import ContextMetadata
from notebookbridge.extractors.parsers import (
    DocumentCorruptedError,
    DocxParser,
    ParserError,
    PptxParser,
    XlsxParser,
)

scenarios("../../features/sources_discovery/office_parsers.feature")


@given(
    "a Word document (.docx) containing a title, heading, and body text",
    target_fixture="context",
)
def given_docx_document() -> dict[str, Any]:
    doc = docx.Document()
    doc.add_heading("Document Title", level=0)
    doc.add_heading("Section Heading", level=1)
    doc.add_heading("Sub Heading", level=2)
    p_sub = doc.add_paragraph("Subtitle text")
    p_sub.style = "Subtitle"
    doc.add_paragraph("This is the main body text of the Word document.")

    table = doc.add_table(rows=2, cols=2)
    table.cell(0, 0).text = "Col 1"
    table.cell(0, 1).text = "Col 2"
    table.cell(1, 0).text = "Val 1"
    table.cell(1, 1).text = "Val 2"

    buf = io.BytesIO()
    doc.save(buf)
    return {"source": buf.getvalue(), "doc": None, "parser": DocxParser()}


@when("parsed with DocxParser")
def when_parsed_with_docx_parser(context: dict[str, Any]) -> None:
    parser = context["parser"]
    context["doc"] = parser.parse(context["source"])


@then("the resulting SourceDocument should contain formatted headings and body text")
def then_check_docx_doc(context: dict[str, Any]) -> None:
    doc = context["doc"]
    assert doc is not None
    assert "Document Title" in doc.title or "Document Title" in doc.content
    assert "# Section Heading" in doc.content or "Section Heading" in doc.content
    assert "## Sub Heading" in doc.content
    assert "## Subtitle text" in doc.content
    assert "This is the main body text" in doc.content
    assert "| Col 1 | Col 2 |" in doc.content or "Col 1" in doc.content


@given(
    "a PowerPoint presentation (.pptx) with two slides containing slide titles and bullet points",
    target_fixture="context",
)
def given_pptx_presentation() -> dict[str, Any]:
    prs = Presentation()

    slide_layout = prs.slide_layouts[0]
    slide1 = prs.slides.add_slide(slide_layout)
    if slide1.shapes.title:
        slide1.shapes.title.text = "First Slide Title"
    if len(slide1.placeholders) > 1:
        slide1.placeholders[1].text = "Slide 1 bullet content"

    slide2 = prs.slides.add_slide(prs.slide_layouts[1])
    if slide2.shapes.title:
        slide2.shapes.title.text = "Second Slide Title"
    if len(slide2.placeholders) > 1:
        slide2.placeholders[1].text = "Slide 2 bullet content"

    buf = io.BytesIO()
    prs.save(buf)
    return {"source": buf.getvalue(), "doc": None, "parser": PptxParser()}


@when("parsed with PptxParser")
def when_parsed_with_pptx_parser(context: dict[str, Any]) -> None:
    parser = context["parser"]
    context["doc"] = parser.parse(context["source"])


@then("the resulting SourceDocument content should include slide numbers and slide bullet points")
def then_check_pptx_doc(context: dict[str, Any]) -> None:
    doc = context["doc"]
    assert doc is not None
    assert "First Slide Title" in doc.content
    assert "Second Slide Title" in doc.content
    assert "Slide 1 bullet content" in doc.content
    assert "Slide 2 bullet content" in doc.content


@given(
    'an Excel workbook (.xlsx) with sheets "Sheet1" and "Summary" containing tabular data',
    target_fixture="context",
)
def given_xlsx_workbook() -> dict[str, Any]:
    wb = openpyxl.Workbook()
    ws1 = wb.active
    ws1.title = "Sheet1"
    ws1.append(["Header1", "Header2"])
    ws1.append(["Val1", "Val2"])

    ws2 = wb.create_sheet(title="Summary")
    ws2.append(["Metric", "Value"])
    ws2.append(["Total", 100])

    buf = io.BytesIO()
    wb.save(buf)
    return {"source": buf.getvalue(), "doc": None, "parser": XlsxParser()}


@when("parsed with XlsxParser")
def when_parsed_with_xlsx_parser(context: dict[str, Any]) -> None:
    parser = context["parser"]
    context["doc"] = parser.parse(context["source"])


@then("the resulting SourceDocument content should include Markdown tables with sheet titles")
def then_check_xlsx_doc(context: dict[str, Any]) -> None:
    doc = context["doc"]
    assert doc is not None
    assert "Sheet1" in doc.content
    assert "Summary" in doc.content
    assert "| Header1 | Header2 |" in doc.content
    assert "| Metric | Value |" in doc.content


@given("corrupted binary content for a DOCX file", target_fixture="context")
def given_corrupted_office_bytes() -> dict[str, Any]:
    return {"source": b"not a valid zip or office file content", "parser": DocxParser()}


@when("parsing with DocxParser")
def when_parsing_corrupted_docx(context: dict[str, Any]) -> None:
    context["error"] = None
    try:
        context["doc"] = context["parser"].parse(context["source"])
    except Exception as exc:  # noqa: BLE001
        context["error"] = exc


@then("it should raise DocumentCorruptedError")
def then_check_corrupted_error(context: dict[str, Any]) -> None:
    assert isinstance(context["error"], DocumentCorruptedError)


@given(
    "office document files saved on disk and corrupted content for PPTX and XLSX",
    target_fixture="office_context",
)
def given_office_files_on_disk(tmp_path: Path) -> dict[str, Any]:
    # Word doc on disk
    docx_path = tmp_path / "sample.docx"
    doc = docx.Document()
    doc.add_paragraph("Disk DOCX Content")
    doc.save(str(docx_path))

    # PPTX with table on disk
    pptx_path = tmp_path / "sample.pptx"
    prs = Presentation()
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank
    table_shape = slide.shapes.add_table(2, 2, Inches(1), Inches(1), Inches(4), Inches(2))
    table_shape.table.cell(0, 0).text = "Table Head"
    table_shape.table.cell(0, 1).text = "Head 2"
    table_shape.table.cell(1, 0).text = "Cell 1"
    table_shape.table.cell(1, 1).text = "Cell 2"
    prs.save(str(pptx_path))

    # XLSX on disk
    xlsx_path = tmp_path / "sample.xlsx"
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "DataSheet"
    ws.append(["A", "B"])
    ws.append([1, 2])
    wb.save(str(xlsx_path))

    return {
        "docx_path": docx_path,
        "pptx_path": pptx_path,
        "xlsx_path": xlsx_path,
        "corrupted_bytes": b"corrupted office archive stream",
    }


@when("parsing file paths, format hints, corrupted streams, and PPTX table shapes")
def when_parsing_office_disk_files(office_context: dict[str, Any]) -> None:
    docx_parser = DocxParser()
    pptx_parser = PptxParser()
    xlsx_parser = XlsxParser()

    # Supports checks
    office_context["docx_supports"] = docx_parser.supports(".docx") and not docx_parser.supports("")
    office_context["pptx_supports"] = pptx_parser.supports("PPTX") and not pptx_parser.supports(
        "pdf"
    )
    office_context["xlsx_supports"] = xlsx_parser.supports("xlsx") and not xlsx_parser.supports("")

    # Parsing Path objects & str paths
    meta = ContextMetadata(title="Custom Title")
    office_context["docx_doc"] = docx_parser.parse(office_context["docx_path"], metadata=meta)
    office_context["pptx_doc"] = pptx_parser.parse(str(office_context["pptx_path"]))
    office_context["xlsx_doc"] = xlsx_parser.parse(office_context["xlsx_path"])

    # Corrupted checks
    with pytest.raises(DocumentCorruptedError):
        pptx_parser.parse(office_context["corrupted_bytes"])

    with pytest.raises(DocumentCorruptedError):
        xlsx_parser.parse(office_context["corrupted_bytes"])

    with pytest.raises(ParserError):
        docx_parser.parse(cast("Any", 12345))


@then("all Office parser operations and exception handling should function correctly")
def then_check_office_disk_results(office_context: dict[str, Any]) -> None:
    assert office_context["docx_supports"] is True
    assert office_context["pptx_supports"] is True
    assert office_context["xlsx_supports"] is True

    docx_doc = office_context["docx_doc"]
    assert docx_doc.title == "Custom Title"
    assert "Disk DOCX Content" in docx_doc.content

    pptx_doc = office_context["pptx_doc"]
    assert "Table Head" in pptx_doc.content

    xlsx_doc = office_context["xlsx_doc"]
    assert "DataSheet" in xlsx_doc.content
    assert "| A | B |" in xlsx_doc.content

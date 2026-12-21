"""Deterministic builders for golden PDF, DOCX, PPTX, and XLSX fidelity fixtures."""

from __future__ import annotations

import io
import zipfile
from typing import TYPE_CHECKING
from xml.etree import ElementTree as ET

import docx
import openpyxl
from openpyxl.comments import Comment
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.util import Inches

if TYPE_CHECKING:
    from pathlib import Path


def _escape_pdf_text(value: str) -> str:
    return value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def build_golden_pdf(output_path: Path) -> Path:
    """Build a deterministic PDF with body text and a bordered 2x2 table grid."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    summary = (
        "Executive summary discussing quarterly performance metrics "
        "and strategic outlook across core product lines."
    )
    commands = [
        "BT /F1 12 Tf 72 720 Td " + f"({_escape_pdf_text(summary)}) Tj ET",
        # Draw a crisp 2x2 table grid (x: 72..372, y: 600..660)
        "0.5 w",
        "72 660 m 372 660 l S",
        "72 630 m 372 630 l S",
        "72 600 m 372 600 l S",
        "72 600 m 72 660 l S",
        "222 600 m 222 660 l S",
        "372 600 m 372 660 l S",
        # Table cell text
        "BT /F1 11 Tf 82 640 Td (Metric) Tj ET",
        "BT /F1 11 Tf 232 640 Td (Value) Tj ET",
        "BT /F1 11 Tf 82 610 Td (ARR) Tj ET",
        "BT /F1 11 Tf 232 610 Td (12M) Tj ET",
    ]
    stream = "\n".join(commands).encode("latin-1")
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n"
        ),
        f"4 0 obj\n<< /Length {len(stream)} >>\nstream\n".encode()
        + stream
        + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    pdf = b"%PDF-1.4\n"
    offsets: list[int] = []
    for obj in objs:
        offsets.append(len(pdf))
        pdf += obj
    xref_pos = len(pdf)
    pdf += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    for off in offsets:
        pdf += f"{off:010d} 00000 n \n".encode()
    pdf += (
        f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode()
    )
    output_path.write_bytes(pdf)
    return output_path


def _inject_docx_xml_parts(docx_bytes: bytes) -> bytes:
    """Inject footnotes, endnotes, external hyperlink, and image alt-text into a DOCX zip."""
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


def build_golden_docx(output_path: Path) -> Path:
    """Build a golden DOCX with headers, footers, notes, links, lists, emphasis, and table."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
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
    output_path.write_bytes(_inject_docx_xml_parts(buf.getvalue()))
    return output_path


def build_golden_pptx(output_path: Path) -> Path:
    """Build a golden PPTX with speaker notes, grouped shapes, table, and chart labels."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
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

    prs.save(str(output_path))
    return output_path


def build_golden_xlsx(output_path: Path) -> Path:
    """Build a golden XLSX with visible table, cell comment, uncalculated formula, hidden sheet."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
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

    wb.save(output_path)
    return output_path

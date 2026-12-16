"""Deterministic, cross-OS Python builders for multi-format test fixtures."""

from __future__ import annotations

import getpass
import math
import struct
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path

import docx
import openpyxl
from PIL import Image, ImageDraw, ImageFont


@dataclass(frozen=True)
class CorpusArtifacts:
    """Paths to synthesized multi-format test corpus artifacts."""

    root_dir: Path
    pdf_path: Path
    ocr_pdf_path: Path
    docx_path: Path
    xlsx_path: Path
    wav_path: Path


def build_valid_pdf(
    output_path: Path,
    text: str = "NotebookBridge Synthetic PDF Corpus Document",
) -> Path:
    """Build a deterministic PDF with dynamically calculated byte xref offsets."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({escaped}) Tj ET".encode("latin-1")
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


def build_scanned_ocr_pdf(
    output_path: Path,
    text: str = "NOTEBOOKBRIDGE OCR CORPUS",
) -> Path:
    """Render high-contrast 300 DPI raster via Pillow and embed into PDF with dynamic xrefs."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (1200, 400), color="white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=32)
    draw.text((50, 150), text, fill="black", font=font)
    img.save(output_path, "PDF", resolution=300.0)
    return output_path


def build_docx(
    output_path: Path,
    title: str = "NotebookBridge Synthetic DOCX Document",
    heading: str = "Synthetic Corpus Section",
    body: str = "This deterministic document was generated for cross-format integration testing.",
) -> Path:
    """Build a deterministic DOCX document with title, heading, and body paragraphs."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc = docx.Document()
    doc.add_heading(title, level=1)
    doc.add_heading(heading, level=2)
    doc.add_paragraph(body)
    doc.save(str(output_path))
    return output_path


def build_xlsx(
    output_path: Path,
    sheet_title: str = "CorpusMetrics",
    headers: tuple[str, ...] = ("Metric", "Value", "Status"),
    rows: tuple[tuple[str, str, str], ...] = (
        ("Throughput", "120 docs/sec", "PASS"),
        ("ErrorRate", "0.0%", "OPTIMAL"),
        ("Determinism", "100%", "VERIFIED"),
    ),
) -> Path:
    """Build a deterministic XLSX workbook with sample tabular data."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_title
    ws.append(list(headers))
    for row in rows:
        ws.append(list(row))
    wb.save(output_path)
    return output_path


def build_wav(
    output_path: Path,
    duration_seconds: float = 0.25,
    sample_rate: int = 16000,
) -> Path:
    """Build a deterministic 16kHz mono 16-bit PCM WAV audio file."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    num_samples = int(duration_seconds * sample_rate)
    with wave.open(str(output_path), "wb") as wf:
        wf.setnchannels(1)  # Mono
        wf.setsampwidth(2)  # 16-bit PCM
        wf.setframerate(sample_rate)
        samples = []
        for i in range(num_samples):
            val = int(32767.0 * 0.5 * math.sin(2.0 * math.pi * 440.0 * i / sample_rate))
            samples.append(struct.pack("<h", val))
        wf.writeframes(b"".join(samples))
    return output_path


def build_all_corpus_artifacts(
    output_dir: Path | None = None,
) -> CorpusArtifacts:
    """Synthesize all 5 binary test corpus artifacts in target or temporary directory."""
    if output_dir is None:
        user = getpass.getuser()
        output_dir = Path(tempfile.gettempdir()) / f"opencode-{user}" / "corpus"
    output_dir.mkdir(parents=True, exist_ok=True)

    pdf_path = build_valid_pdf(output_dir / "corpus_sample.pdf")
    ocr_pdf_path = build_scanned_ocr_pdf(output_dir / "corpus_ocr.pdf")
    docx_path = build_docx(output_dir / "corpus_sample.docx")
    xlsx_path = build_xlsx(output_dir / "corpus_sample.xlsx")
    wav_path = build_wav(output_dir / "corpus_sample.wav")

    return CorpusArtifacts(
        root_dir=output_dir,
        pdf_path=pdf_path,
        ocr_pdf_path=ocr_pdf_path,
        docx_path=docx_path,
        xlsx_path=xlsx_path,
        wav_path=wav_path,
    )

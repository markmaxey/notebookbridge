"""Synthetic Multi-Format Offline Batch Scale Test Suite."""

import io
import time
from pathlib import Path
from typing import Any

import docx
import openpyxl
import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.domain.models import ContentHash, SourceDocument
from notebookbridge.domain.state import IngestionState
from notebookbridge.extractors.parsers import (
    DocumentCorruptedError,
    UnsupportedFormatError,
    parse_document,
)
from notebookbridge.services.consolidation import ConsolidationService

pytestmark = pytest.mark.batch_scale

scenarios("../features/e2e/synthetic_batch_scale.feature")


def _generate_synthetic_pdf_bytes(title: str, content_text: str) -> bytes:
    """Generate minimal valid PDF byte stream with title metadata and text stream."""
    stream_bytes = f"BT /F1 12 Tf 100 700 TD ({content_text}) ET".encode("latin-1")
    stream_len = len(stream_bytes)
    pdf_str = (
        "%PDF-1.4\n"
        "1 0 obj <</Type /Catalog /Pages 2 0 R /Info 6 0 R>> endobj\n"
        "2 0 obj <</Type /Pages /Kids [3 0 R] /Count 1>> endobj\n"
        "3 0 obj <</Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        "/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R>> endobj\n"
        "4 0 obj <</Type /Font /Subtype /Type1 /BaseFont /Helvetica>> endobj\n"
        f"5 0 obj <</Length {stream_len}>> stream\n"
        f"{stream_bytes.decode('latin-1')}\n"
        "endstream endobj\n"
        f"6 0 obj <</Title ({title})>> endobj\n"
        "xref\n"
        "0 7\n"
        "0000000000 65535 f\n"
        "0000000009 00000 n\n"
        "0000000072 00000 n\n"
        "0000000127 00000 n\n"
        "0000000254 00000 n\n"
        "0000000313 00000 n\n"
        "0000000409 00000 n\n"
        "trailer <</Size 7 /Root 1 0 R /Info 6 0 R>>\n"
        "startxref\n"
        "470\n"
        "%%EOF"
    )
    return pdf_str.encode("latin-1")


@pytest.fixture
def batch_context() -> dict[str, Any]:
    """Shared execution context dictionary for synthetic batch scale test steps."""
    return {
        "valid_documents": [],
        "duplicates": [],
        "quarantined": [],
        "bundles": [],
        "elapsed_time": 0.0,
        "pipeline_crashed": False,
    }


@given(
    "a synthetic batch of 50 multi-format files including PDF, DOCX, XLSX, HTML, and audio stubs"
)
def given_synthetic_multi_format_batch(batch_context: dict[str, Any], tmp_path: Path) -> None:
    """Generate 50 synthetic multi-format test files in temporary directory."""
    batch_dir = tmp_path / "synthetic_batch"
    batch_dir.mkdir(parents=True, exist_ok=True)
    files: list[Path] = []

    # 1. Generate 8 PDF files
    for i in range(8):
        pdf_path = batch_dir / f"doc_{i:02d}.pdf"
        pdf_bytes = _generate_synthetic_pdf_bytes(
            title=f"Synthetic PDF Document {i}",
            content_text=f"Sample PDF paragraph content block {i}.",
        )
        pdf_path.write_bytes(pdf_bytes)
        files.append(pdf_path)

    # 2. Generate 10 DOCX files
    for i in range(10):
        docx_path = batch_dir / f"report_{i:02d}.docx"
        doc = docx.Document()
        doc.add_heading(f"Synthetic DOCX Document {i}", level=1)
        doc.add_paragraph(f"Detailed section paragraph content for DOCX document {i}.")
        doc_buf = io.BytesIO()
        doc.save(doc_buf)
        docx_path.write_bytes(doc_buf.getvalue())
        files.append(docx_path)

    # 3. Generate 10 XLSX files
    for i in range(10):
        xlsx_path = batch_dir / f"data_{i:02d}.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = f"DataSheet_{i}"
        ws.append(["Metric", "Value", "Status"])
        ws.append([f"Metric_{i}_A", 100 + i, "Active"])
        ws.append([f"Metric_{i}_B", 200 + i, "Pending"])
        xlsx_buf = io.BytesIO()
        wb.save(xlsx_buf)
        xlsx_path.write_bytes(xlsx_buf.getvalue())
        files.append(xlsx_path)

    # 4. Generate 10 HTML files
    for i in range(10):
        html_path = batch_dir / f"page_{i:02d}.html"
        html_content = (
            f"<html><head><title>Web Resource {i}</title></head>"
            f"<body><h1>Web Resource Title {i}</h1>"
            f"<p>HTML body content paragraph for web resource {i}.</p></body></html>"
        )
        html_path.write_text(html_content, encoding="utf-8")
        files.append(html_path)

    # 5. Generate 6 TXT / Markdown files
    for i in range(6):
        txt_path = batch_dir / f"note_{i:02d}.txt"
        txt_content = (
            f"# Plain Text Note {i}\nSynthetic markdown and plain text notes content for index {i}."
        )
        txt_path.write_text(txt_content, encoding="utf-8")
        files.append(txt_path)

    # 6. Generate 2 Duplicate files (exact byte payload copies of existing DOCX and HTML)
    dup_docx = batch_dir / "dup_report_00.docx"
    dup_docx.write_bytes((batch_dir / "report_00.docx").read_bytes())
    files.append(dup_docx)

    dup_html = batch_dir / "dup_page_00.html"
    dup_html.write_text((batch_dir / "page_00.html").read_text(encoding="utf-8"), encoding="utf-8")
    files.append(dup_html)

    # 7. Generate 2 Audio stub files (.mp3 and .wav)
    mp3_path = batch_dir / "podcast_ep1.mp3"
    mp3_path.write_bytes(b"ID3\x03\x00\x00\x00\x00\x00\x00HeaderStub")
    files.append(mp3_path)

    wav_path = batch_dir / "audio_interview.wav"
    wav_path.write_bytes(b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00")
    files.append(wav_path)

    # 8. Generate 2 Corrupted / Invalid files
    corrupt_pdf = batch_dir / "corrupt_document.pdf"
    corrupt_pdf.write_bytes(b"NOT_A_VALID_PDF_HEADER_BYTE_STREAM")
    files.append(corrupt_pdf)

    corrupt_docx = batch_dir / "corrupt_archive.docx"
    corrupt_docx.write_bytes(b"PK\x03\x04CorruptZipHeaderTrashBytes")
    files.append(corrupt_docx)

    assert len(files) == 50
    batch_context["batch_files"] = files
    batch_context["state_file"] = tmp_path / "batch_state.json"


@when("the offline batch ingestion pipeline processes all synthetic documents")
def when_process_synthetic_batch(batch_context: dict[str, Any]) -> None:
    """Execute offline ingestion, deduplication, state saving, and consolidation across batch."""
    files: list[Path] = batch_context["batch_files"]
    state_file: Path = batch_context["state_file"]

    repo = AtomicJsonStateRepository(state_file)
    state = IngestionState()
    consolidation_service = ConsolidationService(default_max_words=500_000)

    seen_hashes: set[str] = set()
    valid_documents: list[SourceDocument] = []
    duplicates: list[dict[str, Any]] = []
    quarantined: list[dict[str, Any]] = []

    start_time = time.perf_counter()

    try:
        for file_path in files:
            try:
                doc = parse_document(file_path)
                content_hash_obj = ContentHash.from_payload(doc.content)
                hash_val = content_hash_obj.hash_value

                if hash_val in seen_hashes:
                    duplicates.append(
                        {
                            "filename": file_path.name,
                            "hash": hash_val,
                            "doc_id": doc.id,
                        }
                    )
                else:
                    seen_hashes.add(hash_val)
                    valid_documents.append(doc)
                    state.register_source(
                        source_id=doc.id,
                        content_hash=hash_val,
                        notebooklm_id=f"nlm_{doc.id}",
                    )
            except (DocumentCorruptedError, UnsupportedFormatError, ValueError, OSError) as exc:
                quarantined.append(
                    {
                        "filename": file_path.name,
                        "error_type": type(exc).__name__,
                        "reason": str(exc),
                    }
                )

        repo.save(state)
        bundles = consolidation_service.consolidate(
            valid_documents, notebook_name="Synthetic_Batch_Scale"
        )
        elapsed_time = time.perf_counter() - start_time

        batch_context["valid_documents"] = valid_documents
        batch_context["duplicates"] = duplicates
        batch_context["quarantined"] = quarantined
        batch_context["bundles"] = bundles
        batch_context["elapsed_time"] = elapsed_time
        batch_context["pipeline_crashed"] = False
    except Exception as exc:
        batch_context["pipeline_crashed"] = True
        batch_context["crash_error"] = str(exc)
        raise


@then("all valid documents are parsed into source documents")
def then_verify_valid_documents_parsed(batch_context: dict[str, Any]) -> None:
    """Verify that all non-corrupt, supported files are parsed into SourceDocument entities."""
    valid_docs: list[SourceDocument] = batch_context["valid_documents"]
    duplicates: list[dict[str, Any]] = batch_context["duplicates"]
    quarantined: list[dict[str, Any]] = batch_context["quarantined"]

    assert len(valid_docs) > 0, "Expected valid parsed documents, got 0"
    total_processed = len(valid_docs) + len(duplicates) + len(quarantined)
    assert total_processed == 50, f"Expected 50 total processed files, got {total_processed}"

    for doc in valid_docs:
        assert isinstance(doc, SourceDocument)
        assert doc.id
        assert doc.title


@then("SHA-256 deduplication correctly filters duplicate content")
def then_verify_sha256_deduplication(batch_context: dict[str, Any]) -> None:
    """Verify that identical content payloads are detected via SHA-256 hashes."""
    duplicates: list[dict[str, Any]] = batch_context["duplicates"]
    assert len(duplicates) >= 2, f"Expected at least 2 duplicates, got {len(duplicates)}"

    for dup in duplicates:
        content_hash = dup["hash"]
        assert len(content_hash) == 64
        # Validate that hash matches SHA-256 regex pattern
        assert ContentHash.from_string(content_hash).hash_value == content_hash


@then("corrupted files are safely quarantined without crashing the pipeline")
def then_verify_error_quarantine(batch_context: dict[str, Any]) -> None:
    """Verify that corrupt and unsupported files are quarantined without crashing execution."""
    quarantined: list[dict[str, Any]] = batch_context["quarantined"]
    pipeline_crashed: bool = batch_context["pipeline_crashed"]

    assert pipeline_crashed is False, "Pipeline crashed during batch processing"
    assert len(quarantined) >= 4, f"Expected at least 4 quarantined files, got {len(quarantined)}"

    quarantined_filenames = {item["filename"] for item in quarantined}
    assert "corrupt_document.pdf" in quarantined_filenames
    assert "corrupt_archive.docx" in quarantined_filenames
    assert "podcast_ep1.mp3" in quarantined_filenames
    assert "audio_interview.wav" in quarantined_filenames


@then("the total execution time is under 5.0 seconds")
def then_verify_performance_budget(batch_context: dict[str, Any]) -> None:
    """Verify that 50 synthetic multi-format files are processed under 5.0 seconds."""
    elapsed_time: float = batch_context["elapsed_time"]
    assert elapsed_time < 5.0, f"Batch execution took {elapsed_time:.4f}s, exceeding 5.0s budget"

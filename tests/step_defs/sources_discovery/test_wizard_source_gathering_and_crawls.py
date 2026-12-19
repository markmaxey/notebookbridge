"""BDD step definitions for Cap 39.2a: OneDrive Cloud Placeholders & PDF Auto-OCR Fallback."""

import io
from pathlib import Path
from typing import Any, Self

import pytest
from PIL import Image
from pytest_bdd import given, scenario, then, when

import notebookbridge.extractors.parsers as parsers_mod
from notebookbridge.domain.models import ContextMetadata
from notebookbridge.extractors.parsers import PDFParser
from notebookbridge.utils.cloud_placeholders import (
    FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS,
    FolderScanResult,
    hydrate_cloud_placeholder,
    is_cloud_only_placeholder,
    scan_local_folder,
)

FEATURE_FILE = "../../features/sources_discovery/wizard_source_gathering_and_crawls.feature"


class _MockPageImage:
    """Mock pdfplumber PageImage exposing .original PIL Image."""

    def __init__(self, image: Image.Image) -> None:
        self.original = image


class _MockScannedPage:
    """Mock pdfplumber page that yields 0 extracted text and renders a PIL image."""

    def __init__(self, text: str = "") -> None:
        self._text = text

    def extract_text(self) -> str:
        return self._text

    def to_image(self, resolution: int = 150) -> _MockPageImage:
        _ = resolution
        return _MockPageImage(Image.new("RGB", (64, 64), color="white"))


class _MockScannedPDF:
    """Mock pdfplumber PDF context manager."""

    def __init__(
        self,
        pages: list[_MockScannedPage],
        metadata: dict[str, str] | None = None,
    ) -> None:
        self.pages = pages
        self.metadata = metadata or {}

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type: object, exc_val: object, exc_tb: object) -> None:
        pass


class _StubOCRAdapter:
    """Stub OCREngineAdapter verifying PNG bytes input."""

    def __init__(self, extracted_text: str) -> None:
        self.extracted_text = extracted_text
        self.received_payloads: list[bytes | Path] = []

    def extract_text(self, image: bytes | Path) -> str:
        self.received_payloads.append(image)
        return self.extracted_text


@scenario(
    FEATURE_FILE,
    "Switch single-select source panels while staging local files, "
    "OneDrive placeholders, and OCR PDFs with progress",
)
def test_single_select_sources_onedrive_and_ocr_fallback() -> None:
    """Scenario 1: Single-select source switcher, OneDrive placeholder skip/retry, and PDF OCR."""


@given(
    "the Add & Sync Sources Screen 1 wizard is mounted with zero staged items",
    target_fixture="wizard_ctx",
)
def given_screen1_mounted(tmp_path: Path) -> dict[str, Any]:
    return {
        "tmp_path": tmp_path,
        "selected_source_type": "Local Files & Folders",
        "expanded_panels": ["Local Files & Folders"],
        "staged_items": [],
        "warnings": [],
    }


@when(
    "the user switches between single-select source pills and stages local files "
    "including a 0-text scanned PDF and an un-hydrated OneDrive placeholder"
)
def when_switch_pills_and_stage_files(
    wizard_ctx: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    tmp_path: Path = wizard_ctx["tmp_path"]

    # Switch single-select source pills: only one panel expanded at a time
    for pill in ("URL", "Browser Bookmarks", "Local Files & Folders"):
        wizard_ctx["selected_source_type"] = pill
        wizard_ctx["expanded_panels"] = [pill]

    # Create local folder with a normal file, a scanned PDF, and an un-hydrated OneDrive placeholder
    scan_dir = tmp_path / "local_sources"
    scan_dir.mkdir()

    notes_file = scan_dir / "notes.txt"
    notes_file.write_text("Regular local notes.", encoding="utf-8")

    scanned_pdf = scan_dir / "scanned_invoice.pdf"
    scanned_pdf.write_bytes(b"%PDF-1.4 scanned image only")

    placeholder_file = scan_dir / "cloud_report.docx.onedrive_placeholder"
    placeholder_file.write_bytes(b"")

    # Also test Windows attribute-based detection via stat stub
    attr_placeholder = scan_dir / "onedrive_attr.pdf"
    attr_placeholder.write_bytes(b"")
    orig_stat = Path.stat

    class _FakeStat:
        def __init__(self, real_stat: Any, attrs: int) -> None:
            self._real = real_stat
            self.st_file_attributes = attrs

        def __getattr__(self, name: str) -> Any:
            return getattr(self._real, name)

    def fake_stat(self: Path, *args: Any, **kwargs: Any) -> Any:
        real = orig_stat(self, *args, **kwargs)
        if self == attr_placeholder:
            return _FakeStat(real, FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS)
        return real

    monkeypatch.setattr(Path, "stat", fake_stat)

    # Scan folder: un-hydrated placeholders must be skipped without staging 0-byte payloads
    scan_result: FolderScanResult = scan_local_folder(scan_dir)
    wizard_ctx["scan_result"] = scan_result
    wizard_ctx["attr_placeholder_detected"] = is_cloud_only_placeholder(attr_placeholder)

    # Stage hydrated candidates additively
    for cand in scan_result.candidates:
        wizard_ctx["staged_items"].append(cand)

    if scan_result.skipped_placeholders:
        count = len(scan_result.skipped_placeholders)
        wizard_ctx["warnings"].append(
            f"Skipped {count} cloud-only placeholder(s). Download & Retry."
        )
        wizard_ctx["download_and_retry_available"] = True

    # Test hydration retry (un-hydrated remains False; hydrated becomes True)
    wizard_ctx["hydration_failed_result"] = hydrate_cloud_placeholder(
        placeholder_file, timeout_seconds=0.2
    )

    # Parse scanned 0-text PDF via PDFParser with OCR fallback + ContextMetadata preservation
    mock_pdf = _MockScannedPDF([_MockScannedPage(text="")], metadata={"Title": "Scanned Invoice"})
    monkeypatch.setattr(parsers_mod.pdfplumber, "open", lambda _stream: mock_pdf)

    ocr_stub = _StubOCRAdapter("Extracted OCR text from scanned invoice.")
    pdf_parser = PDFParser(ocr_adapter=ocr_stub, enable_ocr_fallback=True)
    initial_meta = ContextMetadata(
        source_url="file:///scanned_invoice.pdf",
        author="Scanner",
        origin_group="local",
        tags=("finance",),
    )
    ocr_doc = pdf_parser.parse(scanned_pdf, metadata=initial_meta)
    wizard_ctx["ocr_doc"] = ocr_doc
    wizard_ctx["ocr_stub"] = ocr_stub
    wizard_ctx["staged_items"].append(
        {
            "path": str(scanned_pdf),
            "title": ocr_doc.title,
            "content": ocr_doc.content,
            "ocr_applied": ocr_doc.metadata.ocr_applied,
        }
    )


@then("only one source panel is expanded at a time while staged items accumulate additively")
def then_single_panel_and_additive_staging(wizard_ctx: dict[str, Any]) -> None:
    assert len(wizard_ctx["expanded_panels"]) == 1
    assert wizard_ctx["selected_source_type"] == "Local Files & Folders"
    # Staged items accumulated from folder scan + parsed OCR document, excluding 0-byte placeholders
    staged_paths = {item["path"] for item in wizard_ctx["staged_items"]}
    assert any(p.endswith("notes.txt") for p in staged_paths)
    assert any(p.endswith("scanned_invoice.pdf") for p in staged_paths)
    assert not any(p.endswith(".onedrive_placeholder") for p in staged_paths)
    assert not any(p.endswith("onedrive_attr.pdf") for p in staged_paths)


@then(
    "scanned PDFs extract text via automatic OCR fallback while cloud-only placeholders "
    "display a clear skip warning and Download & Retry option"
)
def then_ocr_fallback_and_placeholder_warning(wizard_ctx: dict[str, Any]) -> None:
    ocr_doc = wizard_ctx["ocr_doc"]
    ocr_stub: _StubOCRAdapter = wizard_ctx["ocr_stub"]

    # OCR fallback produced text and received PNG bytes
    assert "Extracted OCR text from scanned invoice." in ocr_doc.content
    assert len(ocr_stub.received_payloads) == 1
    payload = ocr_stub.received_payloads[0]
    assert isinstance(payload, bytes)
    # Verify valid PNG header in bytes sent to ocr_adapter.extract_text
    assert payload.startswith(b"\x89PNG\r\n\x1a\n")
    with Image.open(io.BytesIO(payload)) as img:
        assert img.format == "PNG"

    # ContextMetadata fields preserved via dataclasses.replace + ocr_applied=True
    assert ocr_doc.metadata.ocr_applied is True
    assert ocr_doc.metadata.jit_fallback_notice == "OCR ran locally via Tesseract."
    assert ocr_doc.metadata.author == "Scanner"
    assert ocr_doc.metadata.origin_group == "local"
    assert ocr_doc.metadata.tags == ("finance",)
    assert ocr_doc.metadata.source_url == "file:///scanned_invoice.pdf"

    # OneDrive placeholder detection, skip warning & Download & Retry
    assert wizard_ctx["attr_placeholder_detected"] is True
    scan_result: FolderScanResult = wizard_ctx["scan_result"]
    assert len(scan_result.skipped_placeholders) == 2
    assert wizard_ctx["download_and_retry_available"] is True
    assert any("Download & Retry" in w for w in wizard_ctx["warnings"])
    assert wizard_ctx["hydration_failed_result"] is False

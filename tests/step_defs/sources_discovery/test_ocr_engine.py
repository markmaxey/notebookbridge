"""BDD step definitions for OCREngineAdapter and image preprocessing."""

import io
from pathlib import Path
from typing import Any
from unittest.mock import patch

from PIL import Image, ImageDraw
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.ocr_engine import (
    ImagePreprocessingOptions,
    OCREngineAdapter,
    OCREngineUnavailableError,
    OCRExtractionError,
    sanitize_ocr_text,
)
from notebookbridge.domain.models import ContextMetadata, SourceDocument

scenarios("../../features/sources_discovery/ocr_engine.feature")


def create_sample_image_bytes() -> bytes:
    """Create a simple in-memory image with text rendered."""
    img = Image.new("RGB", (200, 50), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((10, 10), "Hello World", fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# Scenario: Checking OCR engine availability


@given("an OCREngineAdapter instance", target_fixture="context")
def given_ocr_adapter() -> dict[str, Any]:
    return {"adapter": OCREngineAdapter(tesseract_cmd="/usr/bin/tesseract")}


@when("checking system availability via is_available")
def check_availability(context: dict[str, Any]) -> None:
    adapter: OCREngineAdapter = context["adapter"]
    context["available"] = adapter.is_available()


@then("it should return a boolean status indicating whether pytesseract binary is reachable")
def verify_availability_status(context: dict[str, Any]) -> None:
    assert isinstance(context["available"], bool)


# Scenario: Preprocessing image bytes with grayscale and binarization


@given("a raw image containing sample text image bytes", target_fixture="context")
def setup_raw_image() -> dict[str, Any]:
    raw_bytes = create_sample_image_bytes()
    return {"adapter": OCREngineAdapter(), "raw_bytes": raw_bytes}


@when("preprocessed through OCREngineAdapter with binarization enabled")
def preprocess_image(context: dict[str, Any]) -> None:
    adapter: OCREngineAdapter = context["adapter"]
    options = ImagePreprocessingOptions(
        grayscale=True, binarize=True, deskew=False, contrast_factor=1.2
    )
    context["cleaned_bytes"] = adapter.preprocess_image(context["raw_bytes"], options=options)


@then("it should return cleaned image bytes")
def verify_cleaned_bytes(context: dict[str, Any]) -> None:
    cleaned = context["cleaned_bytes"]
    assert isinstance(cleaned, bytes)
    assert len(cleaned) > 0
    img = Image.open(io.BytesIO(cleaned))
    assert img.mode in ("L", "1", "RGB")


# Scenario: Extracting scanned text into a SourceDocument


@given("an image file with readable printed text", target_fixture="context")
def setup_image_file(tmp_path: Path) -> dict[str, Any]:
    raw_bytes = create_sample_image_bytes()
    file_path = tmp_path / "scanned_doc.png"
    file_path.write_bytes(raw_bytes)
    return {"adapter": OCREngineAdapter(), "image_path": file_path}


@when("text is extracted via extract_to_source_document")
def extract_source_doc(context: dict[str, Any]) -> None:
    adapter: OCREngineAdapter = context["adapter"]
    meta = ContextMetadata(title="Scanned Page 1", source_url="file://scanned_doc.png")
    with patch.object(adapter, "extract_text", return_value="Hello World"):
        doc = adapter.extract_to_source_document(context["image_path"], metadata=meta)
        context["source_doc"] = doc


@then("the resulting SourceDocument should contain the extracted text and image metadata")
def verify_source_doc(context: dict[str, Any]) -> None:
    doc: SourceDocument = context["source_doc"]
    assert doc.title == "Scanned Page 1"
    assert doc.content == "Hello World"
    assert doc.metadata.source_url == "file://scanned_doc.png"


# Scenario: Attempting OCR extraction when engine is unavailable raises OCREngineUnavailableError


@given(
    "an OCREngineAdapter configured to simulate missing Tesseract binary",
    target_fixture="context",
)
def missing_tesseract_adapter() -> dict[str, Any]:
    return {"adapter": OCREngineAdapter()}


@when("extract_text is called")
def call_extract_text_unavailable(context: dict[str, Any]) -> None:
    adapter: OCREngineAdapter = context["adapter"]
    with patch.object(adapter, "is_available", return_value=False):
        try:
            adapter.extract_text(b"fake_image_data")
        except Exception as exc:  # noqa: BLE001
            context["exception"] = exc


@then("it should raise OCREngineUnavailableError")
def verify_unavailable_error(context: dict[str, Any]) -> None:
    assert isinstance(context.get("exception"), OCREngineUnavailableError)


# Scenario: Sanitizing raw OCR text output with non-printable characters


@given("raw text with non-printable characters", target_fixture="context")
def raw_text_with_control_chars() -> dict[str, Any]:
    return {"raw_text": "Hello\x00 World!\x07\x1b\x0c Clean text\nLine 2\tEnd"}


@when("OCR text is sanitized")
def sanitize_text_step(context: dict[str, Any]) -> None:
    context["sanitized_text"] = sanitize_ocr_text(context["raw_text"])


@then("non-printable ASCII control codes should be removed")
def verify_sanitized_text(context: dict[str, Any]) -> None:
    sanitized = context["sanitized_text"]
    assert "\x00" not in sanitized
    assert "\x07" not in sanitized
    assert "\x1b" not in sanitized
    assert "\x0c" not in sanitized
    assert "Hello World! Clean text\nLine 2\tEnd" in sanitized


# Scenario: Handling PyTesseract extraction errors as OCRExtractionError


@given(
    "an available OCREngineAdapter with mock PyTesseract throwing an internal error",
    target_fixture="context",
)
def error_ocr_adapter() -> dict[str, Any]:
    return {"adapter": OCREngineAdapter()}


@when("extract_text is executed")
def execute_extract_text_with_error(context: dict[str, Any]) -> None:
    adapter: OCREngineAdapter = context["adapter"]
    with (
        patch.object(adapter, "is_available", return_value=True),
        patch("pytesseract.image_to_string", side_effect=RuntimeError("PyTesseract engine failed")),
    ):
        try:
            adapter.extract_text(b"fake_image_bytes")
        except Exception as exc:  # noqa: BLE001
            context["exception"] = exc


@then("it should raise OCRExtractionError")
def verify_extraction_error(context: dict[str, Any]) -> None:
    assert isinstance(context.get("exception"), OCRExtractionError)


# Scenario: Default metadata generation when extracting to SourceDocument


@given("image bytes and no provided ContextMetadata", target_fixture="context")
def setup_image_bytes_no_meta() -> dict[str, Any]:
    raw_bytes = create_sample_image_bytes()
    return {"adapter": OCREngineAdapter(), "raw_bytes": raw_bytes}


@when("extract_to_source_document is called without metadata")
def extract_without_metadata(context: dict[str, Any]) -> None:
    adapter: OCREngineAdapter = context["adapter"]
    with patch.object(adapter, "extract_text", return_value="Scanned content text"):
        doc = adapter.extract_to_source_document(context["raw_bytes"], metadata=None)
        context["source_doc"] = doc


@then("it should create a SourceDocument with default title and URL")
def verify_default_metadata_doc(context: dict[str, Any]) -> None:
    doc: SourceDocument = context["source_doc"]
    assert doc.title == "Scanned Document"
    assert doc.content == "Scanned content text"
    assert doc.metadata.source_url == "ocr://image"

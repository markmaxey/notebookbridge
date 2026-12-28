"""BDD test for plain-English scanned PDF OCR fallback warning copy (#77)."""
# ruff: noqa: SLF001

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.ocr_engine import OCRError
from notebookbridge.extractors.parsers import PDFParser

FEATURE_FILE = "../../features/sources_discovery/pdf_ocr_friendly_warning.feature"


class _UnavailableOCRAdapter:
    def extract_text(self, *_args: Any, **_kwargs: Any) -> str:
        msg = "Tesseract not installed"
        raise OCRError(msg)


@scenario(
    FEATURE_FILE,
    "Scanned PDF page without OCR engine emits plain-English guidance",
)
def test_scanned_pdf_ocr_friendly_warning() -> None:
    """Issue #77: Plain-English warning when scanned PDF lacks OCR engine."""


@given("a scanned PDF page with images and no selectable text", target_fixture="ctx")
def given_scanned_pdf_page() -> dict[str, Any]:
    page = SimpleNamespace(
        extract_text=lambda: "",
        images=[{"name": "Im0"}],
        extract_tables=list,
        annots=[],
    )
    return {"page": page, "warnings": []}


@given("no OCR engine is available")
def given_no_ocr_engine(ctx: dict[str, Any]) -> None:
    ctx["parser"] = PDFParser(enable_ocr_fallback=True)
    ctx["ocr_adapter"] = _UnavailableOCRAdapter()


@when("PDF extraction runs on that page")
def when_extract_single_page(ctx: dict[str, Any]) -> None:
    parser: PDFParser = ctx["parser"]

    def _raise_ocr(*_args: Any, **_kwargs: Any) -> str:
        msg = "Tesseract not installed"
        raise OCRError(msg)

    parser._ocr_single_page = _raise_ocr  # type: ignore[method-assign]
    parser._extract_single_pdf_page(
        ctx["page"],
        1,
        ctx["ocr_adapter"],
        ctx["warnings"],
    )


@then("the fidelity warning uses plain-English scanned PDF guidance")
def then_plain_english_warning(ctx: dict[str, Any]) -> None:
    warnings: list[str] = ctx["warnings"]
    assert len(warnings) == 1
    msg = warnings[0]
    assert "Page 1" in msg
    assert "scanned" in msg.lower()
    assert "ocr" in msg.lower()
    assert "raw pdf" in msg.lower()


@then('does not emit opaque "OCR fallback unavailable or failed" wording')
def then_no_opaque_wording(ctx: dict[str, Any]) -> None:
    joined = " ".join(ctx["warnings"])
    assert "OCR fallback unavailable or failed" not in joined

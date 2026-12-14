# Layer 2.6: Bundled Tesseract OCR & OpenCV Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement `OCREngineAdapter` in [src/notebooklm/adapters/ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py) providing image preprocessing (grayscale, binarization, deskewing) and PyTesseract OCR text extraction for scanned documents and image files.

**Architecture:** `OCREngineAdapter` cleans raw images (`Pillow` / `OpenCV`) using grayscale conversion, adaptive thresholding, and deskew rotation before passing images to `pytesseract`. Cleaned text is encapsulated into `SourceDocument` domain entities with extracted page numbers and metadata. If system binaries or native libraries are missing, `is_available()` returns `False` and operations raise `OCREngineUnavailableError` rather than crashing unexpectedly.

**Tech Stack:** Python 3.11+, `pytesseract`, `Pillow`, OpenCV (optional/mocked), `pytest-bdd`, `uv`.

**Spec:** [docs/superpowers/specs/2026-12-09-egm-comprehensive-module-architecture.md](../specs/2026-12-09-egm-comprehensive-module-architecture.md) (Layer 2.6)

## Global Constraints

- Manage dependencies strictly via `uv`.
- Keep `src/notebooklm/domain/` 100% free of external runtime imports. Adapters in `src/notebooklm/adapters/` interface with OCR libraries.
- Require all tests to be written using `pytest-bdd` with executable `.feature` files (`tests/features/`) and step defs (`tests/step_defs/`).
- Verification gate: `uv run pytest`, `uv run ty check`, `uv run ruff check . && uv run ruff format --check .`.

## Review Focus

- **Binary Availability & Fallback Handling:** `is_available()` must safely report whether Tesseract is installed and return false without throwing unhandled exceptions.
- **Image Preprocessing Pipeline:** Grayscale, thresholding, and deskew functions must process Pillow/bytes images reliably.
- **Scanned Document Extraction:** `extract_text_from_image` must convert image inputs into clean text strings and structured `SourceDocument` objects.
- **Token Overflow / Non-Printable Sanitization (Pre-Mortem 4):** Raw OCR outputs containing garbage ASCII or non-printable glyphs must be sanitized before output.

---

### Task 1: Implement `OCREngineAdapter`, Image Preprocessing, and Scanned Text Extraction

**Files:**
- Create: [src/notebooklm/adapters/ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py)
- Modify: [src/notebooklm/adapters/__init__.py](../../../src/notebookbridge/adapters/__init__.py)
- Create: [tests/features/22_ocr_engine.feature](../../../tests/features/22_ocr_engine.feature)
- Create: [tests/step_defs/test_22_ocr_engine.py](../../../tests/step_defs/test_22_ocr_engine.py)

**Interfaces:**
- Produces: `OCRError(Exception)`, `OCREngineUnavailableError(OCRError)`, `OCRExtractionError(OCRError)`
- Produces: `ImagePreprocessingOptions(dataclass)` with `grayscale: bool = True`, `binarize: bool = True`, `deskew: bool = True`
- Produces: `OCREngineAdapter` with `is_available() -> bool`, `preprocess_image(image_bytes: bytes, options: ImagePreprocessingOptions | None = None) -> bytes`, `extract_text(image: bytes | Path, options: ImagePreprocessingOptions | None = None) -> str`, `extract_to_source_document(image: bytes | Path, metadata: ContextMetadata | None = None) -> SourceDocument`

- [ ] **Step 1: Write failing BDD test feature for OCR Engine Adapter**

Create [tests/features/22_ocr_engine.feature](../../../tests/features/22_ocr_engine.feature):
```gherkin
Feature: Bundled Tesseract OCR and OpenCV Engine
  Scenario: Checking OCR engine availability
    Given an OCREngineAdapter instance
    When checking system availability via is_available
    Then it should return a boolean status indicating whether pytesseract binary is reachable

  Scenario: Preprocessing image bytes with grayscale and binarization
    Given a raw image containing sample text image bytes
    When preprocessed through OCREngineAdapter with binarization enabled
    Then it should return cleaned image bytes

  Scenario: Extracting scanned text into a SourceDocument
    Given an image file with readable printed text
    When text is extracted via extract_to_source_document
    Then the resulting SourceDocument should contain the extracted text and image metadata

  Scenario: Attempting OCR extraction when engine is unavailable raises OCREngineUnavailableError
    Given an OCREngineAdapter configured to simulate missing Tesseract binary
    When extract_text is called
    Then it should raise OCREngineUnavailableError
```

- [ ] **Step 2: Implement step definitions in [tests/step_defs/test_22_ocr_engine.py](../../../tests/step_defs/test_22_ocr_engine.py)**

Create [tests/step_defs/test_22_ocr_engine.py](../../../tests/step_defs/test_22_ocr_engine.py) generating in-memory test images using `PIL.Image` and `PIL.ImageDraw` to draw text, testing preprocessing, mock/real tesseract calls, and error handling.

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_22_ocr_engine.py`
Expected: FAIL (module `notebooklm.adapters.ocr_engine` missing)

- [ ] **Step 4: Implement `OCREngineAdapter` in [src/notebooklm/adapters/ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py)**

```python
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image, ImageEnhance, ImageFilter, ImageOps

from notebooklm.domain.models import ContextMetadata, SourceDocument


class OCRError(Exception):
    """Base exception for OCR processing errors."""


class OCREngineUnavailableError(OCRError):
    """Raised when Tesseract OCR system binary or pytesseract library is not available."""


class OCRExtractionError(OCRError):
    """Raised when text extraction fails from an image."""


@dataclass
class ImagePreprocessingOptions:
    grayscale: bool = True
    binarize: bool = True
    deskew: bool = False
    contrast_factor: float = 1.5


class OCREngineAdapter:
    """Adapter wrapping PyTesseract OCR and image preprocessing."""

    def __init__(self, tesseract_cmd: str | None = None) -> None:
        self.tesseract_cmd = tesseract_cmd

    def is_available(self) -> bool:
        """Check if pytesseract and Tesseract OS binary are available."""
        ...

    def preprocess_image(
        self,
        image_bytes: bytes,
        options: ImagePreprocessingOptions | None = None,
    ) -> bytes:
        """Apply grayscale, contrast enhancement, and thresholding to image bytes."""
        ...

    def extract_text(
        self,
        image: bytes | Path,
        options: ImagePreprocessingOptions | None = None,
    ) -> str:
        """Extract plain text from image source using OCR."""
        ...

    def extract_to_source_document(
        self,
        image: bytes | Path,
        metadata: ContextMetadata | None = None,
        options: ImagePreprocessingOptions | None = None,
    ) -> SourceDocument:
        """Extract scanned image text into a SourceDocument entity."""
        ...
```

- Update [src/notebooklm/adapters/__init__.py](../../../src/notebookbridge/adapters/__init__.py) to export `OCREngineAdapter` and related classes.

- [ ] **Step 5: Run verification gate**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebooklm/adapters/ocr_engine.py src/notebooklm/adapters/__init__.py tests/features/22_ocr_engine.feature tests/step_defs/test_22_ocr_engine.py
git commit -m "feat(adapters): implement OCREngineAdapter with image preprocessing and PyTesseract"
```

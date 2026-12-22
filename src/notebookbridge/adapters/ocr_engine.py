"""Bundled Tesseract OCR & Pillow Image Preprocessing Adapter."""

import hashlib
import io
import logging
import math
import os
import re
import shutil
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageEnhance

from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.services.subprocess_guard import (
    SubprocessExecutionError,
    SubprocessGuard,
    SubprocessTimeoutError,
)

logger = logging.getLogger(__name__)

try:
    import pytesseract

    PYTESSERACT_AVAILABLE = True
except ImportError:
    PYTESSERACT_AVAILABLE = False
    pytesseract = None  # type: ignore[assignment]

DEFAULT_BINARIZE_THRESHOLD = 128


class OCRError(Exception):
    """Base exception for OCR processing errors."""


class OCREngineUnavailableError(OCRError):
    """Raised when Tesseract OCR system binary or pytesseract library is not available."""


class OCRExtractionError(OCRError):
    """Raised when text extraction fails from an image."""


def sanitize_ocr_text(text: str) -> str:
    """Sanitize raw OCR output by removing non-printable ASCII control characters.

    Keeps standard whitespace (newlines, tabs, space) and valid printable characters.
    """
    # Remove control characters except \t (0x09), \n (0x0A), \r (0x0D)
    sanitized = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", text)
    return sanitized.strip()


def resolve_windows_tesseract_cmd(
    env: Mapping[str, str] | None = None,
    platform_name: str | None = None,
) -> str | None:
    """Discover Tesseract OCR binary on Windows via standard installation paths."""
    if platform_name is None:
        platform_name = sys.platform
    if platform_name != "win32":
        return None

    # Check system PATH first
    which_cmd = shutil.which("tesseract")
    if which_cmd is not None:
        return which_cmd

    if env is None:
        env = os.environ

    prog_files = env.get("ProgramFiles", r"C:\Program Files")
    prog_files_x86 = env.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    local_app_data = env.get("LOCALAPPDATA")

    candidates: list[Path] = [
        Path(prog_files) / "Tesseract-OCR" / "tesseract.exe",
        Path(prog_files_x86) / "Tesseract-OCR" / "tesseract.exe",
    ]
    if local_app_data:
        candidates.append(Path(local_app_data) / "Programs" / "Tesseract-OCR" / "tesseract.exe")
    else:
        candidates.append(
            Path.home() / "AppData" / "Local" / "Programs" / "Tesseract-OCR" / "tesseract.exe"
        )

    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)

    return None


@dataclass
class ImagePreprocessingOptions:
    """Configuration options for OCR image preprocessing.

    Attributes:
        grayscale: Convert image to grayscale (``L``) before enhancement.
        binarize: Threshold image to pure black/white pixels.
        deskew: Reserved for future skew correction; currently a no-op because
            automatic deskewing is not implemented without a computer-vision dependency.
        contrast_factor: Pillow contrast enhancement multiplier (1.0 leaves contrast unchanged).
    """

    grayscale: bool = True
    binarize: bool = True
    deskew: bool = False
    contrast_factor: float = 1.5


class OCREngineAdapter:
    """Adapter wrapping PyTesseract OCR and image preprocessing."""

    def __init__(
        self,
        tesseract_cmd: str | None = None,
        subprocess_guard: SubprocessGuard | None = None,
        default_timeout: float = 30.0,
    ) -> None:
        if tesseract_cmd is None:
            tesseract_cmd = resolve_windows_tesseract_cmd()
        self.tesseract_cmd = tesseract_cmd
        self.default_timeout = default_timeout
        self.subprocess_guard = (
            subprocess_guard
            if subprocess_guard is not None
            else SubprocessGuard(default_timeout=default_timeout)
        )

    def is_available(self) -> bool:
        """Check if pytesseract and Tesseract OS binary are available."""
        if not PYTESSERACT_AVAILABLE or pytesseract is None:
            return False
        try:
            if self.tesseract_cmd:
                setattr(pytesseract.pytesseract, "tesseract_cmd", self.tesseract_cmd)  # noqa: B010
            pytesseract.get_tesseract_version()
        except Exception:  # noqa: BLE001
            return False
        else:
            return True

    def preprocess_image(
        self,
        image_bytes: bytes,
        options: ImagePreprocessingOptions | None = None,
    ) -> bytes:
        """Apply grayscale, contrast enhancement, and binarization to image bytes.

        Note:
            ``options.deskew`` is currently a reserved no-op; a warning is logged
            when it is set to ``True``.
        """
        options = options or ImagePreprocessingOptions()
        if options.deskew:
            logger.warning(
                "ImagePreprocessingOptions.deskew=True is currently unsupported and ignored"
            )
        with Image.open(io.BytesIO(image_bytes)) as opened:
            img = opened.copy()

        if options.grayscale and img.mode != "L":
            img = img.convert("L")

        if (
            isinstance(options.contrast_factor, bool)
            or not isinstance(options.contrast_factor, int | float)
            or not math.isfinite(options.contrast_factor)
            or options.contrast_factor < 0.0
        ):
            msg = "contrast_factor must be a finite non-negative number"
            raise ValueError(msg)

        if options.contrast_factor != 1.0:
            if img.mode in ("P", "1"):
                img = img.convert("L" if options.binarize else "RGB")
            enhancer = ImageEnhance.Contrast(img)
            img = enhancer.enhance(options.contrast_factor)

        if options.binarize:
            if img.mode != "L":
                img = img.convert("L")
            img = img.point(lambda p: 255 if p > DEFAULT_BINARIZE_THRESHOLD else 0, mode="L")

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    def extract_text(
        self,
        image: bytes | Path,
        options: ImagePreprocessingOptions | None = None,
        timeout: float | None = None,
    ) -> str:
        """Extract plain text from image source using OCR."""
        if not self.is_available() or pytesseract is None:
            msg = "Tesseract OCR binary or pytesseract library is not available on this system."
            raise OCREngineUnavailableError(msg)

        if isinstance(image, str | Path):
            path = Path(image)
            image_bytes = path.read_bytes()
        else:
            image_bytes = image

        effective_timeout = timeout if timeout is not None else self.default_timeout

        try:
            if options:
                image_bytes = self.preprocess_image(image_bytes, options)
            with Image.open(io.BytesIO(image_bytes)) as pil_img:
                raw_text = self.subprocess_guard.run_func(
                    pytesseract.image_to_string,
                    pil_img,
                    timeout=effective_timeout,
                )
        except SubprocessTimeoutError as err:
            msg = f"Failed to extract text via PyTesseract: timed out after {effective_timeout}s"
            raise OCRExtractionError(msg) from err
        except (SubprocessExecutionError, Exception) as err:
            if isinstance(err, OCRError):
                raise
            msg = f"Failed to extract text via PyTesseract: {err}"
            raise OCRExtractionError(msg) from err

        return sanitize_ocr_text(raw_text)

    def extract_to_source_document(
        self,
        image: bytes | Path,
        metadata: ContextMetadata | None = None,
        options: ImagePreprocessingOptions | None = None,
        timeout: float | None = None,
    ) -> SourceDocument:
        """Extract scanned image text into a SourceDocument entity."""
        text = self.extract_text(image, options=options, timeout=timeout)

        if isinstance(image, str | Path):
            image_path = Path(image)
            default_title = image_path.name
            default_url = image_path.resolve().as_uri()
        else:
            default_title = "Scanned Document"
            default_url = "ocr://image"

        if metadata is None:
            metadata = ContextMetadata(title=default_title, source_url=default_url)

        title = metadata.title or default_title
        digest_input = (
            str(Path(image).resolve()).encode("utf-8") if isinstance(image, str | Path) else image
        )
        doc_id = f"ocr_{hashlib.sha256(digest_input).hexdigest()[:8]}"

        return SourceDocument(
            id=doc_id,
            title=title,
            content=text,
            metadata=metadata,
        )

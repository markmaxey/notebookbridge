"""BDD step definitions for Feature 34.5: Git-Optimal Deterministic Multi-Format Corpus Builders."""

from __future__ import annotations

import io
import wave
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pdfplumber
import pytest
from PIL import Image
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.ocr_engine import OCREngineAdapter
from notebookbridge.extractors.parsers import CompositeDocumentParser

if TYPE_CHECKING:
    from tests.fixtures.corpus.builders import CorpusArtifacts

FEATURE_FILE = "../../features/packaging_ci/git_optimal_test_corpus.feature"


@pytest.fixture
def corpus_context() -> dict[str, Any]:
    """Shared scenario state container."""
    return {}


@scenario(
    FEATURE_FILE,
    "Deterministic Python builders generate valid PDF, scanned OCR, DOCX, XLSX, "
    "and WAV inputs alongside Git text snapshots",
)
def test_git_optimal_multi_format_test_corpus() -> None:
    """Scenario: Verify deterministic dynamic corpus builders and Git text snapshots."""


@given("lightweight text and DOM snapshots tracked in the Git repository")
def given_lightweight_text_and_dom_snapshots(
    corpus_context: dict[str, Any],
) -> None:
    repo_root = Path(__file__).resolve().parents[3]
    sample_dir = repo_root / "tests" / "fixtures" / "sample_sources"
    assert sample_dir.is_dir(), f"Expected fixtures directory: {sample_dir}"

    entries = list(sample_dir.iterdir())
    assert entries, f"Expected sample files in {sample_dir}"

    allowed_exts = {".html", ".md", ".txt", ".json"}
    for entry in entries:
        if entry.is_dir():
            continue
        assert entry.suffix.lower() in allowed_exts, (
            f"Binary file committed in Git working tree: {entry.name}"
        )
        content = entry.read_text(encoding="utf-8")
        assert len(content) > 0
        assert entry.stat().st_size < 100_000, f"Sample file too large: {entry.name}"

    corpus_context["repo_root"] = repo_root
    corpus_context["sample_dir"] = sample_dir


@when("test execution requests binary test corpus inputs")
def when_test_execution_requests_binary_test_corpus_inputs(
    synthetic_corpus: CorpusArtifacts,
    corpus_context: dict[str, Any],
) -> None:
    corpus_context["target_dir"] = synthetic_corpus.root_dir
    corpus_context["artifacts"] = synthetic_corpus


@then(
    "deterministic Python builders synthesize valid PDF, scanned OCR PDF, DOCX, XLSX, "
    "and WAV files into temporary directories"
)
def then_deterministic_builders_synthesize_valid_files(
    corpus_context: dict[str, Any],
) -> None:
    artifacts: CorpusArtifacts = corpus_context["artifacts"]
    target_dir: Path = corpus_context["target_dir"]
    repo_root: Path = corpus_context["repo_root"]

    assert artifacts.root_dir == target_dir
    assert target_dir.is_dir()

    expected_paths = [
        artifacts.pdf_path,
        artifacts.ocr_pdf_path,
        artifacts.docx_path,
        artifacts.xlsx_path,
        artifacts.wav_path,
    ]

    for path in expected_paths:
        assert path.exists(), f"Artifact path does not exist: {path}"
        assert path.stat().st_size > 0, f"Artifact is empty: {path}"
        assert path.is_relative_to(target_dir), (
            f"Artifact {path} must sit under temporary directory {target_dir}"
        )
        assert not path.is_relative_to(repo_root), (
            f"Artifact {path} must not be located within Git repository root {repo_root}"
        )


@then(
    "the generated binary artifacts validate cleanly against parser and OCR test suites "
    "across all supported operating systems"
)
def then_generated_artifacts_validate_cleanly(
    corpus_context: dict[str, Any],
) -> None:
    artifacts: CorpusArtifacts = corpus_context["artifacts"]
    parser = CompositeDocumentParser()

    # 1. Validate PDF parsing with CompositeDocumentParser and pdfplumber
    parsed_pdf = parser.parse(artifacts.pdf_path)
    assert parsed_pdf.title
    assert "NotebookBridge Synthetic PDF Corpus" in parsed_pdf.content

    with pdfplumber.open(artifacts.pdf_path) as pdf:
        assert len(pdf.pages) == 1
        page_text = pdf.pages[0].extract_text() or ""
        assert "NotebookBridge Synthetic PDF Corpus" in page_text

    # 2. Validate DOCX parsing
    parsed_docx = parser.parse(artifacts.docx_path)
    assert parsed_docx.title
    assert "NotebookBridge Synthetic DOCX Document" in parsed_docx.content

    # 3. Validate XLSX parsing
    parsed_xlsx = parser.parse(artifacts.xlsx_path)
    assert parsed_xlsx.title
    assert "CorpusMetrics" in parsed_xlsx.content or "Metric" in parsed_xlsx.content

    # 4. Validate WAV audio PCM format
    with wave.open(str(artifacts.wav_path), "rb") as wf:
        assert wf.getnchannels() == 1  # Mono
        assert wf.getsampwidth() == 2  # 16-bit
        assert wf.getframerate() == 16000  # 16 kHz
        assert wf.getnframes() > 0

    # 5. Validate OCR PDF raster extraction and OCR adapter preprocessing
    parsed_ocr_pdf = parser.parse(artifacts.ocr_pdf_path)
    assert parsed_ocr_pdf.title

    with pdfplumber.open(artifacts.ocr_pdf_path) as ocr_pdf:
        assert len(ocr_pdf.pages) == 1
        assert len(ocr_pdf.pages[0].images) >= 1
        image_stream = ocr_pdf.pages[0].images[0]["stream"]
        raw_image_bytes = image_stream.get_rawdata()
        assert len(raw_image_bytes) > 0

        # Validate Pillow can load raster bytes
        with Image.open(io.BytesIO(raw_image_bytes)) as pil_img:
            assert pil_img.size[0] > 0
            assert pil_img.size[1] > 0

        # Validate OCREngineAdapter can preprocess the raster
        ocr_adapter = OCREngineAdapter()
        preprocessed = ocr_adapter.preprocess_image(raw_image_bytes)
        assert len(preprocessed) > 0

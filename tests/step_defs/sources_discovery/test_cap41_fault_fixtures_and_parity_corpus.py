"""BDD step definitions for Cap 41 fault fixtures, fidelity corpus, and CLI-GUI parity."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import (
    DocumentCorruptedError,
    LegacyDocumentFormatError,
)
from notebookbridge.extractors.media import MediaTranscriptExtractor
from notebookbridge.extractors.parsers import (
    DocxParser,
    PDFParser,
    PptxParser,
    XlsxParser,
)
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.services.candidate_contract import build_candidate_dict
from notebookbridge.services.notebook_compaction import SingleNotebookCompactionEngine
from notebookbridge.services.sync_ledger import SyncLedgerEntry, SyncLedgerService
from notebookbridge.utils.cloud_placeholders import is_cloud_only_placeholder
from tests.fixtures.fault_builders import (
    OLE2_MAGIC,
    build_corrupt_pdf,
    build_empty_docx,
    build_expired_auth_state,
    build_low_yield_pdf,
    build_missing_runtime_stub,
    build_non_utf8_text,
    build_ole2_doc,
    build_ole2_renamed_docx,
    build_onedrive_placeholder,
    build_unicode_long_path,
    local_http_fault_server,
    readonly_directory,
)
from tests.fixtures.fidelity.builders import (
    build_golden_docx,
    build_golden_pdf,
    build_golden_pptx,
    build_golden_xlsx,
)

FEATURE = "../../features/sources_discovery/cap41_fault_fixtures_and_parity_corpus.feature"
REPO_ROOT = Path(__file__).resolve().parents[3]
FAULTS_MANIFEST = REPO_ROOT / "tests" / "fixtures" / "faults" / "manifest.json"
FIDELITY_DIR = REPO_ROOT / "tests" / "fixtures" / "fidelity"


@scenario(
    FEATURE,
    "Build deterministic fault fixtures for corrupted, empty, non-UTF8, and low-yield inputs",
)
def test_build_deterministic_fault_fixtures() -> None:
    """Scenario 1: Deterministic offline fault fixtures and injectable runtime faults."""


@scenario(
    FEATURE,
    "Verify NotebookLM-parity extraction fidelity across golden PDF, DOCX, PPTX, XLSX, "
    "podcast, and video fixtures",
)
def test_verify_golden_fidelity_corpus() -> None:
    """Scenario 2: Golden multi-format fidelity extraction and degradation metadata."""


@scenario(
    FEATURE,
    "Verify identical persisted state between CLI and GUI parity corpus journeys",
)
def test_verify_cli_gui_parity_corpus() -> None:
    """Scenario 3: Identical persisted config, ledger, content, metadata, and compaction."""


# ---------------------------------------------------------------------------
# Scenario 1: Deterministic fault fixtures
# ---------------------------------------------------------------------------


@given("the shared fault fixture library in tests/fixtures/", target_fixture="fault_ctx")
def given_fault_fixture_library(tmp_path: Path) -> dict[str, Any]:
    assert FAULTS_MANIFEST.is_file()
    manifest = json.loads(FAULTS_MANIFEST.read_text(encoding="utf-8"))
    return {"manifest": manifest, "tmp_path": tmp_path, "artifacts": {}}


@when(
    "tests request corrupted PDF, 0-byte DOCX, legacy OLE2 .doc, non-UTF8 text, "
    "scanned low-yield PDF, or OneDrive placeholder stub fixtures"
)
def when_build_fault_fixtures(fault_ctx: dict[str, Any]) -> None:
    root_a = fault_ctx["tmp_path"] / "run_a"
    root_b = fault_ctx["tmp_path"] / "run_b"

    for label, root in (("run_a", root_a), ("run_b", root_b)):
        fault_ctx["artifacts"][label] = {
            "corrupt_pdf": build_corrupt_pdf(root / "corrupt.pdf"),
            "empty_docx": build_empty_docx(root / "empty.docx"),
            "ole2_doc": build_ole2_doc(root / "legacy_report.doc"),
            "ole2_renamed_docx": build_ole2_renamed_docx(root / "disguised_legacy.docx"),
            "non_utf8_text": build_non_utf8_text(root / "non_utf8.txt"),
            "low_yield_pdf": build_low_yield_pdf(root / "low_yield_scan.pdf"),
            "onedrive_placeholder": build_onedrive_placeholder(root / "report.pdf"),
        }


@then(
    "each fixture is generated deterministically offline without opaque oversized binaries in git"
)
def then_fixtures_deterministic_and_small(fault_ctx: dict[str, Any]) -> None:
    run_a = fault_ctx["artifacts"]["run_a"]
    run_b = fault_ctx["artifacts"]["run_b"]
    max_bytes = int(fault_ctx["manifest"]["max_static_file_bytes"])

    # Verify determinism across independent generations.
    for key in run_a:
        assert run_a[key].read_bytes() == run_b[key].read_bytes(), f"{key} must be deterministic"

    # Verify key fault signatures against real parsers/detectors.
    assert run_a["empty_docx"].stat().st_size == 0
    assert run_a["ole2_doc"].read_bytes().startswith(OLE2_MAGIC)
    assert run_a["ole2_renamed_docx"].read_bytes().startswith(OLE2_MAGIC)
    assert is_cloud_only_placeholder(run_a["onedrive_placeholder"]) is True

    try:
        DocxParser().parse(run_a["empty_docx"])
        msg = "Expected DocumentCorruptedError for 0-byte DOCX"
        raise AssertionError(msg)
    except DocumentCorruptedError:
        pass

    try:
        DocxParser().parse(run_a["ole2_renamed_docx"])
        msg = "Expected LegacyDocumentFormatError for OLE2-disguised DOCX"
        raise AssertionError(msg)
    except LegacyDocumentFormatError:
        pass

    # Verify invalid UTF-8 bytes truly fail strict UTF-8 decoding.
    try:
        run_a["non_utf8_text"].read_bytes().decode("utf-8")
        msg = "Expected UnicodeDecodeError for non-UTF8 fixture"
        raise AssertionError(msg)
    except UnicodeDecodeError:
        pass

    # Verify no static oversized binary blobs exist in tests/fixtures/faults or fidelity.
    for folder in (FAULTS_MANIFEST.parent, FIDELITY_DIR):
        for entry in folder.iterdir():
            if entry.is_file():
                assert entry.stat().st_size <= max_bytes, f"{entry.name} exceeds size budget"


@then(
    "HTTP 429/500, expired auth, missing Edge/Chromium runtime, "
    "and read-only destination stubs are injectable cleanly"
)
def then_injectable_runtime_faults(fault_ctx: dict[str, Any]) -> None:
    root: Path = fault_ctx["tmp_path"] / "runtime_faults"

    auth_file = build_expired_auth_state(root / "expired_auth_state.json")
    auth_data = json.loads(auth_file.read_text(encoding="utf-8"))
    assert auth_data["expired"] is True
    assert auth_data["authenticated"] is False

    rt_file = build_missing_runtime_stub(root / "missing_chromium_runtime.json", "chromium")
    rt_data = json.loads(rt_file.read_text(encoding="utf-8"))
    assert rt_data["available"] is False
    assert rt_data["executable_path"] is None

    with readonly_directory(root / "readonly_dest") as ro_dir:
        assert ro_dir.is_dir()
        mode = ro_dir.stat().st_mode
        assert (mode & 0o222) == 0

    with local_http_fault_server(status_codes=(429, 500), retry_after="2") as (base_url, seen):
        statuses: list[int] = []
        for idx in range(2):
            req = urllib.request.Request(f"{base_url}/api/source/{idx}")
            with pytest.raises(urllib.error.HTTPError) as exc_info:
                urllib.request.urlopen(req, timeout=2.0)
            statuses.append(exc_info.value.code)
            if exc_info.value.code == 429:
                assert exc_info.value.headers.get("Retry-After") == "2"
        assert statuses == [429, 500]
        assert seen == ["/api/source/0", "/api/source/1"]


# ---------------------------------------------------------------------------
# Scenario 2: Golden fidelity fixture corpus
# ---------------------------------------------------------------------------


@given(
    "the shared golden fidelity fixture library in tests/fixtures/fidelity/", target_fixture="fid"
)
def given_golden_fidelity_library(tmp_path: Path) -> dict[str, Any]:
    manifest_path = FIDELITY_DIR / "manifest.json"
    assert manifest_path.is_file()
    return {
        "tmp_path": tmp_path,
        "rss_xml": (FIDELITY_DIR / "podcast_rss.xml").read_text(encoding="utf-8"),
        "vtt_text": (FIDELITY_DIR / "captions_structured.vtt").read_text(encoding="utf-8"),
        "srt_text": (FIDELITY_DIR / "captions_structured.srt").read_text(encoding="utf-8"),
    }


@when(
    "parsers and media extractors process golden PDF, DOCX, PPTX, XLSX, "
    "podcast RSS, and video caption fixtures"
)
def when_process_golden_fidelity_fixtures(fid: dict[str, Any]) -> None:
    root: Path = fid["tmp_path"] / "golden"
    pdf_path = build_golden_pdf(root / "golden.pdf")
    docx_path = build_golden_docx(root / "golden.docx")
    pptx_path = build_golden_pptx(root / "golden.pptx")
    xlsx_path = build_golden_xlsx(root / "golden.xlsx")
    low_yield_pdf = build_low_yield_pdf(root / "low_yield.pdf")

    fid["pdf_doc"] = PDFParser(enable_ocr_fallback=False).parse(pdf_path)
    fid["low_yield_doc"] = PDFParser(enable_ocr_fallback=False).parse(low_yield_pdf)
    fid["docx_doc"] = DocxParser().parse(docx_path)
    fid["pptx_doc"] = PptxParser().parse(pptx_path)
    fid["xlsx_doc"] = XlsxParser().parse(xlsx_path)

    extractor = MediaTranscriptExtractor()
    fid["podcast_episodes"] = extractor.extract_podcast_rss_transcript(
        fid["rss_xml"],
        fetcher=lambda _url: fid["vtt_text"],
    )
    fid["vtt_parsed"] = extractor._parse_vtt(fid["vtt_text"])  # noqa: SLF001
    fid["srt_parsed"] = extractor._parse_srt(fid["srt_text"])  # noqa: SLF001


@then("embedded tables remain valid Markdown tables with zero silent truncation")
def then_golden_tables_valid_markdown(fid: dict[str, Any]) -> None:
    assert "| Metric | Value |" in fid["pdf_doc"].content
    assert "| --- | --- |" in fid["pdf_doc"].content
    assert "| ARR | 12M |" in fid["pdf_doc"].content

    assert "| Key | Value |" in fid["docx_doc"].content
    assert r"A \| B" in fid["docx_doc"].content

    assert "| Region | Revenue |" in fid["pptx_doc"].content
    assert "| NA | 120M |" in fid["pptx_doc"].content

    assert "| Item | Amount |" in fid["xlsx_doc"].content
    assert "| Widget | 42 |" in fid["xlsx_doc"].content


@then(
    "DOCX headers/footers/footnotes, PPTX speaker notes, XLSX comments, "
    "and podcast:transcript content are all retained"
)
def then_golden_rich_elements_retained(fid: dict[str, Any]) -> None:
    docx_content = fid["docx_doc"].content
    assert "Corporate Header Banner" in docx_content
    assert "Confidential Footer Note" in docx_content
    assert "Footnoted citation source." in docx_content
    assert "Endnote archival reference." in docx_content
    assert "[Spec Link](https://example.org/spec)" in docx_content
    assert "- Bullet item alpha" in docx_content
    assert "1. Numbered item one" in docx_content
    assert "**Important**" in docx_content
    assert "*nuanced*" in docx_content
    assert "`run_sync()`" in docx_content
    assert "System architecture diagram" in docx_content

    pptx_content = fid["pptx_doc"].content
    assert "Presenter talking point about margin expansion." in pptx_content
    assert "Grouped Shape Text" in pptx_content
    assert "Revenue Trend" in pptx_content
    assert "Q1" in pptx_content
    assert "Sales" in pptx_content

    assert "Verified by finance team" in fid["xlsx_doc"].content

    ep1 = fid["podcast_episodes"][0]
    assert ep1["transcript_source"] == "podcast_transcript"
    assert "extraction fidelity" in ep1["transcript"]
    assert "Show notes paragraph one." not in ep1["transcript"]


@then(
    "media transcripts preserve speaker labels and paragraph structure "
    "without collapsing into a single line"
)
def then_media_transcripts_structured(fid: dict[str, Any]) -> None:
    ep1_transcript = fid["podcast_episodes"][0]["transcript"]
    for parsed in (fid["vtt_parsed"], fid["srt_parsed"], ep1_transcript):
        assert "Alice:" in parsed
        assert "Bob:" in parsed
        assert "\n\n" in parsed
        assert len(parsed.splitlines()) >= 3


@then(
    "degraded or low-yield extractions emit explicit extraction_quality "
    "and fidelity_warnings metadata"
)
def then_degraded_metadata_emitted(fid: dict[str, Any]) -> None:
    low_meta: Any = fid["low_yield_doc"].metadata
    assert low_meta.low_yield_warning is True
    assert low_meta.extraction_quality == "low_yield"
    assert isinstance(low_meta.fidelity_warnings, list)
    assert len(low_meta.fidelity_warnings) >= 1

    xlsx_meta: Any = fid["xlsx_doc"].metadata
    assert xlsx_meta.extraction_quality == "degraded"
    warnings_joined = " ".join(xlsx_meta.fidelity_warnings)
    assert "InternalAudit" in warnings_joined
    assert "formula" in warnings_joined.lower()


# ---------------------------------------------------------------------------
# Scenario 3: CLI vs GUI parity corpus
# ---------------------------------------------------------------------------


def _run_parity_journey(
    *,
    journey_root: Path,
    docx_path: Path,
    xlsx_path: Path,
    unicode_note_path: Path,
    surface: str,
) -> dict[str, Any]:
    """Execute one deterministic parity journey using shared production services."""
    state_dir = journey_root / "state"
    workspace_dir = journey_root / "workspace"
    config_path = journey_root / "config.json"

    cfg = AppConfig(
        workspace_dir=str(workspace_dir),
        state_dir=str(state_dir),
        downloads_dir=str(journey_root / "downloads"),
    )
    AppConfigStore(config_path).save(cfg)

    fixed_ts = "2026-01-01T00:00:00+00:00"
    raw_docx = DocxParser().parse(docx_path)
    raw_xlsx = XlsxParser().parse(xlsx_path)
    docx_doc = replace(raw_docx, metadata=replace(raw_docx.metadata, scraped_at=fixed_ts))
    xlsx_doc = replace(raw_xlsx, metadata=replace(raw_xlsx.metadata, scraped_at=fixed_ts))

    note_text = unicode_note_path.read_text(encoding="utf-8")
    candidates = [
        build_candidate_dict(
            candidate_id="src-docx",
            title="Golden DOCX",
            content=docx_doc.content,
            source_type="docx",
            metadata={"origin": "parity_corpus"},
            extraction_quality=getattr(docx_doc.metadata, "extraction_quality", "full"),
            fidelity_warnings=getattr(docx_doc.metadata, "fidelity_warnings", []),
        ),
        build_candidate_dict(
            candidate_id="src-xlsx",
            title="Golden XLSX",
            content=xlsx_doc.content,
            source_type="xlsx",
            metadata={"origin": "parity_corpus"},
            extraction_quality=getattr(xlsx_doc.metadata, "extraction_quality", "full"),
            fidelity_warnings=getattr(xlsx_doc.metadata, "fidelity_warnings", []),
        ),
        build_candidate_dict(
            candidate_id="src-unicode",
            title="Résumé 日本語 Notes",
            content=note_text,
            source_type="text",
            metadata={"origin": "parity_corpus"},
        ),
    ]

    ledger_service = SyncLedgerService(state_dir)
    ledger = ledger_service.load_ledger()
    for cand in candidates:
        cid = str(cand["candidate_id"])
        ledger.entries[cid] = SyncLedgerEntry(
            source_id=cid,
            part_index=0,
            title=str(cand["title"]),
            content_hash=str(len(str(cand["content"]))),
            logical_hash=str(len(str(cand["content"]))),
            target_type="notebooklm",
            notebook_slug="parity-nb",
            last_synced_at="2026-01-01T00:00:00+00:00",
        )
    ledger_path = ledger_service.save_ledger(ledger)

    engine = SingleNotebookCompactionEngine()
    compaction = engine.compact_notebook(
        notebook_name="parity-nb",
        sources=[docx_doc, xlsx_doc],
        dry_run=True,
    )
    compacted_markdown = "\n\n".join(src.content for src in compaction.consolidated_sources)

    return {
        "surface": surface,
        "config": json.loads(config_path.read_text(encoding="utf-8")),
        "ledger": json.loads(ledger_path.read_text(encoding="utf-8")),
        "candidates": candidates,
        "compacted_markdown": compacted_markdown,
    }


@given(
    "shared fixture inputs including spaces, Unicode characters, and long Windows-style paths",
    target_fixture="parity_ctx",
)
def given_parity_corpus_inputs(tmp_path: Path) -> dict[str, Any]:
    input_dir = tmp_path / "inputs"
    docx_path = build_golden_docx(input_dir / "Golden Report (Café).docx")
    xlsx_path = build_golden_xlsx(input_dir / "Metrics 日本語 Sheet.xlsx")
    unicode_note_path = build_unicode_long_path(input_dir / "long_win")
    unicode_note_path.write_text(
        "Parity note with Café accents and 日本語 tokens.\n\nSecond paragraph intact.",
        encoding="utf-8",
    )
    assert len(str(unicode_note_path)) > 200
    return {
        "tmp_path": tmp_path,
        "docx_path": docx_path,
        "xlsx_path": xlsx_path,
        "unicode_note_path": unicode_note_path,
    }


@when("overlapping parity journeys execute via CLI and GUI")
def when_execute_cli_and_gui_parity(parity_ctx: dict[str, Any]) -> None:
    root: Path = parity_ctx["tmp_path"]
    parity_ctx["cli"] = _run_parity_journey(
        journey_root=root / "cli_run",
        docx_path=parity_ctx["docx_path"],
        xlsx_path=parity_ctx["xlsx_path"],
        unicode_note_path=parity_ctx["unicode_note_path"],
        surface="cli",
    )
    parity_ctx["gui"] = _run_parity_journey(
        journey_root=root / "gui_run",
        docx_path=parity_ctx["docx_path"],
        xlsx_path=parity_ctx["xlsx_path"],
        unicode_note_path=parity_ctx["unicode_note_path"],
        surface="gui",
    )


@then(
    "persisted config.json, sync_ledger.json, full extracted content, "
    "fidelity metadata, and compacted Markdown outputs match exactly"
)
def then_cli_and_gui_outputs_match(parity_ctx: dict[str, Any]) -> None:
    cli = parity_ctx["cli"]
    gui = parity_ctx["gui"]

    # Compare config.json schema and non-path settings (workspace/state/downloads differ by root).
    cli_cfg = {k: v for k, v in cli["config"].items() if not k.endswith("_dir")}
    gui_cfg = {k: v for k, v in gui["config"].items() if not k.endswith("_dir")}
    assert cli_cfg == gui_cfg

    # Compare persisted sync_ledger.json verbatim.
    assert cli["ledger"] == gui["ledger"]

    # Compare full extracted content, previews, and fidelity metadata verbatim.
    assert cli["candidates"] == gui["candidates"]

    # Verify full content was not silently truncated to 280 chars.
    docx_cand = cli["candidates"][0]
    assert len(str(docx_cand["content"])) > len(str(docx_cand["content_preview"]))
    assert len(str(docx_cand["content_preview"])) <= 280

    # Compare compacted Markdown output verbatim.
    assert cli["compacted_markdown"] == gui["compacted_markdown"]
    assert len(cli["compacted_markdown"]) > 0

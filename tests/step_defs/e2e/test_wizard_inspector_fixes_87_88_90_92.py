"""BDD tests for AddSyncWizard and BundleInspector fixes (#87, #88, #90, #92)."""
# ruff: noqa: SLF001, E501, PERF401, FBT003

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import flet as ft
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.models import ContentHash, ContextMetadata, SourceDocument
from notebookbridge.gui.components.bundle_inspector import BundleInspector
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.theme import get_semantic_palette
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView
from notebookbridge.services.notebook_compaction import (
    CompactionDiffSummary,
    LosslessVerificationReport,
)
from notebookbridge.services.source_library import SourceLibraryEntry

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/e2e/wizard_inspector_fixes_87_88_90_92.feature"


def _make_wizard(tmp_path: Path) -> AddSyncWizardView:
    state = GuiWorkspaceState(
        state_dir=str(tmp_path / "state"),
        active_notebook="TestNotebook",
    )
    config_store = AppConfigStore(config_path=tmp_path / "state" / "config.json")
    cfg = config_store.load()
    cfg.workspace_dir = str(tmp_path / "workspace")
    config_store.save(cfg)
    coordinator = PipelineCoordinator()
    coordinator.workspace_state = state
    app = SimpleNamespace(
        _page=None,
        page=None,
        workspace_state=state,
        state=state,
        coordinator=coordinator,
        config_store=config_store,
        source_library_service=None,
        _target_gateway=None,
        form_factor="DESKTOP",
        palette=None,
    )
    return AddSyncWizardView(app)


def _walk_controls(root: Any) -> list[Any]:
    out: list[Any] = []
    if root is None:
        return out
    out.append(root)
    content = getattr(root, "content", None)
    if content is not None and not isinstance(content, str | bytes):
        out.extend(_walk_controls(content))
    for attr in ("controls", "actions"):
        children = getattr(root, attr, None)
        if isinstance(children, list | tuple):
            for child in children:
                out.extend(_walk_controls(child))
    return out


def _collect_texts(root: Any) -> list[str]:
    texts: list[str] = []
    for ctrl in _walk_controls(root):
        if (isinstance(ctrl, ft.Text) and ctrl.value) or (
            isinstance(ctrl, ft.Markdown) and ctrl.value
        ):
            texts.append(str(ctrl.value))
    return texts


@scenario(
    FEATURE_FILE,
    "Source Preview collapses per-page scanned-PDF warnings into one range summary (#88)",
)
def test_source_preview_collapses_scanned_warnings() -> None:
    """Issue #88: Collapse per-page scanned warnings and keep checkbox outside warning box."""


@scenario(
    FEATURE_FILE,
    "Source Preview auto-defaults scanned PDFs to raw PDF passthrough for NotebookLM (#88)",
)
def test_source_preview_auto_defaults_raw_pdf_for_notebooklm() -> None:
    """Issue #88: Auto-default scanned/low-yield PDFs to raw passthrough for NotebookLM."""


@scenario(
    FEATURE_FILE,
    "Compacted Bundle Inspector shows real basenames, original path metadata, and stripped body (#90)",
)
def test_bundle_inspector_real_filenames_and_stripped_body() -> None:
    """Issue #90: Real basenames, full original path metadata, stripped framing, compact text."""


@scenario(
    FEATURE_FILE,
    "Source Library entry conversion strips framing metadata and preserves original path (#90)",
)
def test_entry_to_bundle_summary_strips_framing() -> None:
    """Issue #90: Sibling _entry_to_bundle_summary strips framing and keeps original path."""


@scenario(
    FEATURE_FILE,
    "Slow folder loading shows determinate progress, filename, elapsed seconds, and resets cleanly (#92)",
)
def test_slow_folder_loading_progress_and_reset() -> None:
    """Issue #92: Determinate progress, filename, elapsed seconds, scanned hint, and clean reset."""


@scenario(
    FEATURE_FILE,
    "Verification & Bundle Metrics displays original filenames and visual metric rows (#87)",
)
def test_verification_metrics_original_filenames_and_rows() -> None:
    """Issue #87: Replace synthetic source_id lines with original filenames and metric rows."""


# --- #88 ---


@given(
    "a scanned PDF candidate with per-page OCR warnings for pages 1 through 4 and page 7",
    target_fixture="ctx",
)
def given_scanned_pdf_warnings(tmp_path: Path) -> dict[str, Any]:
    wizard = _make_wizard(tmp_path)
    pdf_path = tmp_path / "scanned_report.pdf"
    cand: dict[str, Any] = {
        "id": "pdf_1",
        "title": "scanned_report.pdf",
        "file_type": "pdf",
        "path_or_url": str(pdf_path),
        "content": "Minimal scanned text.",
        "low_yield_pdf": True,
        "page_count": 7,
        "fidelity_warnings": [
            f"Page {p} appears to be scanned and OCR isn't installed -- you can still sync it as a raw PDF."
            for p in (1, 2, 3, 4, 7)
        ],
        "selected": True,
    }
    return {"wizard": wizard, "cand": cand}


@when("the user opens Source Preview for the scanned PDF")
def when_open_preview_scanned(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    ctx["dialog"] = wizard.open_source_preview_dialog(ctx["cand"])


@then("the warning banner shows a single collapsed page range summary")
def then_single_collapsed_warning(ctx: dict[str, Any]) -> None:
    dlg: ft.AlertDialog = ctx["dialog"]
    texts = _collect_texts(dlg)
    warning_texts = [t for t in texts if "appear" in t.lower() and "scanned" in t.lower()]
    assert len(warning_texts) == 1, f"Expected 1 collapsed warning, got {warning_texts!r}"
    assert "1-4" in warning_texts[0]
    assert "7" in warning_texts[0]


@then(
    'the "Upload original PDF directly" checkbox sits outside the warning banner '
    "in a consistent container"
)
def then_checkbox_outside_warning_box(ctx: dict[str, Any]) -> None:
    dlg: ft.AlertDialog = ctx["dialog"]
    palette = ctx["wizard"]._palette()
    warning_boxes = [
        c
        for c in _walk_controls(dlg)
        if isinstance(c, ft.Container) and getattr(c, "bgcolor", None) == palette.warning_bg
    ]
    assert warning_boxes
    for box in warning_boxes:
        assert not any(isinstance(c, ft.Checkbox) for c in _walk_controls(box))
    assert any(
        isinstance(c, ft.Checkbox) and c.label == "Upload original PDF directly"
        for c in _walk_controls(dlg)
    )


@given(
    "Google NotebookLM is selected as a destination and a low-yield PDF candidate has no user override",
    target_fixture="ctx",
)
def given_notebooklm_low_yield_pdf(tmp_path: Path) -> dict[str, Any]:
    wizard = _make_wizard(tmp_path)
    wizard.dest_notebooklm = True
    cand: dict[str, Any] = {
        "id": "pdf_low",
        "title": "scan.pdf",
        "file_type": "pdf",
        "path_or_url": str(tmp_path / "scan.pdf"),
        "content": "tiny",
        "low_yield_pdf": True,
        "selected": True,
    }
    return {"wizard": wizard, "cand": cand}


@when("the user opens Source Preview for the low-yield PDF")
def when_open_preview_low_yield(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    ctx["dialog"] = wizard.open_source_preview_dialog(ctx["cand"])


@then("raw_pdf_passthrough defaults to true for that candidate")
def then_raw_pdf_defaults_true(ctx: dict[str, Any]) -> None:
    assert ctx["cand"].get("raw_pdf_passthrough") is True
    chk = ctx["wizard"]._preview_raw_pdf_checkbox
    assert chk is not None
    assert chk.value is True


@then("toggling the checkbox off records the user opt-out and stays false")
def then_toggle_off_stays_false(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    cand = ctx["cand"]
    wizard._on_toggle_raw_pdf_passthrough(cand, SimpleNamespace(value=False))
    assert cand.get("raw_pdf_passthrough") is False
    wizard.open_source_preview_dialog(cand)
    assert cand.get("raw_pdf_passthrough") is False


# --- #90 ---


@given(
    "two staged markdown and PDF sources compacted into a single bundle with nb-source framing",
    target_fixture="ctx",
)
def given_two_sources_compacted(tmp_path: Path) -> dict[str, Any]:
    wizard = _make_wizard(tmp_path)
    md_path = tmp_path / "notes" / "alpha_notes.md"
    pdf_path = tmp_path / "pdfs" / "beta_report.pdf"
    md_path.parent.mkdir(parents=True, exist_ok=True)
    pdf_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text("# Alpha\n\nAlpha body paragraph.", encoding="utf-8")
    pdf_path.write_bytes(b"%PDF-1.4\n%fake\n")

    doc1 = SourceDocument(
        id="file_alpha123",
        title="alpha_notes.md",
        url=str(md_path),
        content="---\ntitle: Alpha Notes\n---\n\nAlpha body paragraph.",
        content_hash=ContentHash.from_payload("alpha"),
        metadata=ContextMetadata(source_url=str(md_path), content_type="markdown"),
    )
    doc2 = SourceDocument(
        id="file_beta456",
        title="beta_report.pdf",
        url=str(pdf_path),
        content="Beta extracted PDF text content.",
        content_hash=ContentHash.from_payload("beta"),
        metadata=ContextMetadata(
            source_url=str(pdf_path),
            content_type="pdf",
        ),
    )
    wizard.state.extracted_documents = [doc1, doc2]
    wizard.state.discovered_candidates = [
        {
            "id": "file_alpha123",
            "title": "alpha_notes.md",
            "file_type": "md",
            "path_or_url": str(md_path),
            "content": doc1.content,
            "selected": True,
        },
        {
            "id": "file_beta456",
            "title": "beta_report.pdf",
            "file_type": "pdf",
            "path_or_url": str(pdf_path),
            "content": doc2.content,
            "page_count": 5,
            "transcription_tier": "pypdf",
            "selected": True,
        },
    ]
    wizard.build_and_verify_bundles()
    return {"wizard": wizard, "md_path": md_path, "pdf_path": pdf_path}


@when("the wizard builds BundleSummary items for the compacted bundle inspector")
def when_build_bundle_summaries(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    summaries = wizard._build_bundle_summaries_from_compacted()
    inspector = BundleInspector(summaries, palette=get_semantic_palette(False))
    ctx["summaries"] = summaries
    ctx["inspector"] = inspector


@then("FILES IN lists each original source basename individually")
def then_files_in_lists_basenames(ctx: dict[str, Any]) -> None:
    summaries = ctx["summaries"]
    assert len(summaries) == 1
    filenames = [f.filename for f in summaries[0].files]
    assert filenames == ["alpha_notes.md", "beta_report.pdf"]


@then("Details displays the fully qualified original path and real file metadata")
def then_details_shows_real_metadata(ctx: dict[str, Any]) -> None:
    inspector: BundleInspector = ctx["inspector"]
    inspector.select_file("file_beta456")
    inspector.set_tab("details")
    texts = "\n".join(_collect_texts(inspector._detail_column))
    assert str(ctx["pdf_path"]) in texts
    assert "pdf" in texts.lower()
    assert "5" in texts


@then("File Content strips nb-source framing metadata and renders compact readable body text")
def then_content_strips_framing_and_compact(ctx: dict[str, Any]) -> None:
    inspector: BundleInspector = ctx["inspector"]
    inspector.select_file("file_alpha123")
    inspector.set_tab("content")
    texts = "\n".join(_collect_texts(inspector._detail_column))
    assert "nb-source:" not in texts
    assert "title: Alpha Notes" not in texts
    assert "Alpha body paragraph." in texts
    md_controls = [
        c for c in _walk_controls(inspector._detail_column) if isinstance(c, ft.Markdown)
    ]
    assert md_controls
    sheet = md_controls[0].md_style_sheet
    assert sheet is not None
    assert sheet.p_text_style is not None
    assert sheet.p_text_style.size in (12, 13)


@given(
    "a SourceLibraryEntry whose file contains YAML frontmatter and nb-source framing",
    target_fixture="ctx",
)
def given_source_library_entry(tmp_path: Path) -> dict[str, Any]:
    lib_file = tmp_path / "stored_entry.md"
    lib_file.write_text(
        '---\ntitle: Stored Doc\n---\n<!-- nb-source:start id="s1" part="1" total="1" sha256="abc" -->\n'
        "Clean stored body text.\n"
        '<!-- nb-source:end id="s1" part="1" -->\n',
        encoding="utf-8",
    )
    entry = SourceLibraryEntry(
        source_id="src_synth_999",
        title="Stored Doc",
        path=lib_file,
        content_hash="abc123",
        logical_hash="abc123",
        original_timestamp="2026-12-01T10:00:00Z",
        processed_timestamp="2026-12-02T10:00:00Z",
        original_source_location=str(tmp_path / "originals" / "real_report.pdf"),
        original_content_type="markdown",
        author="",
        tags=(),
        linked_notebooks=(),
        word_count=4,
        file_sha256="deadbeef",
    )
    return {"entry": entry}


@when("_entry_to_bundle_summary converts the entry for BundleInspector")
def when_convert_entry(ctx: dict[str, Any]) -> None:
    ctx["summary"] = AddSyncWizardView._entry_to_bundle_summary(ctx["entry"])


@then("the summary file entry preserves original_source_location and strips framing metadata")
def then_entry_preserves_path_and_strips(ctx: dict[str, Any]) -> None:
    summary = ctx["summary"]
    file_entry = summary.files[0]
    assert file_entry.filename == "real_report.pdf"
    assert file_entry.source_path == ctx["entry"].original_source_location
    assert "nb-source:" not in file_entry.markdown_content
    assert "title: Stored Doc" not in file_entry.markdown_content
    assert "Clean stored body text." in file_entry.markdown_content


# --- #92 ---


@given(
    "a folder scan with multiple files including a scanned PDF",
    target_fixture="ctx",
)
def given_folder_scan_files(tmp_path: Path) -> dict[str, Any]:
    wizard = _make_wizard(tmp_path)
    f1 = tmp_path / "report.pdf"
    f2 = tmp_path / "notes.md"
    f1.write_text("tiny", encoding="utf-8")
    f2.write_text("Some markdown notes.", encoding="utf-8")
    return {"wizard": wizard, "paths": [f1, f2]}


@when("the user starts loading the selected items")
def when_start_loading_items(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    msg = wizard._format_scan_progress_message(
        file_index=1,
        total_files=2,
        filename="report.pdf",
        page_index=3,
        total_pages=12,
        elapsed_seconds=14.2,
        scanned_hint=True,
    )
    wizard._update_file_scan_progress(
        fraction=0.5,
        message=msg,
    )
    ctx["active_value"] = wizard._file_scan_progress_bar.value
    ctx["active_msg"] = wizard._file_scan_status.value


@then(
    "the progress bar is determinate and status includes file index, filename, elapsed seconds, and scanned hint"
)
def then_progress_bar_determinate_and_rich(ctx: dict[str, Any]) -> None:
    assert ctx["active_value"] == 0.5
    msg = ctx["active_msg"]
    assert "1/2" in msg
    assert "report.pdf" in msg
    assert "3/12" in msg
    assert "14s" in msg
    assert "upload original pdf directly" in msg.lower()


@then("on completion, error, or cancel the progress bar resets to 0.0 and timer text is cleared")
def then_progress_resets_cleanly(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    wizard._reset_file_scan_progress(status_text="Scan complete.")
    assert wizard._file_scan_progress_bar.value == 0.0
    assert wizard._file_scan_progress_bar.visible is False
    assert "elapsed" not in (wizard._file_scan_status.value or "").lower()
    wizard._on_cancel_file_scan()
    assert wizard._file_scan_progress_bar.value == 0.0
    assert wizard._file_scan_progress_bar.visible is False
    assert "elapsed" not in (wizard._file_scan_status.value or "").lower()


# --- #87 ---


@given(
    "two staged sources with known original paths and compaction diff summaries",
    target_fixture="ctx",
)
def given_diffs_for_metrics(tmp_path: Path) -> dict[str, Any]:
    wizard = _make_wizard(tmp_path)
    p1 = tmp_path / "architecture_overview.md"
    p2 = tmp_path / "quarterly_report.pdf"
    wizard.state.discovered_candidates = [
        {
            "id": "file_1111aaaa",
            "title": "architecture_overview.md",
            "path_or_url": str(p1),
            "content": "arch content",
            "selected": True,
        },
        {
            "id": "file_2222bbbb",
            "title": "quarterly_report.pdf",
            "path_or_url": str(p2),
            "content": "report content",
            "selected": True,
        },
    ]
    diffs = [
        CompactionDiffSummary(
            source_id="file_1111aaaa",
            original_word_count=200,
            transformed_word_count=150,
            removed_boilerplate_lines=5,
            removed_duplicate_paragraphs=2,
        ),
        CompactionDiffSummary(
            source_id="file_2222bbbb",
            original_word_count=100,
            transformed_word_count=90,
            removed_boilerplate_lines=1,
            removed_duplicate_paragraphs=0,
        ),
    ]
    report = LosslessVerificationReport(
        passed=True,
        input_count=2,
        uncompacted_count=2,
        diff_summaries=diffs,
    )
    return {"wizard": wizard, "diffs": diffs, "report": report}


@when("Step 2 renders Verification & Bundle Metrics")
def when_render_step2_metrics(ctx: dict[str, Any]) -> None:
    wizard: AddSyncWizardView = ctx["wizard"]
    wizard._render_step2_verification_details(ctx["report"], [], ctx["diffs"])
    ctx["texts"] = "\n".join(_collect_texts(wizard._diff_details_column))


@then("each row shows the original filename instead of the raw synthetic source_id")
def then_metrics_show_original_filenames(ctx: dict[str, Any]) -> None:
    texts = ctx["texts"]
    assert "architecture_overview.md" in texts
    assert "quarterly_report.pdf" in texts
    assert "file_1111aaaa" not in texts
    assert "file_2222bbbb" not in texts


@then(
    "each row shows original vs compacted word counts, reduction percentage, boilerplate removed, and dupes removed"
)
def then_metrics_show_compact_stats(ctx: dict[str, Any]) -> None:
    texts = ctx["texts"]
    assert "200" in texts
    assert "150" in texts
    assert "25%" in texts
    assert "100" in texts
    assert "90" in texts
    assert "10%" in texts
    assert "5" in texts
    assert "2" in texts

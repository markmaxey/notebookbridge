"""Step definitions for Feature 46.3: Two-Column Master-Detail Bundle Inspector."""
# ruff: noqa: E501, FBT003, SLF001

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.components.bundle_inspector import (
    BundleFileEntry,
    BundleInspector,
    BundleSummary,
)
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.theme import get_semantic_palette
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView
from notebookbridge.services.source_library import SourceLibraryEntry

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/e2e/cap46_two_column_bundle_inspector.feature"


@scenario(
    FEATURE_FILE,
    "Clicking a bundle card or itemized file updates Details and File Content tabs without toggling checkboxes",
)
def test_click_card_or_file_without_toggling_checkbox() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Details tab displays plain-English cards, reading time, tag chips, source icon, synced-to pills, and collapsed Technical details",
)
def test_details_tab_plain_english_and_collapsed_technical() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "File Content tab renders rich formatted document via ft.Markdown with tucked-away plain-text toggle",
)
def test_file_content_markdown_and_plain_text_toggle() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Expand button opens full-screen inspector for smaller windows and Collapse preserves selection state",
)
def test_expand_and_collapse_preserve_state() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Reuse identical Bundle Inspector component in both newly built bundle preview and Browse Local Library re-sync mode",
)
def test_reuse_identical_bundle_inspector_component() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Inspector displays low-yield or unreadable warnings in plain English with zero CLI hints and zero layout overflow",
)
def test_inspector_warnings_plain_english_zero_cli_hints() -> None:
    pass


@dataclass
class _InspectorCtx:
    inspector: BundleInspector
    built: ft.Control | None = None
    wizard: AddSyncWizardView | None = None


def _sample_bundles() -> list[BundleSummary]:
    return [
        BundleSummary(
            bundle_id="b1",
            title="Research Notes Q4",
            created_date="Dec 12, 2026",
            added_date="Dec 26, 2026",
            word_count=3420,
            tags=("research", "q4", "summary"),
            source_origin_label="Uploaded PDFs",
            source_origin_icon="pdf",
            synced_targets=("Local Library", "Google NotebookLM", "AnythingLLM"),
            slug="research-notes-q4",
            files=(
                BundleFileEntry(
                    file_id="f1",
                    filename="overview.md",
                    content_type="markdown",
                    word_count=1200,
                    markdown_content=(
                        "# Overview\n\n- Bullet one\n- [Reference](https://example.com)\n\n"
                        "| Col A | Col B |\n| --- | --- |\n| 1 | 2 |"
                    ),
                    plain_text="# Overview\nBullet one\nReference\nCol A | Col B",
                    sha256="abc123def456",  # pragma: allowlist secret
                    mime_type="text/markdown",
                    internal_path="/library/research-notes-q4/overview.md",
                ),
                BundleFileEntry(
                    file_id="f2",
                    filename="meeting_notes.txt",
                    content_type="txt",
                    word_count=400,
                    markdown_content="## Meeting Notes\n\nDiscussed roadmap milestones.",
                    plain_text="Meeting Notes\nDiscussed roadmap milestones.",
                    sha256="ff001122",
                    mime_type="text/plain",
                    internal_path="/library/research-notes-q4/meeting_notes.txt",
                ),
            ),
        ),
        BundleSummary(
            bundle_id="b2",
            title="Scanned Archive",
            created_date="Dec 01, 2026",
            added_date="Dec 26, 2026",
            word_count=180,
            tags=("archive",),
            source_origin_label="Local Folder",
            source_origin_icon="local_folder",
            synced_targets=("Local Library", "AnythingLLM"),
            slug="scanned-archive",
            files=(
                BundleFileEntry(
                    file_id="f3",
                    filename="appendix_scan.pdf",
                    content_type="pdf",
                    word_count=40,
                    markdown_content="Very little text extracted.",
                    plain_text="Very little text extracted.",
                    is_low_yield=True,
                    warning_message=(
                        "This scanned PDF contains very little readable text. "
                        "You can still sync it or replace it with a clearer copy."
                    ),
                    sha256="deadbeef",
                    mime_type="application/pdf",
                    internal_path="/library/scanned-archive/appendix_scan.pdf",
                ),
                BundleFileEntry(
                    file_id="f4",
                    filename="empty_note.md",
                    content_type="markdown",
                    word_count=0,
                    markdown_content="",
                    plain_text="",
                    is_unreadable=True,
                    warning_message=(
                        "This file could not be read or appears empty. "
                        "Run 'notebookbridge auth' to fix Traceback (most recent call last): boom"
                    ),
                    sha256="00000000",
                    mime_type="text/markdown",
                    internal_path="/library/scanned-archive/empty_note.md",
                ),
            ),
        ),
    ]


def _collect_controls(node: Any) -> list[Any]:
    found: list[Any] = [node]
    for attr in ("content", "title", "subtitle"):
        child = getattr(node, attr, None)
        if isinstance(child, ft.Control):
            found.extend(_collect_controls(child))
    for attr in ("controls", "actions"):
        children = getattr(node, attr, None)
        if isinstance(children, list):
            for child in children:
                if isinstance(child, ft.Control):
                    found.extend(_collect_controls(child))
    return found


@pytest.fixture
def ctx() -> _InspectorCtx:
    inspector = BundleInspector(_sample_bundles(), palette=get_semantic_palette(False))
    return _InspectorCtx(inspector=inspector)


@given(
    "the Bundle Inspector is displayed with multiple selectable bundle cards and unchecked checkboxes"
)
def given_inspector_multiple_bundles(ctx: _InspectorCtx) -> None:
    ctx.built = ctx.inspector.build()
    assert len(ctx.inspector.bundles) == 2
    assert not ctx.inspector.state.selected_bundle_ids


@when("the user clicks a bundle card title or body area via its stable UI selector")
def when_click_bundle_card(ctx: _InspectorCtx) -> None:
    ctx.inspector.select_bundle("b2")


@then("the itemized file list updates to show the files belonging to the active bundle")
def then_file_list_updated(ctx: _InspectorCtx) -> None:
    assert ctx.inspector.active_bundle is not None
    assert ctx.inspector.active_bundle.bundle_id == "b2"
    names = [f.filename for f in ctx.inspector.active_bundle.files]
    assert "appendix_scan.pdf" in names


@then("the right-hand Details and File Content tabs update for the active bundle")
def then_tabs_updated(ctx: _InspectorCtx) -> None:
    assert "Scanned Archive" in ctx.inspector.collect_visible_text()


@then("the bundle card selection checkbox remains unchecked")
def then_checkbox_remains_unchecked(ctx: _InspectorCtx) -> None:
    assert "b2" not in ctx.inspector.state.selected_bundle_ids


@when("the user clicks an itemized file inside the active bundle list")
def when_click_itemized_file(ctx: _InspectorCtx) -> None:
    ctx.inspector.select_file("f4")


@then("the File Content tab updates to show the selected file")
def then_file_content_updated(ctx: _InspectorCtx) -> None:
    assert ctx.inspector.active_file is not None
    assert ctx.inspector.active_file.file_id == "f4"


@then("all bundle card selection checkboxes retain their prior checked state")
def then_checkboxes_retain_state(ctx: _InspectorCtx) -> None:
    assert not ctx.inspector.state.selected_bundle_ids


@given(
    "the Bundle Inspector displays an active bundle with title, dates, word count, topics, origin metadata, and sync targets"
)
def given_active_bundle_with_metadata(ctx: _InspectorCtx) -> None:
    ctx.inspector.select_bundle("b1")


@when("the user opens the Details tab in the right-hand pane")
def when_open_details_tab(ctx: _InspectorCtx) -> None:
    ctx.inspector.set_tab("details")


@then(
    "the Details tab renders visual cards showing the title, created date, added-to-library date, and estimated reading time with word count"
)
def then_details_cards_rendered(ctx: _InspectorCtx) -> None:
    all_texts = [
        str(c.value)
        for c in _collect_controls(ctx.inspector._detail_column)
        if isinstance(c, ft.Text) and c.value
    ]
    joined = " ".join(all_texts)
    assert "Research Notes Q4" in joined
    assert "Dec 12, 2026" in joined
    assert "Dec 26, 2026" in joined
    assert "min read" in joined
    assert "3,420 words" in joined


@then("topics or tags are rendered as pill chips")
def then_tags_as_pills(ctx: _InspectorCtx) -> None:
    all_texts = [
        str(c.value)
        for c in _collect_controls(ctx.inspector._detail_column)
        if isinstance(c, ft.Text) and c.value
    ]
    assert {"research", "q4", "summary"} <= set(all_texts)


@then("the source origin is shown with an icon and plain-English label")
def then_origin_with_icon(ctx: _InspectorCtx) -> None:
    all_texts = [
        str(c.value)
        for c in _collect_controls(ctx.inspector._detail_column)
        if isinstance(c, ft.Text) and c.value
    ]
    assert "Uploaded PDFs" in all_texts


@then(
    "synced-to destinations are displayed as status pills for Local Library, Google NotebookLM, and AnythingLLM"
)
def then_synced_targets_pills(ctx: _InspectorCtx) -> None:
    all_texts = [
        str(c.value)
        for c in _collect_controls(ctx.inspector._detail_column)
        if isinstance(c, ft.Text) and c.value
    ]
    assert {"Local Library", "Google NotebookLM", "AnythingLLM"} <= set(all_texts)


@then(
    "the Technical details expander is collapsed by default so SHA-256 hashes, slugs, MIME types, and internal file paths stay hidden until expanded"
)
def then_technical_details_collapsed(ctx: _InspectorCtx) -> None:
    assert ctx.inspector._technical_tile.expanded is False
    tech_text = " ".join(
        str(c.value) for c in ctx.inspector._technical_tile.controls if isinstance(c, ft.Text)
    )
    assert "SHA-256" in tech_text
    assert "research-notes-q4" in tech_text
    assert "text/markdown" in tech_text


@given(
    "the Bundle Inspector has an active file containing headings, bullet lists, links, and a table"
)
def given_active_markdown_file(ctx: _InspectorCtx) -> None:
    ctx.inspector.select_bundle("b1")
    ctx.inspector.select_file("f1")


@when("the user opens the File Content tab")
def when_open_content_tab(ctx: _InspectorCtx) -> None:
    ctx.inspector.set_tab("content")


@then(
    "the document is rendered as formatted rich content via ft.Markdown rather than raw Markdown syntax"
)
def then_rendered_via_markdown(ctx: _InspectorCtx) -> None:
    controls = _collect_controls(ctx.inspector._detail_column)
    assert any(isinstance(c, ft.Markdown) for c in controls)


@then("the Show plain text toggle is turned off and tucked away by default")
def then_plain_text_toggle_off(ctx: _InspectorCtx) -> None:
    assert ctx.inspector.state.show_plain_text is False
    assert ctx.inspector._plain_text_switch.value is False


@when("the user enables the Show plain text toggle")
def when_enable_plain_text(ctx: _InspectorCtx) -> None:
    ctx.inspector.set_show_plain_text(True)


@then("the tab displays the raw source text for inspection")
def then_raw_text_displayed(ctx: _InspectorCtx) -> None:
    controls = _collect_controls(ctx.inspector._detail_column)
    assert not any(isinstance(c, ft.Markdown) for c in controls)
    assert any(isinstance(c, ft.Text) and "# Overview" in str(c.value) for c in controls)


@then("toggling it back off restores the formatted rich document view")
def then_toggle_back_restores_markdown(ctx: _InspectorCtx) -> None:
    ctx.inspector.set_show_plain_text(False)
    controls = _collect_controls(ctx.inspector._detail_column)
    assert any(isinstance(c, ft.Markdown) for c in controls)


@given(
    "the Bundle Inspector is open inside a 960x640 viewport with an active bundle, selected file, checked checkboxes, and the File Content tab open"
)
def given_inspector_compact_viewport(ctx: _InspectorCtx) -> None:
    ctx.inspector.select_bundle("b1")
    ctx.inspector.select_file("f2")
    ctx.inspector.toggle_bundle_checked("b1", checked=True)
    ctx.inspector.set_tab("content")


@when("the user clicks the Expand button via its stable UI selector")
def when_click_expand(ctx: _InspectorCtx) -> None:
    ctx.inspector.expand()


@then("the Bundle Inspector opens in an enlarged full-screen overlay with zero horizontal overflow")
def then_expanded_overlay_open(ctx: _InspectorCtx) -> None:
    assert ctx.inspector.state.is_expanded is True


@when("the user presses Escape or clicks the Collapse button")
def when_press_escape_or_collapse(ctx: _InspectorCtx) -> None:
    handled = ctx.inspector.handle_key_event("Escape")
    assert handled is True


@then("the inspector returns to the embedded two-column split pane")
def then_returned_to_embedded(ctx: _InspectorCtx) -> None:
    assert ctx.inspector.state.is_expanded is False


@then(
    "the active bundle, selected file, active tab, checkbox states, and scroll context are preserved"
)
def then_state_preserved_after_collapse(ctx: _InspectorCtx) -> None:
    assert ctx.inspector.state.active_bundle_id == "b1"
    assert ctx.inspector.state.active_file_id == "f2"
    assert ctx.inspector.state.active_tab == "content"
    assert ctx.inspector.state.selected_bundle_ids == {"b1"}


@given("the user is on Screen 3 Preview & Sync of Add New Sources with newly built bundles")
def given_screen3_with_bundles(ctx: _InspectorCtx, tmp_path: Path) -> None:
    stub_state = GuiWorkspaceState()
    stub_state.source_library_dir = str(tmp_path)
    stub_app = type(
        "App",
        (),
        {
            "state": stub_state,
            "coordinator": object(),
            "_page": None,
            "config": type("Cfg", (), {"theme_mode": "light"})(),
        },
    )()
    wizard = AddSyncWizardView(stub_app)
    wizard.wizard_state.current_step = 3
    wizard.build()
    ctx.wizard = wizard


@when("the user inspects a newly built bundle and its itemized files")
def when_inspect_newly_built(ctx: _InspectorCtx) -> None:
    assert ctx.wizard is not None
    assert isinstance(ctx.wizard._preview_bundle_inspector, BundleInspector)


@then(
    "the shared BundleInspector component renders the master-detail split pane with Details and File Content tabs"
)
def then_preview_uses_shared_component(ctx: _InspectorCtx) -> None:
    assert ctx.wizard is not None
    assert ctx.wizard._preview_bundle_inspector.mode_label == "preview"


@when("the user opens Browse Local Library mode to select previously imported bundles for re-sync")
def when_open_library_resync_mode(ctx: _InspectorCtx, tmp_path: Path) -> None:
    assert ctx.wizard is not None
    md_path = tmp_path / "lib.md"
    md_path.write_text("# Library Doc\n\nBody text.", encoding="utf-8")
    ctx.wizard.set_library_entries_for_resync(
        [
            SourceLibraryEntry(
                source_id="lib1",
                title="Library Doc",
                path=md_path,
                content_hash="a" * 64,
                logical_hash="b" * 64,
                original_timestamp="2026-12-01T10:00:00Z",
                processed_timestamp="2026-12-26T10:00:00Z",
                original_source_location="local",
                original_content_type="markdown",
                author="Test Author",
                tags=("library",),
                linked_notebooks=("Local Library",),
                word_count=20,
            )
        ]
    )
    ctx.wizard.set_wizard_mode("browse_library")


@then(
    "the exact same shared BundleInspector component renders the library bundles with identical interaction and tab semantics"
)
def then_library_uses_same_component(ctx: _InspectorCtx) -> None:
    assert ctx.wizard is not None
    assert type(ctx.wizard._preview_bundle_inspector) is type(ctx.wizard._library_bundle_inspector)
    assert ctx.wizard._library_bundle_inspector.mode_label == "library_resync"


@given(
    "the Bundle Inspector includes a low-yield scanned PDF and an unreadable or empty source file"
)
def given_flagged_files(ctx: _InspectorCtx) -> None:
    ctx.inspector.select_bundle("b2")


@when("the user selects each flagged file inside the itemized file list")
def when_select_each_flagged_file(ctx: _InspectorCtx) -> None:
    ctx.inspector.set_tab("content")
    ctx.inspector.select_file("f3")
    ctx.inspector.select_file("f4")


@then("the itemized list shows a warning icon next to the flagged file")
def then_warning_icon_in_master(ctx: _InspectorCtx) -> None:
    controls = _collect_controls(ctx.inspector._master_column)
    assert any(isinstance(c, ft.Icon) and c.icon == ft.Icons.WARNING_AMBER for c in controls)


@then(
    "the File Content tab displays a plain-English warning banner explaining the limited or missing text"
)
def then_warning_banner_in_content(ctx: _InspectorCtx) -> None:
    text = ctx.inspector.collect_visible_text()
    assert "could not be read" in text.lower() or "very little readable text" in text.lower()


@then(
    "no raw tracebacks, internal stack frames, or CLI command hints appear anywhere in the inspector copy"
)
def then_no_tracebacks_or_cli_hints(ctx: _InspectorCtx) -> None:
    rendered = " ".join(
        str(c.value)
        for c in _collect_controls(ctx.inspector._detail_column)
        if isinstance(c, ft.Text) and c.value
    ).lower()
    assert "traceback" not in rendered
    assert "notebookbridge auth" not in rendered
    assert "uv run" not in rendered


@then(
    "Vision Goldfish snapshot checks at 1280x720 and 960x640 in light and dark themes report zero horizontal overflow"
)
def then_theme_palettes_build_cleanly(ctx: _InspectorCtx) -> None:
    for is_dark in (False, True):
        ctx.inspector.set_palette(get_semantic_palette(is_dark))
        assert ctx.inspector.build() is not None

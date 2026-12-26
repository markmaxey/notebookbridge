"""Step definitions for Feature 46.2: Browse Local Library Re-Sync Mode & Filter Chips."""
# ruff: noqa: E501, FBT003, SLF001

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pathlib import Path

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.components.bundle_inspector import BundleInspector
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView
from notebookbridge.services.source_library import SourceLibraryEntry

FEATURE_FILE = "../../features/setup_presets/cap46_browse_local_library_resync.feature"


@scenario(
    FEATURE_FILE,
    "Switch between Add New Sources and Browse Local Library modes without losing staged import items",
)
def test_switch_modes_without_losing_staged_items() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Filter previously imported bundles by original date range and processed date range chips",
)
def test_filter_by_original_and_processed_date_ranges() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Filter previously imported bundles by source origin location and content type chips",
)
def test_filter_by_origin_location_and_content_type() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Clear active filter chips and handle empty library vs zero-match empty states",
)
def test_clear_filters_and_empty_states() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Select previously imported bundles and re-sync directly to a new destination without re-importing",
)
def test_resync_selected_bundles_without_reimporting() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Recover graphically when NotebookLM authentication expires during re-sync with zero CLI hints",
)
def test_recover_graphically_from_expired_nlm_auth() -> None:
    pass


class _StubCoordinator(PipelineCoordinator):
    def __init__(self) -> None:
        super().__init__()
        self.synced_calls: list[tuple[list[str], list[str], bool]] = []

    def sync_library_bundles(
        self,
        bundle_ids: list[str],
        *,
        targets: list[str],
        skip_import: bool = False,
    ) -> None:
        self.synced_calls.append((list(bundle_ids), list(targets), skip_import))


class _StubApp:
    def __init__(self, tmp_path: Path) -> None:
        self.workspace_state = GuiWorkspaceState()
        self.workspace_state.source_library_dir = str(tmp_path / "library")
        self.state = self.workspace_state
        self.coordinator = _StubCoordinator()
        self._page = None
        self.config = type("Cfg", (), {"theme_mode": "light"})()

    def update_page(self) -> None:
        return None


@dataclass
class _ResyncContext:
    tmp_path: Path
    app: _StubApp
    view: AddSyncWizardView
    entries: list[SourceLibraryEntry] = field(default_factory=list)
    built_control: ft.Control | None = None


def _make_entry(
    tmp_path: Path,
    source_id: str,
    title: str,
    *,
    original_ts: str = "2026-06-01T10:00:00Z",
    processed_ts: str = "2026-12-20T10:00:00Z",
    location: str = "research/notes.md",
    content_type: str = "markdown",
    linked: tuple[str, ...] = ("Local Library",),
) -> SourceLibraryEntry:
    md_path = tmp_path / f"{source_id}.md"
    md_path.write_text(f"# {title}\n\nSample body for {title}.", encoding="utf-8")
    return SourceLibraryEntry(
        source_id=source_id,
        title=title,
        path=md_path,
        content_hash="a" * 64,
        logical_hash="b" * 64,
        original_timestamp=original_ts,
        processed_timestamp=processed_ts,
        original_source_location=location,
        original_content_type=content_type,
        author="Test Author",
        tags=("sample",),
        linked_notebooks=linked,
        word_count=120,
    )


def _collect_texts(control: Any) -> list[str]:
    texts: list[str] = []
    if isinstance(control, ft.Text) and control.value:
        texts.append(str(control.value))
    for attr in ("label", "content", "title", "subtitle", "tooltip"):
        val = getattr(control, attr, None)
        if isinstance(val, str) and val:
            texts.append(val)
        elif isinstance(val, ft.Control):
            texts.extend(_collect_texts(val))
    controls = getattr(control, "controls", None)
    if isinstance(controls, list):
        for child in controls:
            texts.extend(_collect_texts(child))
    return texts


@pytest.fixture
def ctx(tmp_path: Path) -> _ResyncContext:
    app = _StubApp(tmp_path)
    view = AddSyncWizardView(app)
    return _ResyncContext(tmp_path=tmp_path, app=app, view=view)


@given('the user is on the "Add & Sync Sources" view')
def given_on_add_sync_view(ctx: _ResyncContext) -> None:
    ctx.built_control = ctx.view.build()


@given('the "Add New Sources" mode is active by default')
def given_add_new_sources_default(ctx: _ResyncContext) -> None:
    assert ctx.view.wizard_mode == "add_sources"


@given('the user has staged 2 new files in "Add New Sources" mode')
def given_staged_two_files(ctx: _ResyncContext) -> None:
    ctx.app.state.candidate_sources = [
        {"id": "c1", "title": "one.md", "path_or_url": str(ctx.tmp_path / "one.md")},
        {"id": "c2", "title": "two.md", "path_or_url": str(ctx.tmp_path / "two.md")},
    ]


@when('the user switches to the "Browse Local Library" mode')
def when_switch_to_browse_library(ctx: _ResyncContext) -> None:
    ctx.view.set_wizard_mode("browse_library")


@when('the user switches back to the "Add New Sources" mode')
def when_switch_back_to_add_sources(ctx: _ResyncContext) -> None:
    ctx.view.set_wizard_mode("add_sources")


@then('the "Browse Local Library" filter chip bar and shared Bundle Inspector are visible')
def then_filter_bar_and_inspector_visible(ctx: _ResyncContext) -> None:
    assert ctx.view.wizard_mode == "browse_library"
    assert isinstance(ctx.view._library_bundle_inspector, BundleInspector)
    panel = ctx.view._active_screen_host.content
    joined = " ".join(_collect_texts(panel))
    assert "Origin:" in joined
    assert "Type:" in joined


@then('the "Source Library Only (Local Markdown)" checkbox is not shown')
def then_no_source_library_only_checkbox(ctx: _ResyncContext) -> None:
    joined = " ".join(_collect_texts(ctx.view._active_screen_host.content))
    assert "Source Library Only (Local Markdown)" not in joined


@then("a read-only note confirms normalized Markdown is already stored in the local Source Library")
def then_read_only_note_visible(ctx: _ResyncContext) -> None:
    joined = " ".join(_collect_texts(ctx.view._active_screen_host.content))
    assert "already stored in your local Source Library" in joined


@then("the 2 staged import items remain intact")
def then_two_staged_items_intact(ctx: _ResyncContext) -> None:
    assert len(ctx.app.state.candidate_sources) == 2


@given(
    "the local Source Library contains imported bundles with distinct original and processed timestamps"
)
def given_entries_with_distinct_timestamps(ctx: _ResyncContext) -> None:
    ctx.entries = [
        _make_entry(
            ctx.tmp_path,
            "b_match",
            "Early Author Recent Import",
            original_ts="2025-02-15T10:00:00Z",
            processed_ts="2026-12-24T10:00:00Z",
        ),
        _make_entry(
            ctx.tmp_path,
            "b_old_proc",
            "Early Author Old Import",
            original_ts="2025-02-15T10:00:00Z",
            processed_ts="2025-03-01T10:00:00Z",
        ),
        _make_entry(
            ctx.tmp_path,
            "b_new_orig",
            "Recent Author Recent Import",
            original_ts="2026-12-20T10:00:00Z",
            processed_ts="2026-12-24T10:00:00Z",
        ),
    ]
    ctx.view.set_library_entries_for_resync(ctx.entries)


@when("the user applies an original date range chip matching earlier documents")
def when_apply_original_date_range(ctx: _ResyncContext) -> None:
    ctx.view.library_resync_state.original_start = "2025-01-01"
    ctx.view.library_resync_state.original_end = "2025-12-31"
    ctx.view._apply_resync_filters()


@when("the user applies a processed date range chip matching recent imports")
def when_apply_processed_date_range(ctx: _ResyncContext) -> None:
    ctx.view.library_resync_state.processed_start = "2026-12-01"
    ctx.view.library_resync_state.processed_end = "2026-12-31"
    ctx.view._apply_resync_filters()


@then("only bundles matching both the original date range and processed date range are listed")
def then_only_matching_date_bundles_listed(ctx: _ResyncContext) -> None:
    ids = [e.source_id for e in ctx.view._resync_filtered_entries]
    assert ids == ["b_match"]


@then("the live result count badge reflects the filtered bundle count")
def then_count_badge_reflects_filtered(ctx: _ResyncContext) -> None:
    assert ctx.view._resync_count_badge.value == "Showing 1 of 3 bundles"


@given(
    'the local Source Library contains bundles from "Local Folder", "Web", "Email", "Cloud Drive", and "Media" origins'
)
def given_entries_all_origins(ctx: _ResyncContext) -> None:
    ctx.entries = [
        _make_entry(
            ctx.tmp_path,
            "local_pdf",
            "Research PDF",
            location="research/paper.pdf",
            content_type="pdf",
        ),
        _make_entry(
            ctx.tmp_path,
            "web_md",
            "Web Research MD",
            location="https://example.com/research/guide",
            content_type="markdown",
        ),
        _make_entry(
            ctx.tmp_path,
            "email_office",
            "Email Deck",
            location="imap://inbox/research/slides",
            content_type="office",
        ),
        _make_entry(
            ctx.tmp_path,
            "cloud_html",
            "Cloud Article",
            location="onedrive://research/article.html",
            content_type="web_html",
        ),
        _make_entry(
            ctx.tmp_path,
            "media_audio",
            "Podcast Episode",
            location="https://youtube.com/watch?v=123",
            content_type="audio_transcript",
        ),
        _make_entry(
            ctx.tmp_path,
            "local_mixed_other",
            "Other Folder Bundle",
            location="archive/bundle",
            content_type="mixed_bundle",
        ),
    ]
    ctx.view.set_library_entries_for_resync(ctx.entries)


@given(
    'the bundles include "PDF", "Markdown", "Office docs", "Web/HTML", "Audio/Transcripts", and "Mixed Bundle" content types'
)
def given_all_content_types_present(ctx: _ResyncContext) -> None:
    types = {e.original_content_type for e in ctx.entries}
    assert {"pdf", "markdown", "office", "web_html", "audio_transcript", "mixed_bundle"} <= types


@when('the user selects the "Local Folder" and "Web" source origin chips')
def when_select_local_and_web_origins(ctx: _ResyncContext) -> None:
    ctx.view._toggle_origin_chip("local_folder", True)
    ctx.view._toggle_origin_chip("web", True)


@when('the user narrows the location filter to folder prefix "research/"')
def when_narrow_location_prefix(ctx: _ResyncContext) -> None:
    ctx.view.library_resync_state.location_prefix = "research/"
    ctx.view._apply_resync_filters()


@when('the user selects the "PDF" and "Markdown" content type chips')
def when_select_pdf_and_markdown(ctx: _ResyncContext) -> None:
    ctx.view._toggle_content_type_chip("pdf", True)
    ctx.view._toggle_content_type_chip("markdown", True)


@then(
    'only bundles matching origin ("Local Folder" or "Web") and prefix "research/" and content type ("PDF" or "Markdown") are listed'
)
def then_only_matching_facets_listed(ctx: _ResyncContext) -> None:
    ids = {e.source_id for e in ctx.view._resync_filtered_entries}
    assert ids == {"local_pdf", "web_md"}


@then("the live result count badge matches the visible bundle count")
def then_count_badge_matches_visible(ctx: _ResyncContext) -> None:
    expected = len(ctx.view._resync_filtered_entries)
    total = len(ctx.entries)
    assert ctx.view._resync_count_badge.value == f"Showing {expected} of {total} bundles"


@given("the local Source Library contains no imported bundles")
def given_empty_library(ctx: _ResyncContext) -> None:
    ctx.entries = []
    ctx.view.set_library_entries_for_resync([])


@then('a plain-English empty library state is shown with an "Add New Sources" button')
def then_empty_library_state(ctx: _ResyncContext) -> None:
    joined = " ".join(_collect_texts(ctx.view._active_screen_host.content))
    assert "Your local Source Library is empty." in joined
    assert "Add New Sources" in joined


@when('the user clicks the "Add New Sources" button from the empty state')
def when_click_add_new_sources_cta(ctx: _ResyncContext) -> None:
    ctx.view.set_wizard_mode("add_sources")


@then('the view switches to the "Add New Sources" mode')
def then_mode_is_add_sources(ctx: _ResyncContext) -> None:
    assert ctx.view.wizard_mode == "add_sources"


@given("the local Source Library contains 3 imported bundles")
def given_three_bundles(ctx: _ResyncContext) -> None:
    ctx.entries = [
        _make_entry(ctx.tmp_path, f"b{i}", f"Bundle {i}", content_type="markdown")
        for i in range(1, 4)
    ]
    ctx.view.set_library_entries_for_resync(ctx.entries)


@when("the user selects filter chips that match zero bundles")
def when_select_zero_match_filters(ctx: _ResyncContext) -> None:
    ctx.view._toggle_content_type_chip("audio_transcript", True)


@then('a plain-English zero-match empty state is shown with a "Clear filters" button')
def then_zero_match_state(ctx: _ResyncContext) -> None:
    joined = " ".join(_collect_texts(ctx.view._active_screen_host.content))
    assert "No bundles match your current filters." in joined
    assert "Clear filters" in joined


@when('the user clicks "Clear filters"')
def when_click_clear_filters(ctx: _ResyncContext) -> None:
    ctx.view.clear_library_filters()


@then("all active filter chips are reset and all 3 bundles are displayed")
def then_all_three_bundles_displayed(ctx: _ResyncContext) -> None:
    assert not ctx.view.library_resync_state.origins
    assert not ctx.view.library_resync_state.content_types
    assert len(ctx.view._resync_filtered_entries) == 3


@given("the local Source Library contains 2 previously imported bundles")
def given_two_imported_bundles(ctx: _ResyncContext) -> None:
    ctx.entries = [
        _make_entry(ctx.tmp_path, "imp1", "Imported One"),
        _make_entry(ctx.tmp_path, "imp2", "Imported Two"),
    ]
    ctx.view.set_library_entries_for_resync(ctx.entries)


@given('"AnythingLLM" is configured as an export destination')
def given_anythingllm_configured(ctx: _ResyncContext) -> None:
    ctx.app.state.anythingllm_enabled = True


@when("the user checks both bundles in the shared Bundle Inspector")
def when_check_both_bundles(ctx: _ResyncContext) -> None:
    ctx.view._library_bundle_inspector.toggle_bundle_checked("imp1", checked=True)
    ctx.view._library_bundle_inspector.toggle_bundle_checked("imp2", checked=True)


@when('the user selects "AnythingLLM" as the target destination')
def when_select_anythingllm(ctx: _ResyncContext) -> None:
    ctx.view.library_resync_state.selected_targets = {"AnythingLLM"}


@when('the user clicks "Sync Selected Bundles"')
def when_click_sync_selected(ctx: _ResyncContext) -> None:
    ctx.view.sync_selected_library_bundles()


@then(
    "the selected bundles are routed to the target sync coordinator without re-importing or duplicating local Markdown files"
)
def then_routed_with_skip_import(ctx: _ResyncContext) -> None:
    assert len(ctx.app.coordinator.synced_calls) == 1
    ids, targets, skip_import = ctx.app.coordinator.synced_calls[0]
    assert set(ids) == {"imp1", "imp2"}
    assert "AnythingLLM" in targets
    assert skip_import is True


@then("the sync completes successfully for the selected bundles")
def then_sync_completed(ctx: _ResyncContext) -> None:
    assert "Synced 2 bundle(s)" in ctx.view.library_resync_state.status_message


@given("the local Source Library contains 1 previously imported bundle")
def given_one_imported_bundle(ctx: _ResyncContext) -> None:
    ctx.entries = [_make_entry(ctx.tmp_path, "imp_only", "Single Bundle")]
    ctx.view.set_library_entries_for_resync(ctx.entries)


@given('the user\'s "Google NotebookLM" authentication session has expired')
def given_nlm_auth_expired(ctx: _ResyncContext) -> None:
    ctx.app.state.auth_required = True


@when("the user checks the bundle in the shared Bundle Inspector")
def when_check_single_bundle(ctx: _ResyncContext) -> None:
    ctx.view._library_bundle_inspector.toggle_bundle_checked("imp_only", checked=True)


@when('the user selects "Google NotebookLM" as the target destination')
def when_select_google_notebooklm(ctx: _ResyncContext) -> None:
    ctx.view.library_resync_state.selected_targets = {"Google NotebookLM"}


@then('an inline "Sign in to NotebookLM" recovery card is displayed')
def then_inline_signin_card_shown(ctx: _ResyncContext) -> None:
    assert ctx.view._resync_auth_card_container.visible is True
    joined = " ".join(_collect_texts(ctx.view._resync_auth_card_container.content))
    assert "Sign in to NotebookLM" in joined


@then('no CLI command hints such as "notebookbridge auth" are shown')
def then_no_cli_hints_in_recovery_card(ctx: _ResyncContext) -> None:
    joined = " ".join(_collect_texts(ctx.view._resync_auth_card_container.content)).lower()
    assert "notebookbridge auth" not in joined
    assert "uv run" not in joined


@when("the user completes sign-in via the recovery card")
def when_complete_signin_via_card(ctx: _ResyncContext) -> None:
    ctx.view.complete_resync_auth_and_resume()


@then("the pending bundle re-sync resumes automatically and completes successfully")
def then_resync_resumed_and_completed(ctx: _ResyncContext) -> None:
    assert ctx.view.library_resync_state.auth_recovery_required is False
    assert len(ctx.app.coordinator.synced_calls) == 1
    ids, targets, skip_import = ctx.app.coordinator.synced_calls[0]
    assert ids == ["imp_only"]
    assert targets == ["Google NotebookLM"]
    assert skip_import is True

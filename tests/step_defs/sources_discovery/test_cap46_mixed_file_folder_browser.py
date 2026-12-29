"""Step definitions for Feature 46.1: Custom In-App Mixed Files & Folders Browser."""
# ruff: noqa: E501, SLF001

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui import universal_app
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView
from notebookbridge.gui.views.mixed_file_browser import (
    IMAGE_EXTENSIONS,
    MAX_COUNT_CAP,
    SUPPORTED_EXTENSIONS,
    FolderCountResult,
    MixedFilesystemBrowserDialog,
    count_folder_sync,
    get_quick_shortcuts,
)
from notebookbridge.utils.cloud_placeholders import (
    FolderScanResult,
    scan_local_folder,
    scan_local_paths,
)
from tests.fixtures.fault_builders import build_onedrive_placeholder
from tests.fixtures.hostile_fs import build_hostile_fs_corpus

if TYPE_CHECKING:
    import os
    from collections.abc import Callable
    from typing import Any

FEATURE_FILE = "../../features/sources_discovery/cap46_mixed_file_folder_browser.feature"


@scenario(
    FEATURE_FILE,
    "Multi-select mixed files and folders across navigation preserving selection",
)
def test_multi_select_mixed_across_navigation() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Navigate via quick shortcuts, drive switcher, and editable path bar",
)
def test_navigate_shortcuts_root_and_path_bar() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Filter entries by filename and toggle Show hidden files",
)
def test_filter_entries_and_hidden_toggle() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Compute asynchronous recursive folder count badge with 500+ cap and two-tier summary",
)
def test_async_recursive_count_500_cap_and_cancel() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Toggle Include subfolders and expand Preview included files list",
)
def test_include_subfolders_and_preview() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Surface plain-English per-file skip reasons in Screen 1 expandable amber warning banner without CLI hints",
)
def test_per_file_skip_reasons_without_cli_hints() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Handle unreadable folders, broken symlinks, and missing typed paths gracefully",
)
def test_handle_hostile_paths_and_broken_symlinks() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Bound path bar and long labels inside dialog with visible entry list scrollbar",
)
def test_bound_path_bar_ellipsis_and_scrollbar() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Navigate backward and upward using Back and Up icon buttons",
)
def test_back_and_up_navigation_buttons() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Include OneDrive quick shortcut from environment variables or home fallback",
)
def test_onedrive_quick_shortcut_detection() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Navigate pasted quoted paths and handle resolve failures gracefully",
)
def test_quoted_paths_and_resolve_fallbacks() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Ignore __MACOSX and AppleDouble files and count nested subfolders accurately",
)
def test_ignore_macos_junk_and_count_subfolders() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Confirming a folder in the mixed browser stages candidate files and deduplicates repeated selections",
)
def test_confirm_folder_stages_and_deduplicates_candidates() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Confirming a single PDF dispatches scanning onto a background task instead of blocking the UI thread",
)
def test_confirm_single_pdf_dispatches_background_scan() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Include all supported image extensions consistently across browser counting, preview, and staging",
)
def test_image_extensions_included_consistently() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Separate inner entry list scrollbar from outer dialog scrollbar with right-side clearance",
)
def test_separate_inner_and_outer_scrollbars() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Disable and block selection of unsupported files in the mixed file browser",
)
def test_disable_and_block_unsupported_files_in_browser() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Skip unsupported formats like m4a once without surfacing a red error banner",
)
def test_skip_unsupported_formats_like_m4a_without_error_banner() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Parse safe lossless document format aliases without error",
)
def test_parse_safe_lossless_format_aliases() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "OS file picker and fallback scan worker filter out unsupported extensions",
)
def test_os_picker_and_fallback_scan_filter_unsupported() -> None:
    pass


@dataclass
class _BrowserCtx:
    tmp_path: Path
    dialog: MixedFilesystemBrowserDialog | None = None
    start_dir: Path | None = None
    sibling_dir: Path | None = None
    md_file: Path | None = None
    pdf_file: Path | None = None
    subfolder: Path | None = None
    large_folder: Path | None = None
    scan_result: FolderScanResult | None = None
    count_result: FolderCountResult | None = None
    stale_applied: bool = False
    unreadable_dir: Path | None = None
    valid_sibling: Path | None = None
    broken_link: Path | None = None
    empty_file: Path | None = None
    extra_paths: dict[str, Path] = field(default_factory=dict)
    pick_calls: list[dict[str, Any]] = field(default_factory=list)
    picked_field_value: str = ""
    dir_candidates: list[dict[str, Any]] = field(default_factory=list)
    single_candidates: list[dict[str, Any]] = field(default_factory=list)
    single_skipped: list[Any] = field(default_factory=list)
    shortcut_results: dict[str, list[tuple[str, Path]]] = field(default_factory=dict)
    count_hidden_on: FolderCountResult | None = None
    count_hidden_off: FolderCountResult | None = None
    count_capped_with_sub: FolderCountResult | None = None
    exists_calls_on_symlink: int = 0
    folder_scan_result: FolderScanResult | None = None
    wizard: AddSyncWizardView | None = None
    bg_calls: list[tuple[Callable[..., Any], dict[str, Any]]] = field(default_factory=list)
    worker_started: bool = False
    worker_finished: bool = False


@pytest.fixture
def ctx(tmp_path: Path) -> _BrowserCtx:
    return _BrowserCtx(tmp_path=tmp_path)


@given("the user opens the custom in-app mixed browser dialog from Screen 1 Browse")
def given_open_mixed_browser(ctx: _BrowserCtx) -> None:
    start_dir = ctx.tmp_path / "start"
    sibling_dir = ctx.tmp_path / "sibling"
    subfolder = start_dir / "nested"
    subfolder.mkdir(parents=True)
    sibling_dir.mkdir(parents=True)
    md_file = start_dir / "notes.md"
    md_file.write_text("# Notes\n\nContent.", encoding="utf-8")
    (subfolder / "inner.md").write_text("# Inner\n\nNested.", encoding="utf-8")
    pdf_file = sibling_dir / "paper.pdf"
    pdf_file.write_bytes(b"%PDF-1.4 sample")

    ctx.start_dir = start_dir
    ctx.sibling_dir = sibling_dir
    ctx.subfolder = subfolder
    ctx.md_file = md_file
    ctx.pdf_file = pdf_file
    ctx.dialog = MixedFilesystemBrowserDialog(start_dir=start_dir, run_async=False)


@given("the user checks an individual Markdown file and a subfolder in the starting directory")
def given_check_file_and_folder(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.md_file is not None
    assert ctx.subfolder is not None
    ctx.dialog.toggle_file(ctx.md_file, checked=True)
    ctx.dialog.toggle_folder(ctx.subfolder, checked=True)


@when("the user navigates into a sibling directory and checks an additional PDF file")
def when_nav_sibling_check_pdf(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.sibling_dir is not None
    assert ctx.pdf_file is not None
    assert ctx.dialog.navigate_to(ctx.sibling_dir) is True
    ctx.dialog.toggle_file(ctx.pdf_file, checked=True)


@when("the user navigates back to the starting directory")
def when_nav_back_to_start(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.start_dir is not None
    assert ctx.dialog.navigate_to(ctx.start_dir) is True


@then("the previously checked file and subfolder remain selected")
def then_selections_preserved(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.md_file in ctx.dialog.state.selected_files
    assert ctx.pdf_file in ctx.dialog.state.selected_files
    assert ctx.subfolder in ctx.dialog.state.selected_folders


@then(
    "the two-tier bottom summary counter reflects all checked files and folders across both directories"
)
def then_two_tier_summary(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert "2 files, 1 folder selected" in ctx.dialog.summary_text
    assert "3 total files to import" in ctx.dialog.summary_text


@given(
    "the custom in-app mixed browser dialog is open with quick shortcuts for Home, Desktop, Documents, and Downloads"
)
def given_dialog_with_shortcuts(ctx: _BrowserCtx) -> None:
    home = ctx.tmp_path / "home"
    desktop = home / "Desktop"
    docs = home / "Documents"
    downloads = home / "Downloads"
    for d in (home, desktop, docs, downloads):
        d.mkdir(parents=True)
    ctx.extra_paths = {"target": docs, "home": home, "desktop": desktop}
    ctx.dialog = MixedFilesystemBrowserDialog(
        start_dir=home,
        roots=[ctx.tmp_path, home],
        shortcuts=[
            ("Home", home),
            ("Desktop", desktop),
            ("Documents", docs),
            ("Downloads", downloads),
        ],
        run_async=False,
    )


@given("a drive or root switcher displays the available Windows drive letters or POSIX root")
def given_root_switcher_present(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert len(ctx.dialog._root_dd.options) >= 1


@when(
    "the user activates a quick shortcut, switches roots, and submits a valid path in the editable path bar"
)
def when_nav_via_shortcut_root_path(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.dialog.activate_shortcut("Desktop") is True
    assert ctx.dialog.switch_root(ctx.tmp_path) is True
    assert ctx.dialog.navigate_to(ctx.extra_paths["target"]) is True


@then("the directory listing updates to each target location without losing existing selections")
def then_listing_updated(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.dialog.state.current_dir == ctx.extra_paths["target"].resolve()


@then(
    "submitting a nonexistent path shows a plain-English inline error without crashing or printing CLI hints"
)
def then_nonexistent_path_inline_error(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    missing = ctx.tmp_path / "does_not_exist_xyz"
    assert ctx.dialog.navigate_to(missing) is False
    err = ctx.dialog.inline_error.lower()
    assert "does not exist" in err
    assert "notebookbridge auth" not in err
    assert "uv run" not in err


@given("the current directory contains visible files, Unicode filenames, and hidden dotfiles")
def given_dir_with_unicode_and_hidden(ctx: _BrowserCtx) -> None:
    d = ctx.tmp_path / "filter_dir"
    d.mkdir()
    (d / "report.md").write_text("# Report", encoding="utf-8")
    (d / "caf\u00e9_notes.md").write_text("# Cafe", encoding="utf-8")
    (d / ".hidden_report.md").write_text("# Secret", encoding="utf-8")
    ctx.start_dir = d
    ctx.dialog = MixedFilesystemBrowserDialog(start_dir=d, run_async=False)


@when("the dialog opens with Show hidden files disabled by default")
def when_dialog_hidden_disabled(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.dialog.state.show_hidden is False


@then("hidden entries are not displayed in the listing")
def then_hidden_not_displayed(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    names = {p.name for p in ctx.dialog.visible_entries()}
    assert ".hidden_report.md" not in names
    assert "caf\u00e9_notes.md" in names


@when("the user types a case-insensitive substring in the filename filter")
def when_type_filter_substring(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    ctx.dialog.set_filter_text("REPORT")


@then(
    "only matching entries in the current directory remain visible without clearing prior selections"
)
def then_only_matching_visible(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    names = {p.name for p in ctx.dialog.visible_entries()}
    assert names == {"report.md"}


@when("the user enables the Show hidden files toggle")
def when_enable_hidden_toggle(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    ctx.dialog.set_show_hidden(True)


@then("hidden dotfiles matching the active filter become visible")
def then_hidden_matching_visible(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    names = {p.name for p in ctx.dialog.visible_entries()}
    assert names == {"report.md", ".hidden_report.md"}


@given(
    "the user checks a large folder containing more than 500 supported files and nested subfolders"
)
def given_large_folder_over_500(ctx: _BrowserCtx) -> None:
    large = ctx.tmp_path / "large"
    nested = large / "sub"
    nested.mkdir(parents=True)
    for i in range(260):
        (large / f"root_{i}.md").write_text("x", encoding="utf-8")
        (nested / f"sub_{i}.md").write_text("x", encoding="utf-8")
    ctx.large_folder = large
    ctx.dialog = MixedFilesystemBrowserDialog(start_dir=ctx.tmp_path, run_async=True)
    ctx.dialog.toggle_folder(large, checked=True)


@when("the background recursive counter completes without blocking the UI thread")
def when_wait_bg_counter(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.large_folder is not None
    deadline = time.monotonic() + 5.0
    target = ctx.large_folder.resolve()
    while time.monotonic() < deadline:
        if target in ctx.dialog.folder_counts and "500+" in ctx.dialog.summary_text:
            break
        time.sleep(0.02)
    ctx.count_result = ctx.dialog.folder_counts.get(target)


@then("the checked folder displays an inline badge showing 500+ supported files")
def then_badge_shows_500_plus(ctx: _BrowserCtx) -> None:
    assert ctx.count_result is not None
    assert ctx.count_result.capped is True
    assert ctx.count_result.supported_count == MAX_COUNT_CAP
    assert "500+ supported files" in ctx.count_result.badge_label()


@then("the two-tier bottom summary counter displays 500+ in the total files to import")
def then_summary_shows_500_plus(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert "500+ total files to import" in ctx.dialog.summary_text


@when("the user unchecks the folder while another count is in flight")
def when_uncheck_while_in_flight(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.large_folder is not None
    ctx.dialog.toggle_folder(ctx.large_folder, checked=False)
    stale = FolderCountResult(
        supported_count=12,
        subfolder_count=1,
        capped=False,
        preview_files=(),
        generation=9999,
    )
    ctx.stale_applied = ctx.dialog.handle_count_result(ctx.large_folder, stale)


@then("the cancelled count result is discarded without overwriting the UI with stale numbers")
def then_stale_result_discarded(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.stale_applied is False
    assert not ctx.dialog.folder_counts


@given("the user has checked a folder containing both root-level files and nested subfolder files")
def given_folder_with_root_and_nested(ctx: _BrowserCtx) -> None:
    root = ctx.tmp_path / "scope"
    nested = root / "deep"
    nested.mkdir(parents=True)
    (root / "top.md").write_text("# Top", encoding="utf-8")
    (nested / "inner.md").write_text("# Inner", encoding="utf-8")
    ctx.subfolder = root
    ctx.dialog = MixedFilesystemBrowserDialog(start_dir=ctx.tmp_path, run_async=False)
    ctx.dialog.toggle_folder(root, checked=True)


@when("the user disables the Include subfolders toggle")
def when_disable_include_subfolders(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    ctx.dialog.set_include_subfolders(False)


@then("folder counts recompute asynchronously to exclude nested subfolder files")
def then_counts_exclude_nested(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.subfolder is not None
    res = ctx.dialog.folder_counts[ctx.subfolder.resolve()]
    assert res.supported_count == 1


@when("the user expands the Preview included files list inside the dialog")
def when_expand_preview_list(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    ctx.dialog._preview_tile.expanded = True


@then("the preview lists only the files matching the current Include subfolders setting")
def then_preview_matches_setting(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    names = {p.name for p in ctx.dialog.preview_included_files()}
    assert names == {"top.md"}


@given(
    "a selected batch contains a valid Markdown sibling, an unreadable permission-denied PDF, a legacy .doc file, and a cloud-only OneDrive placeholder"
)
def given_mixed_skip_batch(ctx: _BrowserCtx) -> None:
    valid = ctx.tmp_path / "valid_sibling.md"
    valid.write_text("# Valid\n\nReady to import.", encoding="utf-8")
    legacy_doc = ctx.tmp_path / "budget_legacy.doc"
    legacy_doc.write_bytes(b"legacy binary")
    placeholder = ctx.tmp_path / "roadmap.onedrive_placeholder"
    placeholder.write_text("", encoding="utf-8")
    unreadable = ctx.tmp_path / "quarterly_scan.pdf"
    unreadable.write_bytes(b"%PDF-1.4")
    ctx.valid_sibling = valid
    ctx.extra_paths = {
        "valid": valid,
        "legacy": legacy_doc,
        "placeholder": placeholder,
        "unreadable": unreadable,
    }


@when("Screen 1 finishes scanning the batch")
def when_scan_batch(ctx: _BrowserCtx, monkeypatch: pytest.MonkeyPatch) -> None:
    unreadable_path = ctx.extra_paths["unreadable"]
    orig_stat = type(unreadable_path).stat

    def _patched_stat(self: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if self == unreadable_path:
            msg = "permission denied"
            raise PermissionError(msg)
        return orig_stat(self, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(type(unreadable_path), "stat", _patched_stat)
    ctx.scan_result = scan_local_paths(list(ctx.extra_paths.values()))


@then("the valid Markdown sibling is added as an importable candidate")
def then_valid_sibling_candidate(ctx: _BrowserCtx) -> None:
    assert ctx.scan_result is not None
    names = [c["name"] for c in ctx.scan_result.candidates]
    assert names == ["valid_sibling.md"]


@then(
    "Screen 1 shows the expandable amber warning banner listing each skipped file beside its full plain-English reason"
)
def then_skipped_reasons_present(ctx: _BrowserCtx) -> None:
    assert ctx.scan_result is not None
    by_name = {entry.path.name: entry.reason for entry in ctx.scan_result.skipped_reasons}
    assert "budget_legacy.doc" in by_name
    assert ".docx" in by_name["budget_legacy.doc"]
    assert "roadmap.onedrive_placeholder" in by_name
    assert "Retry OneDrive downloads" in by_name["roadmap.onedrive_placeholder"]
    assert "quarterly_scan.pdf" in by_name
    assert "permission denied" in by_name["quarterly_scan.pdf"].lower()


@then(
    "none of the banner text is truncated to 80 characters, contains a raw traceback, or prints CLI command hints such as notebookbridge auth"
)
def then_no_truncation_traceback_or_cli_hints(ctx: _BrowserCtx) -> None:
    assert ctx.scan_result is not None
    for entry in ctx.scan_result.skipped_reasons:
        assert not entry.reason.endswith("...")
        assert "traceback" not in entry.reason.lower()
        assert "notebookbridge auth" not in entry.reason.lower()
        assert "uv run" not in entry.reason.lower()


@given("a workspace contains a permission-denied folder, a broken symlink, and a zero-byte file")
def given_hostile_workspace(ctx: _BrowserCtx) -> None:
    ws = ctx.tmp_path / "hostile"
    ws.mkdir()
    locked = ws / "locked"
    locked.mkdir()
    valid = ws / "good.md"
    valid.write_text("# Good\n\nValid content.", encoding="utf-8")
    empty = ws / "notes_empty.md"
    empty.write_text("", encoding="utf-8")
    broken = ws / "broken_link.md"
    broken.symlink_to(ws / "missing_target.md")
    ctx.start_dir = ws
    ctx.unreadable_dir = locked
    ctx.valid_sibling = valid
    ctx.empty_file = empty
    ctx.broken_link = broken
    ctx.dialog = MixedFilesystemBrowserDialog(start_dir=ws, run_async=False)


@when(
    "the user navigates into the permission-denied folder or submits a missing typed path in the path bar"
)
def when_nav_into_missing_or_locked(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.dialog.navigate_to(ctx.tmp_path / "nonexistent_dir") is False


@then("the dialog shows a plain-English inline error without closing or losing existing selections")
def then_inline_error_without_closing(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert "does not exist" in ctx.dialog.inline_error.lower()
    # Also verify count_folder_sync never crashes on broken symlink
    assert ctx.start_dir is not None
    res = count_folder_sync(ctx.start_dir, cancel_event=threading.Event())
    assert res.supported_count >= 1


@when("the user selects the directory containing the broken symlink and zero-byte file")
def when_select_broken_and_empty_dir(ctx: _BrowserCtx) -> None:
    assert ctx.valid_sibling is not None
    assert ctx.broken_link is not None
    assert ctx.empty_file is not None
    ctx.scan_result = scan_local_paths([ctx.valid_sibling, ctx.broken_link, ctx.empty_file])


@then(
    "the scanner skips the broken symlink and zero-byte file with explicit plain-English reasons while keeping valid sibling files ready to import"
)
def then_broken_and_empty_skipped_with_reasons(ctx: _BrowserCtx) -> None:
    assert ctx.scan_result is not None
    assert [c["name"] for c in ctx.scan_result.candidates] == ["good.md"]
    by_name = {entry.path.name: entry.reason for entry in ctx.scan_result.skipped_reasons}
    assert "broken_link.md" in by_name
    assert "symbolic link" in by_name["broken_link.md"].lower()
    assert "notes_empty.md" in by_name
    assert "empty (0 bytes)" in by_name["notes_empty.md"].lower()


@when("the user checks a folder with a very long nested file path and inspects the dialog controls")
def when_check_long_path_and_inspect_controls(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.start_dir is not None
    long_dir = ctx.start_dir / ("long_segment_" * 6)
    long_dir.mkdir(parents=True, exist_ok=True)
    long_file = long_dir / ("very_long_filename_" * 5 + ".md")
    long_file.write_text("# Long", encoding="utf-8")
    ctx.dialog.toggle_folder(long_dir, checked=True)
    ctx.dialog._refresh_entries()
    ctx.dialog._refresh_preview()


@then("the path bar and folder row expansion flags live on direct Row children to prevent overflow")
def then_row_expand_on_direct_children(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    body = ctx.dialog.dialog.content
    assert isinstance(body, ft.Container)
    col = body.content
    assert isinstance(col, ft.Column)
    nav_row = col.controls[1]
    assert isinstance(nav_row, ft.Row)
    path_matches = [
        c
        for c in nav_row.controls
        if isinstance(c, ft.Semantics) and c.content is ctx.dialog._path_field
    ]
    assert len(path_matches) == 1
    assert path_matches[0].expand is True
    assert not ctx.dialog._path_field.expand

    # Check folder row open_target Semantics carries expand=True rather than inner Container
    folder_rows = [
        r
        for r in ctx.dialog._entry_list.controls
        if isinstance(r, ft.Row)
        and any(
            isinstance(c, ft.Semantics) and (c.label or "").startswith("Open folder ")
            for c in r.controls
        )
    ]
    assert folder_rows, "Expected at least one folder row in entry list"
    for row in folder_rows:
        open_sem = next(
            c
            for c in row.controls
            if isinstance(c, ft.Semantics) and (c.label or "").startswith("Open folder ")
        )
        assert open_sem.expand is True
        assert isinstance(open_sem.content, ft.Container)
        assert not open_sem.content.expand


@then("long file, folder, and preview labels truncate with ellipsis on a single line")
def then_long_labels_ellipsis(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    for row in ctx.dialog._entry_list.controls:
        if not isinstance(row, ft.Row):
            continue
        for ctrl in row.controls:
            if isinstance(ctrl, ft.Semantics) and isinstance(ctrl.content, ft.Container):
                inner_row = ctrl.content.content
                if isinstance(inner_row, ft.Row):
                    texts = [t for t in inner_row.controls if isinstance(t, ft.Text) and t.expand]
                    for t in texts:
                        assert t.max_lines == 1
                        assert t.overflow == ft.TextOverflow.ELLIPSIS
            elif isinstance(ctrl, ft.Text) and ctrl.expand:
                assert ctrl.max_lines == 1
                assert ctrl.overflow == ft.TextOverflow.ELLIPSIS

    preview_controls = ctx.dialog._preview_tile.controls or []
    preview_texts = [c for c in preview_controls if isinstance(c, ft.Text)]
    assert preview_texts, "Expected preview rows for checked long-path folder"
    for pt in preview_texts:
        assert pt.max_lines == 1
        assert pt.overflow == ft.TextOverflow.ELLIPSIS


@then("the entry list enables an always-visible scrollbar")
def then_entry_list_scrollbar_visible(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.dialog._entry_list.scroll == ft.ScrollMode.ALWAYS


@then(
    "the Back button is initially disabled and Back, Up, and Go buttons expose unique accessible labels"
)
def then_back_disabled_and_unique_labels(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.dialog._back_btn.disabled is True
    assert ctx.dialog._up_btn.disabled is False
    tooltips = [
        ctx.dialog._back_btn.tooltip,
        ctx.dialog._up_btn.tooltip,
        ctx.dialog._go_btn.tooltip,
    ]
    assert all(isinstance(t, str) and t.strip() for t in tooltips)
    assert len(set(tooltips)) == 3

    body = ctx.dialog.dialog.content
    assert isinstance(body, ft.Container)
    col = body.content
    assert isinstance(col, ft.Column)
    nav_row = col.controls[1]
    assert isinstance(nav_row, ft.Row)
    sem_labels = [
        c.label
        for c in nav_row.controls
        if isinstance(c, ft.Semantics)
        and c.content in (ctx.dialog._back_btn, ctx.dialog._up_btn, ctx.dialog._go_btn)
    ]
    assert len(sem_labels) == 3
    assert len(set(sem_labels)) == 3


@when("the user navigates into the nested subfolder and clicks Up then Back")
def when_nav_nested_then_up_then_back(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.subfolder is not None
    assert ctx.dialog.navigate_to(ctx.subfolder) is True
    assert ctx.dialog._back_btn.disabled is False
    assert ctx.dialog.go_up() is True
    ctx.extra_paths["after_up"] = ctx.dialog.state.current_dir
    assert ctx.dialog.go_back() is True
    ctx.extra_paths["after_back"] = ctx.dialog.state.current_dir


@then("Up returns to the starting directory and Back returns to the nested subfolder")
def then_up_and_back_targets(ctx: _BrowserCtx) -> None:
    assert ctx.start_dir is not None
    assert ctx.subfolder is not None
    assert ctx.extra_paths["after_up"] == ctx.start_dir.resolve()
    assert ctx.extra_paths["after_back"] == ctx.subfolder.resolve()


@then("navigating to the filesystem root disables the Up button")
def then_root_disables_up(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.start_dir is not None
    fs_root = Path(ctx.start_dir.resolve().anchor)
    assert ctx.dialog.navigate_to(fs_root) is True
    assert ctx.dialog._up_btn.disabled is True
    assert ctx.dialog.go_up() is False


@given("a synthetic home directory with and without OneDrive directories and environment variables")
def given_synthetic_onedrive_homes(ctx: _BrowserCtx) -> None:
    home_plain = ctx.tmp_path / "home_plain"
    home_with_od = ctx.tmp_path / "home_with_od"
    od_fallback = home_with_od / "OneDrive"
    od_env = ctx.tmp_path / "env_onedrive"
    od_consumer = ctx.tmp_path / "env_consumer"
    od_commercial = ctx.tmp_path / "env_commercial"
    for d in (home_plain, home_with_od, od_fallback, od_env, od_consumer, od_commercial):
        d.mkdir(parents=True)
    ctx.extra_paths = {
        "home_plain": home_plain,
        "home_with_od": home_with_od,
        "od_fallback": od_fallback,
        "od_env": od_env,
        "od_consumer": od_consumer,
        "od_commercial": od_commercial,
    }


@when("quick shortcuts are queried for each OneDrive configuration")
def when_query_onedrive_shortcuts(ctx: _BrowserCtx, monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        monkeypatch.delenv(var, raising=False)

    ctx.shortcut_results["none"] = get_quick_shortcuts(home=ctx.extra_paths["home_plain"])
    ctx.shortcut_results["fallback"] = get_quick_shortcuts(home=ctx.extra_paths["home_with_od"])

    monkeypatch.setenv("OneDrive", str(ctx.extra_paths["od_env"]))
    ctx.shortcut_results["env_main"] = get_quick_shortcuts(home=ctx.extra_paths["home_plain"])

    monkeypatch.delenv("OneDrive", raising=False)
    monkeypatch.setenv("OneDriveConsumer", str(ctx.extra_paths["od_consumer"]))
    ctx.shortcut_results["env_consumer"] = get_quick_shortcuts(home=ctx.extra_paths["home_plain"])

    monkeypatch.delenv("OneDriveConsumer", raising=False)
    monkeypatch.setenv("OneDriveCommercial", str(ctx.extra_paths["od_commercial"]))
    ctx.shortcut_results["env_commercial"] = get_quick_shortcuts(home=ctx.extra_paths["home_plain"])


@then(
    "OneDrive appears alongside Home, Desktop, Documents, and Downloads only when a OneDrive directory exists"
)
def then_onedrive_shortcut_results(ctx: _BrowserCtx) -> None:
    assert [label for label, _ in ctx.shortcut_results["none"]] == [
        "Home",
        "Desktop",
        "Documents",
        "Downloads",
    ]
    fallback = dict(ctx.shortcut_results["fallback"])
    assert fallback["OneDrive"] == ctx.extra_paths["od_fallback"].resolve()
    assert dict(ctx.shortcut_results["env_main"])["OneDrive"] == ctx.extra_paths["od_env"].resolve()
    assert (
        dict(ctx.shortcut_results["env_consumer"])["OneDrive"]
        == ctx.extra_paths["od_consumer"].resolve()
    )
    assert (
        dict(ctx.shortcut_results["env_commercial"])["OneDrive"]
        == ctx.extra_paths["od_commercial"].resolve()
    )


@when("the user navigates to a sibling directory wrapped in quotes with a trailing slash")
def when_nav_quoted_trailing_slash(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.sibling_dir is not None
    quoted = f'"{ctx.sibling_dir}/"'
    ctx.extra_paths["quoted_ok"] = Path("ok" if ctx.dialog.navigate_to(quoted) else "fail")


@then("navigation succeeds and updates the current directory")
def then_nav_quoted_succeeded(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.sibling_dir is not None
    assert ctx.extra_paths["quoted_ok"].name == "ok"
    assert ctx.dialog.state.current_dir == ctx.sibling_dir.resolve()


@when("Path.resolve raises OSError during manual navigation to a valid directory")
def when_resolve_raises_oserror(ctx: _BrowserCtx, monkeypatch: pytest.MonkeyPatch) -> None:
    assert ctx.dialog is not None
    assert ctx.start_dir is not None
    target = ctx.start_dir
    orig_resolve = Path.resolve

    def _patched_resolve(self: Path, strict: bool = False) -> Path:  # noqa: FBT001, FBT002
        if self == target:
            msg = "reparse point resolve error"
            raise OSError(msg)
        return orig_resolve(self, strict=strict)

    monkeypatch.setattr(Path, "resolve", _patched_resolve)
    ok = ctx.dialog.navigate_to(str(target))
    ctx.extra_paths["resolve_ok"] = Path("ok" if ok else "fail")


@then("navigation still succeeds using the expanded path without crashing")
def then_resolve_fallback_succeeded(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.start_dir is not None
    assert ctx.extra_paths["resolve_ok"].name == "ok"
    assert ctx.dialog.state.current_dir == ctx.start_dir


@when("Path.expanduser raises RuntimeError during navigation")
def when_expanduser_raises_runtime(ctx: _BrowserCtx, monkeypatch: pytest.MonkeyPatch) -> None:
    assert ctx.dialog is not None
    assert ctx.sibling_dir is not None

    def _patched_expanduser(_self: Path) -> Path:
        msg = "Could not determine home directory"
        raise RuntimeError(msg)

    monkeypatch.setattr(Path, "expanduser", _patched_expanduser)
    ok = ctx.dialog.navigate_to(str(ctx.sibling_dir))
    ctx.extra_paths["expanduser_ok"] = Path("ok" if ok else "fail")


@then("navigation handles it gracefully without an unhandled exception")
def then_expanduser_runtime_handled(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.sibling_dir is not None
    assert ctx.extra_paths["expanduser_ok"].name == "ok"
    assert ctx.dialog.state.current_dir == ctx.sibling_dir.resolve()


@given(
    "a folder containing nested subfolders, valid files, __MACOSX junk, and ._* AppleDouble files"
)
def given_macos_junk_corpus(ctx: _BrowserCtx) -> None:
    root = ctx.tmp_path / "macos_corpus"
    sub_a = root / "alpha"
    sub_b = sub_a / "deep"
    macosx = root / "__MACOSX"
    macosx_sub = macosx / "alpha"
    for d in (sub_b, macosx_sub):
        d.mkdir(parents=True)
    (root / "keep.md").write_text("# Keep", encoding="utf-8")
    (root / "._keep.md").write_bytes(b"\x00\x05\x16\x07appledouble")
    (sub_a / "nested.pdf").write_bytes(b"%PDF-1.4 valid")
    (sub_a / "._nested.pdf").write_bytes(b"\x00\x05\x16\x07appledouble")
    (sub_b / "deep.txt").write_text("deep text", encoding="utf-8")
    (macosx / "._keep.md").write_bytes(b"\x00\x05\x16\x07junk")
    (macosx_sub / "ghost.md").write_text("# Ghost", encoding="utf-8")
    sym = root / "sym_target.md"
    sym.symlink_to(root / "keep.md")

    capped_root = ctx.tmp_path / "capped_with_sub"
    z_sub = capped_root / "z_sub"
    z_sub.mkdir(parents=True)
    for i in range(505):
        (capped_root / f"a_{i:04d}.md").write_text("x", encoding="utf-8")
    (z_sub / "z_doc.md").write_text("z", encoding="utf-8")

    ctx.extra_paths = {"root": root, "capped_root": capped_root, "symlink": sym}


@when("counting the folder with show_hidden enabled and disabled")
def when_count_with_hidden_modes(ctx: _BrowserCtx, monkeypatch: pytest.MonkeyPatch) -> None:
    root = ctx.extra_paths["root"]
    sym = ctx.extra_paths["symlink"]
    orig_exists = Path.exists

    def _tracking_exists(self: Path) -> bool:
        if self == sym:
            ctx.exists_calls_on_symlink += 1
        return orig_exists(self)

    monkeypatch.setattr(Path, "exists", _tracking_exists)
    ctx.count_hidden_off = count_folder_sync(root, include_subfolders=True, show_hidden=False)
    ctx.count_hidden_on = count_folder_sync(root, include_subfolders=True, show_hidden=True)
    ctx.count_capped_with_sub = count_folder_sync(
        ctx.extra_paths["capped_root"], include_subfolders=True, show_hidden=False
    )


@then("__MACOSX and ._* entries are excluded from file counts, subfolder counts, and previews")
def then_macos_junk_excluded_from_counts(ctx: _BrowserCtx) -> None:
    for res in (ctx.count_hidden_off, ctx.count_hidden_on):
        assert res is not None
        assert res.supported_count == 3
        assert res.subfolder_count == 2
        preview_names = {p.name for p in res.preview_files}
        assert preview_names == {"keep.md", "nested.pdf", "deep.txt"}
        assert all("__MACOSX" not in p.parts for p in res.preview_files)
        assert all(not p.name.startswith("._") for p in res.preview_files)


@then(
    "subfolder_count reflects the real nested subfolders even when 500+ files sort before a subfolder"
)
def then_subfolder_count_accurate_when_capped(ctx: _BrowserCtx) -> None:
    assert ctx.count_capped_with_sub is not None
    assert ctx.count_capped_with_sub.capped is True
    assert ctx.count_capped_with_sub.supported_count == MAX_COUNT_CAP
    assert ctx.count_capped_with_sub.subfolder_count == 1
    assert ctx.count_capped_with_sub.badge_label() == "500+ supported files - 1 subfolder"


@then(
    "count_folder_sync never calls Path.exists on symlinks and IMAGE_EXTENSIONS are included in SUPPORTED_EXTENSIONS"
)
def then_no_exists_on_symlink_and_images_included(ctx: _BrowserCtx) -> None:
    assert ctx.exists_calls_on_symlink == 0
    assert IMAGE_EXTENSIONS.issubset(SUPPORTED_EXTENSIONS)


@when("scan_local_folder and scan_local_paths scan the same junk-mixed corpus")
def when_scan_junk_corpus(ctx: _BrowserCtx) -> None:
    root = ctx.extra_paths["root"]
    ctx.folder_scan_result = scan_local_folder(root, recursive=True)
    ctx.scan_result = scan_local_paths(
        [
            root / "keep.md",
            root / "._keep.md",
            root / "__MACOSX" / "alpha" / "ghost.md",
            root / "alpha" / "nested.pdf",
        ]
    )


@then("__MACOSX and ._* entries are absent from candidates and skipped reasons")
def then_macos_junk_absent_from_scans(ctx: _BrowserCtx) -> None:
    assert ctx.folder_scan_result is not None
    assert ctx.scan_result is not None
    for scan in (ctx.folder_scan_result, ctx.scan_result):
        candidate_names = {c["name"] for c in scan.candidates}
        assert all(not n.startswith("._") for n in candidate_names)
        assert all("__MACOSX" not in c["path"] for c in scan.candidates)
        assert all(
            not s.path.name.startswith("._") and "__MACOSX" not in s.path.parts
            for s in scan.skipped_reasons
        )
    assert {c["name"] for c in ctx.folder_scan_result.candidates} == {
        "keep.md",
        "nested.pdf",
        "deep.txt",
        "sym_target.md",
    }
    assert {c["name"] for c in ctx.scan_result.candidates} == {"keep.md", "nested.pdf"}


def _make_wizard(tmp_path: Path) -> AddSyncWizardView:
    ws_dir = tmp_path / "wizard_workspace"
    ws_dir.mkdir(parents=True, exist_ok=True)
    cfg_store = AppConfigStore(config_path=tmp_path / "wizard_config.json")
    cfg_store.save(
        AppConfig(
            workspace_dir=str(ws_dir),
            state_dir=str(tmp_path / "wizard_state"),
            downloads_dir=str(tmp_path / "wizard_downloads"),
        )
    )
    app = NotebookBridgeUniversalApp(config_store=cfg_store, headless=True)
    return AddSyncWizardView(app)


@given(
    "a Screen 1 wizard with a folder containing valid Markdown files and a cloud-only placeholder"
)
def given_wizard_with_folder_and_placeholder(ctx: _BrowserCtx) -> None:
    folder = ctx.tmp_path / "mixed_folder"
    folder.mkdir(parents=True, exist_ok=True)
    md1 = folder / "alpha.md"
    md1.write_text("# Alpha\n\nFirst doc.", encoding="utf-8")
    md2 = folder / "beta.md"
    md2.write_text("# Beta\n\nSecond doc.", encoding="utf-8")
    placeholder = folder / "deferred.onedrive_placeholder"
    build_onedrive_placeholder(placeholder)
    ctx.start_dir = folder
    ctx.md_file = md1
    ctx.wizard = _make_wizard(ctx.tmp_path)


@when("the user confirms the folder via the mixed browser callback")
def when_confirm_folder_callback(ctx: _BrowserCtx) -> None:
    assert ctx.wizard is not None
    assert ctx.start_dir is not None
    ctx.wizard._on_mixed_browser_confirmed([ctx.start_dir])


@then("the wizard stages the valid Markdown files and displays the skipped files banner")
def then_wizard_stages_folder_and_shows_banner(ctx: _BrowserCtx) -> None:
    assert ctx.wizard is not None
    assert ctx.start_dir is not None
    staged_paths = {str(c.get("path_or_url", "")) for c in ctx.wizard.state.candidate_sources}
    assert str(ctx.start_dir / "alpha.md") in staged_paths
    assert str(ctx.start_dir / "beta.md") in staged_paths
    assert ctx.wizard._onedrive_placeholder_banner.visible is True
    assert ctx.wizard._skipped_files_tile.visible is True
    assert len(ctx.wizard._skipped_placeholders) == 1


@when("the user confirms the same folder and one of its Markdown files again")
def when_confirm_same_folder_and_file_again(ctx: _BrowserCtx) -> None:
    assert ctx.wizard is not None
    assert ctx.start_dir is not None
    assert ctx.md_file is not None
    ctx.wizard._on_mixed_browser_confirmed([ctx.start_dir, ctx.md_file])


@then("the wizard candidate list contains no duplicate paths")
def then_no_duplicate_staged_paths(ctx: _BrowserCtx) -> None:
    assert ctx.wizard is not None
    paths = [str(c.get("path_or_url", "")) for c in ctx.wizard.state.candidate_sources]
    assert len(paths) == len(set(paths))
    assert len(paths) == 2


@given("a Screen 1 wizard with a slow PDF scan worker")
def given_wizard_with_slow_pdf_worker(ctx: _BrowserCtx, monkeypatch: pytest.MonkeyPatch) -> None:
    pdf_dir = ctx.tmp_path / "pdf_docs"
    pdf_dir.mkdir(parents=True, exist_ok=True)
    pdf = pdf_dir / "report.pdf"
    pdf.write_text("fake pdf text content for staging", encoding="utf-8")
    ctx.pdf_file = pdf
    wizard = _make_wizard(ctx.tmp_path)
    ctx.wizard = wizard

    def _fake_scan_files_worker(
        path_str: str,
        *,
        include_subfolders: bool = False,
    ) -> int:
        _ = include_subfolders
        ctx.worker_started = True
        ctx.worker_finished = True
        return wizard.state.merge_candidates(
            [
                {
                    "id": f"file_{pdf.name}",
                    "title": pdf.name,
                    "file_type": "pdf",
                    "path_or_url": path_str,
                    "origin_group": "local",
                    "content": "fake pdf text",
                    "content_preview": "fake pdf text",
                    "selected": True,
                }
            ]
        )

    def _capture_background_task(fn: Callable[..., Any], *args: Any, **kwargs: Any) -> None:
        ctx.bg_calls.append((fn, {"args": args, "kwargs": kwargs}))

    monkeypatch.setattr(wizard, "_scan_files_worker", _fake_scan_files_worker)
    monkeypatch.setattr(wizard.coordinator, "run_background_task", _capture_background_task)


@when("the user confirms the PDF via the mixed browser callback")
def when_confirm_pdf_callback(ctx: _BrowserCtx) -> None:
    assert ctx.wizard is not None
    assert ctx.pdf_file is not None
    ctx.wizard._on_mixed_browser_confirmed([ctx.pdf_file])


@then("the confirmation callback returns immediately before the scan worker completes")
def then_callback_returns_before_worker_completes(ctx: _BrowserCtx) -> None:
    assert ctx.wizard is not None
    assert len(ctx.bg_calls) == 1
    assert ctx.worker_started is False
    assert ctx.worker_finished is False
    assert ctx.wizard._file_scan_progress_bar.visible is True
    assert ctx.wizard._file_scan_progress_bar.value is None


@when("the background scan task finishes")
def when_background_scan_finishes(ctx: _BrowserCtx) -> None:
    assert ctx.bg_calls
    fn, meta = ctx.bg_calls[0]
    kwargs = meta["kwargs"]
    result = fn(*meta["args"])
    on_complete = kwargs.get("on_complete")
    if callable(on_complete):
        on_complete(result)


@then("the PDF is staged in the wizard candidate list and the scan progress bar resets to idle")
def then_pdf_staged_and_progress_reset(ctx: _BrowserCtx) -> None:
    assert ctx.wizard is not None
    assert ctx.worker_finished is True
    staged_paths = {str(c.get("path_or_url", "")) for c in ctx.wizard.state.candidate_sources}
    assert str(ctx.pdf_file) in staged_paths
    assert ctx.wizard._file_scan_progress_bar.value == 0.0
    assert ctx.wizard._file_scan_progress_bar.visible is False


_IMAGE_FIXTURE_NAMES: tuple[str, ...] = (
    "diagram.png",
    "photo.jpg",
    "scan.JPEG",
    "archive.tiff",
    "page.TIF",
    "bitmap.bmp",
)


@given(
    "a folder containing Markdown, PDF, and supported image files in mixed case plus an unsupported .exe file"
)
def given_folder_with_image_files(ctx: _BrowserCtx) -> None:
    folder = ctx.tmp_path / "image_corpus"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "notes.md").write_text("# Notes", encoding="utf-8")
    (folder / "report.pdf").write_bytes(b"%PDF-1.4 valid")
    for img_name in _IMAGE_FIXTURE_NAMES:
        (folder / img_name).write_bytes(b"img-bytes")
    (folder / "installer.exe").write_bytes(b"MZ-binary")
    ctx.start_dir = folder
    ctx.dialog = MixedFilesystemBrowserDialog(start_dir=ctx.tmp_path, run_async=False)


@when("the mixed browser checks the folder and scans it for staging")
def when_browser_checks_and_scans_image_folder(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.start_dir is not None
    ctx.dialog.toggle_folder(ctx.start_dir, checked=True)
    ctx.count_result = ctx.dialog.folder_counts[ctx.start_dir.resolve()]
    ctx.folder_scan_result = scan_local_folder(
        ctx.start_dir, recursive=True, extensions=set(SUPPORTED_EXTENSIONS)
    )


@then("SUPPORTED_EXTENSIONS contains every extension from the shared IMAGE_EXTENSIONS constant")
def then_supported_contains_shared_image_extensions() -> None:
    expected = frozenset({".png", ".jpg", ".jpeg", ".jfif", ".tiff", ".tif", ".bmp", ".webp"})
    assert universal_app.IMAGE_EXTENSIONS is IMAGE_EXTENSIONS
    assert expected == IMAGE_EXTENSIONS
    assert IMAGE_EXTENSIONS.issubset(SUPPORTED_EXTENSIONS)


@then(
    "the folder count badge, preview list, and bottom summary include all six image files and exclude the .exe file"
)
def then_browser_counts_and_preview_include_images(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    assert ctx.count_result is not None
    expected_names = {"notes.md", "report.pdf", *_IMAGE_FIXTURE_NAMES}
    assert ctx.count_result.supported_count == 8
    assert ctx.count_result.badge_label() == "8 supported files - 0 subfolders"
    preview_names = {p.name for p in ctx.dialog.preview_included_files()}
    assert preview_names == expected_names
    assert "installer.exe" not in preview_names
    assert "8 total files to import" in ctx.dialog.summary_text


@then("scan_local_folder stages all six image files alongside the Markdown and PDF siblings")
def then_scan_local_folder_stages_images(ctx: _BrowserCtx) -> None:
    assert ctx.folder_scan_result is not None
    staged_names = {c["name"] for c in ctx.folder_scan_result.candidates}
    assert staged_names == {"notes.md", "report.pdf", *_IMAGE_FIXTURE_NAMES}
    assert "installer.exe" not in staged_names


@given("a hostile filesystem corpus directory")
def given_hostile_fs_corpus_dir(ctx: _BrowserCtx) -> None:
    corpus = build_hostile_fs_corpus(
        ctx.tmp_path / "browser_hostile",
        outside_dir=ctx.tmp_path / "browser_outside",
    )
    ctx.extra_paths["hostile_corpus_root"] = corpus.root


@when("count_folder_sync counts the hostile filesystem corpus")
def when_count_hostile_fs_corpus(ctx: _BrowserCtx) -> None:
    root = ctx.extra_paths["hostile_corpus_root"]
    ctx.count_results["hostile_hidden_on"] = count_folder_sync(
        root, include_subfolders=True, show_hidden=True
    )
    ctx.count_results["hostile_hidden_off"] = count_folder_sync(
        root, include_subfolders=True, show_hidden=False
    )


@then(
    "the mixed browser count excludes __MACOSX, AppleDouble files, and symlinks while keeping valid control files"
)
def then_mixed_browser_excludes_hostile_artifacts(ctx: _BrowserCtx) -> None:
    for key in ("hostile_hidden_on", "hostile_hidden_off"):
        res = ctx.count_results[key]
        preview_names = {p.name for p in res.preview_files}
        assert all("__MACOSX" not in p.parts for p in res.preview_files)
        assert all(not p.name.startswith("._") for p in res.preview_files)
        assert "escape_link.md" not in preview_names
        assert "broken_link.md" not in preview_names
        assert "notes.md" in preview_names
        assert "report.pdf" in preview_names
        assert "guide.md" in preview_names
        assert "résumé_日本語.txt" in preview_names


def _find_dialog_outer_column_and_entry_container(
    dialog: MixedFilesystemBrowserDialog,
) -> tuple[ft.Column, ft.Container]:
    body = dialog.dialog.content
    assert isinstance(body, ft.Container)
    outer_column = body.content
    assert isinstance(outer_column, ft.Column)
    entry_container = next(
        (
            ctrl
            for ctrl in outer_column.controls
            if isinstance(ctrl, ft.Container) and ctrl.content is dialog._entry_list
        ),
        None,
    )
    assert entry_container is not None, "Expected bordered Container wrapping _entry_list"
    return outer_column, entry_container


@then("both the outer dialog column and the inner entry list keep scrolling enabled")
def then_both_scroll_containers_enabled(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    outer_column, _entry_container = _find_dialog_outer_column_and_entry_container(ctx.dialog)
    assert outer_column.scroll == ft.ScrollMode.AUTO
    assert ctx.dialog._entry_list.scroll == ft.ScrollMode.ALWAYS


@then(
    "the inner entry list container reserves explicit right-side margin clearance from the outer scrollbar track"
)
def then_entry_container_has_right_clearance(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    _outer_column, entry_container = _find_dialog_outer_column_and_entry_container(ctx.dialog)
    assert isinstance(entry_container.margin, ft.Margin)
    assert entry_container.margin.right >= 16
    assert isinstance(ctx.dialog._entry_list.padding, ft.Padding)
    assert ctx.dialog._entry_list.padding.right >= 16


@given(
    "a folder containing a supported Markdown file, an m4a audio file, and an unsupported executable file"
)
def given_folder_with_supported_m4a_and_unsupported(ctx: _BrowserCtx) -> None:
    folder = ctx.tmp_path / "issue85_browser_filter"
    folder.mkdir(parents=True, exist_ok=True)
    md_file = folder / "notes.md"
    md_file.write_text("# Notes\n\nSupported markdown.", encoding="utf-8")
    m4a_file = folder / "meeting.m4a"
    m4a_file.write_bytes(b"ftypM4A ")
    exe_file = folder / "setup.exe"
    exe_file.write_bytes(b"MZ-binary")
    ctx.start_dir = folder
    ctx.extra_paths["md_file"] = md_file
    ctx.extra_paths["m4a_file"] = m4a_file
    ctx.extra_paths["exe_file"] = exe_file
    ctx.dialog = MixedFilesystemBrowserDialog(start_dir=folder, run_async=False)


@when("the user opens the mixed browser in that folder and attempts to toggle the unsupported file")
def when_toggle_unsupported_and_supported_files(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    ctx.dialog.toggle_file(ctx.extra_paths["exe_file"], checked=True)
    ctx.dialog.toggle_file(ctx.extra_paths["m4a_file"], checked=True)
    ctx.dialog.toggle_file(ctx.extra_paths["md_file"], checked=True)


@then(
    "the mixed browser disables the unsupported file checkbox and keeps it out of selected files "
    "while allowing the m4a and Markdown files"
)
def then_unsupported_checkbox_disabled_and_blocked(ctx: _BrowserCtx) -> None:
    assert ctx.dialog is not None
    exe_path = ctx.extra_paths["exe_file"].resolve()
    m4a_path = ctx.extra_paths["m4a_file"].resolve()
    md_path = ctx.extra_paths["md_file"].resolve()
    assert exe_path not in ctx.dialog.state.selected_files
    assert m4a_path in ctx.dialog.state.selected_files
    assert md_path in ctx.dialog.state.selected_files

    checkboxes_by_name: dict[str, ft.Checkbox] = {}
    for row in ctx.dialog._entry_list.controls:
        if not isinstance(row, ft.Row):
            continue
        row_text = next((c.value for c in row.controls if isinstance(c, ft.Text)), "")
        row_chk = next(
            (
                c.content if isinstance(c, ft.Semantics) else c
                for c in row.controls
                if isinstance(c, ft.Checkbox | ft.Semantics)
                and isinstance(c.content if isinstance(c, ft.Semantics) else c, ft.Checkbox)
            ),
            None,
        )
        if row_text and isinstance(row_chk, ft.Checkbox):
            checkboxes_by_name[row_text] = row_chk

    assert checkboxes_by_name["setup.exe"].disabled is True
    assert checkboxes_by_name["setup.exe"].value is False
    assert checkboxes_by_name["meeting.m4a"].disabled is not True
    assert checkboxes_by_name["notes.md"].disabled is not True


def _make_test_app_with_config(
    tmp_path: Path, suffix: str
) -> tuple[NotebookBridgeUniversalApp, AppConfig]:
    cfg_store = AppConfigStore(config_path=tmp_path / f"config_{suffix}.json")
    cfg = AppConfig(
        workspace_dir=str(tmp_path / f"ws_{suffix}"),
        state_dir=str(tmp_path / f"state_{suffix}"),
        downloads_dir=str(tmp_path / f"dl_{suffix}"),
    )
    cfg_store.save(cfg)
    return NotebookBridgeUniversalApp(config_store=cfg_store, headless=True), cfg


@given("a folder containing a Markdown file, an m4a audio file, and an unsupported binary file")
def given_folder_with_md_m4a_and_bin(ctx: _BrowserCtx) -> None:
    folder = ctx.tmp_path / "issue85_skip_all"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "readme.md").write_text("# Readme\n\nStill works.", encoding="utf-8")
    (folder / "recording.m4a").write_bytes(b"ftypM4A ")
    (folder / "archive.bin").write_bytes(b"\x00\x01\x02\x03")

    app, _cfg = _make_test_app_with_config(ctx.tmp_path, "skip")
    ctx.app = app
    ctx.start_dir = folder


@when("load_candidate_sources_from_path scans the mixed folder")
def when_scan_mixed_folder_issue85(ctx: _BrowserCtx) -> None:
    assert ctx.app is not None
    assert ctx.start_dir is not None
    ctx.app.load_candidate_sources_from_path(str(ctx.start_dir), update_ui=False, max_depth=1)


@then(
    "the Markdown sibling is staged, the unsupported files are skipped once with plain-English "
    "reasons, and no error banner is raised"
)
def then_skipped_once_without_error_banner(ctx: _BrowserCtx) -> None:
    assert ctx.app is not None
    assert ctx.app.workspace_state.last_error is None
    assert len(ctx.app.workspace_state.candidate_sources) == 1
    assert "readme.md" in str(ctx.app.workspace_state.candidate_sources[0].get("path_or_url", ""))
    assert len(ctx.app._skipped_reasons) == 2
    reasons_by_name = {entry.path.name: entry for entry in ctx.app._skipped_reasons}
    assert set(reasons_by_name.keys()) == {"recording.m4a", "archive.bin"}
    assert reasons_by_name["recording.m4a"].category == "unsupported_extension"
    assert reasons_by_name["archive.bin"].category == "unsupported_extension"
    for entry in reasons_by_name.values():
        assert "Unsupported file format" in entry.reason
        assert "Traceback" not in entry.reason
        assert "UnsupportedFormatError" not in entry.reason


@given("a folder containing safe alias files for Markdown, text, CSV, and XHTML")
def given_folder_with_safe_alias_files(ctx: _BrowserCtx) -> None:
    folder = ctx.tmp_path / "issue85_aliases"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "note_a.mkd").write_text("# Note A\n\nMarkdown alias.", encoding="utf-8")
    (folder / "note_b.mdown").write_text("# Note B\n\nMarkdown alias.", encoding="utf-8")
    (folder / "note_c.mkdn").write_text("# Note C\n\nMarkdown alias.", encoding="utf-8")
    (folder / "plain.text").write_text("Plain text alias content.", encoding="utf-8")
    (folder / "table.csv").write_text("col1,col2\na,b\n", encoding="utf-8")
    (folder / "page.xhtml").write_text(
        "<html><body><h1>Heading</h1><p>XHTML alias.</p></body></html>",
        encoding="utf-8",
    )

    app, _cfg = _make_test_app_with_config(ctx.tmp_path, "aliases")
    ctx.app = app
    ctx.start_dir = folder


@when("load_candidate_sources_from_path scans the alias folder")
def when_scan_alias_folder(ctx: _BrowserCtx) -> None:
    assert ctx.app is not None
    assert ctx.start_dir is not None
    ctx.app.load_candidate_sources_from_path(str(ctx.start_dir), update_ui=False, max_depth=1)


@then("every alias file is staged cleanly without triggering any error banner")
def then_all_aliases_staged_without_error(ctx: _BrowserCtx) -> None:
    assert ctx.app is not None
    assert ctx.app.workspace_state.last_error is None
    assert len(ctx.app._skipped_reasons) == 0
    staged_names = {
        Path(str(c.get("path_or_url", ""))).name for c in ctx.app.workspace_state.candidate_sources
    }
    assert staged_names == {
        "note_a.mkd",
        "note_b.mdown",
        "note_c.mkdn",
        "plain.text",
        "table.csv",
        "page.xhtml",
    }


@given(
    "a Screen 1 wizard without load_candidate_sources_from_path and a folder with supported "
    "and unsupported files"
)
def given_wizard_without_loader_and_mixed_folder(ctx: _BrowserCtx) -> None:
    folder = ctx.tmp_path / "issue85_fallback_filter"
    folder.mkdir(parents=True, exist_ok=True)
    md_file = folder / "notes.md"
    md_file.write_text("# Valid Notes\n\nKeep me.", encoding="utf-8")
    exe_file = folder / "payload.exe"
    exe_file.write_bytes(b"MZ-binary")

    cfg_store = AppConfigStore(config_path=ctx.tmp_path / "config_fb.json")
    cfg_store.save(
        AppConfig(
            workspace_dir=str(ctx.tmp_path / "ws_fb"),
            state_dir=str(ctx.tmp_path / "state_fb"),
            downloads_dir=str(ctx.tmp_path / "dl_fb"),
        )
    )
    ws_state = GuiWorkspaceState(
        state_dir=str(ctx.tmp_path / "state_fb"),
        downloads_dir=str(ctx.tmp_path / "dl_fb"),
    )
    pick_calls: list[dict[str, Any]] = []

    def _fake_pick_files(
        title: str,
        on_result: Callable[[list[str]], None],
        *,
        allowed_extensions: list[str] | None = None,
        allow_multiple: bool = False,
        on_error: Any = None,
    ) -> bool:
        pick_calls.append(
            {
                "title": title,
                "allowed_extensions": allowed_extensions,
                "allow_multiple": allow_multiple,
                "on_error": on_error,
            }
        )
        on_result([str(md_file), str(exe_file)])
        return True

    stub_app = SimpleNamespace(
        workspace_state=ws_state,
        config_store=cfg_store,
        coordinator=PipelineCoordinator(workspace_state=ws_state),
        _page=None,
        pick_files=_fake_pick_files,
        _target_gateway=None,
        _audio_gateway=None,
        _audio_download_gateway=None,
    )
    wizard = AddSyncWizardView(stub_app)  # type: ignore[arg-type]
    ctx.wizard = wizard
    ctx.start_dir = folder
    ctx.extra_paths["exe_file"] = exe_file
    ctx.extra_paths["md_file"] = md_file
    ctx.pick_calls = pick_calls


@when(
    "the user picks files and runs the fallback scan worker on the folder and an unsupported "
    "binary file"
)
def when_pick_and_run_fallback_scan(ctx: _BrowserCtx) -> None:
    assert ctx.wizard is not None
    assert ctx.start_dir is not None
    ctx.wizard._pick_files_for_scan(ctx.wizard._file_path_field, "Pick Files")
    ctx.picked_field_value = str(ctx.wizard._file_path_field.value or "")
    ctx.wizard.state.candidate_sources.clear()
    ctx.wizard._scan_files_worker(str(ctx.start_dir), include_subfolders=False)
    ctx.dir_candidates = list(ctx.wizard.state.candidate_sources)
    ctx.wizard.state.candidate_sources.clear()
    ctx.wizard._scan_files_worker(str(ctx.extra_paths["exe_file"]), include_subfolders=False)
    ctx.single_candidates = list(ctx.wizard.state.candidate_sources)
    ctx.single_skipped = list(ctx.wizard._skipped_reasons)


@then(
    "pick_files constrains allowed_extensions to SUPPORTED_EXTENSIONS and the fallback scan skips "
    "unsupported files without staging binary content"
)
def then_picker_and_fallback_scan_filtered(ctx: _BrowserCtx) -> None:
    assert len(ctx.pick_calls) == 1
    expected_exts = sorted(ext.lstrip(".") for ext in SUPPORTED_EXTENSIONS)
    assert ctx.pick_calls[0]["allowed_extensions"] == expected_exts

    assert "notes.md" in ctx.picked_field_value
    assert "payload.exe" not in ctx.picked_field_value

    dir_names = {Path(str(c.get("path_or_url", ""))).name for c in ctx.dir_candidates}
    assert dir_names == {"notes.md"}

    assert ctx.single_candidates == []
    assert len(ctx.single_skipped) == 1
    assert ctx.single_skipped[0].category == "unsupported_extension"

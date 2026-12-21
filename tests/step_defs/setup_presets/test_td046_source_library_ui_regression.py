"""Step definitions for td046_source_library_ui_regression.feature."""

# ruff: noqa: SLF001

import os
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock

import flet as ft
import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.gui.state import GuiWorkspaceState, UseCaseDestination
from notebookbridge.gui.theme import SPACING_XL, build_dark_theme
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView
from notebookbridge.gui.views.settings_tools import SettingsToolsView
from notebookbridge.gui.views.source_library import SourceLibraryView
from notebookbridge.services.notebook_sync_coordinator import (
    LocalDeletionResult,
    NotebookSyncCoordinator,
)
from notebookbridge.services.source_library import SourceLibraryEntry, SourceLibraryService
from notebookbridge.services.sync_ledger import SyncLedgerEntry, SyncLedgerService

scenarios("../../features/setup_presets/td046_source_library_ui_regression.feature")


def _wcag_contrast_ratio(hex1: str, hex2: str) -> float:
    """Compute WCAG 2.1 contrast ratio between two #RRGGBB hex colors."""

    def _rel_luminance(hex_color: str) -> float:
        h = hex_color.lstrip("#")
        rgb = [int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4)]
        lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    l1 = _rel_luminance(hex1)
    l2 = _rel_luminance(hex2)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def _walk_controls(root: Any) -> list[Any]:
    """Depth-first walk across Flet control trees."""
    visited: list[Any] = []
    stack: list[Any] = [root]
    while stack:
        node = stack.pop()
        if node is None:
            continue
        visited.append(node)
        content = getattr(node, "content", None)
        if content is not None:
            stack.append(content)
        controls = getattr(node, "controls", None)
        if isinstance(controls, list):
            stack.extend(controls)
    return visited


def _make_sync_coordinator_stub() -> SimpleNamespace:
    def _run_bg(
        fn: Any,
        *,
        page: Any = None,  # noqa: ARG001
        on_complete: Any = None,
        on_error: Any = None,
    ) -> None:
        try:
            res = fn()
        except BaseException as exc:  # noqa: BLE001
            if on_error is not None:
                on_error(exc)
            return
        if on_complete is not None:
            on_complete(res)

    return SimpleNamespace(run_background_task=_run_bg)


def _make_entry(idx: int, tmp_path: Path) -> SourceLibraryEntry:
    path = tmp_path / f"doc_{idx:03d}.md"
    path.write_text(f"Document {idx:03d} body.\n", encoding="utf-8")
    return SourceLibraryEntry(
        source_id=f"entry_{idx:03d}",
        title=f"Document {idx:03d}",
        path=path,
        content_hash="a" * 64,
        logical_hash="b" * 64,
        original_timestamp="2026-01-01T00:00:00Z",
        processed_timestamp="2026-01-01T00:00:00Z",
        original_source_location=str(path),
        original_content_type="text/markdown",
        author="Tester",
        tags=(),
        linked_notebooks=(),
        word_count=100 + idx,
    )


def _make_app(tmp_path: Path, *, form_factor: str = "DESKTOP") -> SimpleNamespace:
    ws_dir = tmp_path / "workspace"
    st_dir = tmp_path / "state"
    dl_dir = tmp_path / "downloads"
    ws_dir.mkdir(parents=True, exist_ok=True)
    st_dir.mkdir(parents=True, exist_ok=True)
    dl_dir.mkdir(parents=True, exist_ok=True)
    cfg = SimpleNamespace(
        workspace_dir=str(ws_dir),
        state_dir=str(st_dir),
        downloads_dir=str(dl_dir),
        profile_name="Tester",
        primary_email="tester@example.com",
        theme_mode="dark",
        preferred_browser="chromium",
        whisper_model_size="base",
        gemini_api_key="",
        default_notebook="Default",
        target_backend="localrag",
        target_endpoint="http://localhost:8000",
        target_api_key="",
        obsidian_vault_dir="",
    )
    return SimpleNamespace(
        workspace_state=GuiWorkspaceState(),
        coordinator=_make_sync_coordinator_stub(),
        config_store=SimpleNamespace(load=lambda: cfg, save=lambda _c: None),
        _page=None,
        form_factor=form_factor,
        navigate_to_view=MagicMock(),
    )


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Shared mutable scenario context."""
    return {}


@given("a SourceLibraryView with no indexed entries")
def given_empty_source_library(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["tmp_path"] = tmp_path
    view = SourceLibraryView(_make_app(tmp_path))
    view._entries = []
    ctx["view"] = view


@when("filters are applied on the empty library")
def when_apply_filters_empty(ctx: dict[str, Any]) -> None:
    ctx["view"]._on_apply_filters_clicked()


@then('the "Go to Add & Sync Sources" button should be visible')
def then_cta_visible(ctx: dict[str, Any]) -> None:
    btn = ctx["view"]._go_to_add_sync_btn
    assert btn.content == "Go to Add & Sync Sources"
    assert btn.visible is True


@when("the library has entries that do not match the active search filter")
def when_apply_filters_non_empty_no_match(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    view._entries = [_make_entry(1, ctx["tmp_path"])]
    view._search_field.value = "zzznomatchzzz"
    view._on_apply_filters_clicked()


@then('the "Go to Add & Sync Sources" button should be hidden')
def then_cta_hidden(ctx: dict[str, Any]) -> None:
    assert ctx["view"]._go_to_add_sync_btn.visible is False


@given("a SourceLibraryView with a navigation spy")
def given_library_nav_spy(ctx: dict[str, Any], tmp_path: Path) -> None:
    app = _make_app(tmp_path)
    ctx["app"] = app
    ctx["view"] = SourceLibraryView(app)


@when('the "Go to Add & Sync Sources" CTA callback is triggered')
def when_cta_clicked(ctx: dict[str, Any]) -> None:
    ctx["view"]._on_go_to_add_sync_clicked()


@then("the app should navigate to the add_sync_sources destination")
def then_navigated_add_sync(ctx: dict[str, Any]) -> None:
    ctx["app"].navigate_to_view.assert_called_once_with(UseCaseDestination.ADD_SYNC_SOURCES.value)


@given("a SourceLibraryView with 120 indexed entries and page size 50")
def given_120_entries(ctx: dict[str, Any], tmp_path: Path) -> None:
    view = SourceLibraryView(_make_app(tmp_path))
    view._page_size = 50
    view._entries = [_make_entry(i, tmp_path) for i in range(120)]
    view._filtered_entries = list(view._entries)
    ctx["view"] = view


@when("the table is rendered on page 1")
def when_render_page_1(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    view._current_page = 0
    view._render_table_rows()


@then(parsers.parse('the pagination row should be visible with "{label}"'))
def then_pagination_visible(ctx: dict[str, Any], label: str) -> None:
    view: SourceLibraryView = ctx["view"]
    assert view._pagination_row.visible is True
    assert view._page_indicator_text.value == label


@then("Previous Page should be disabled and Next Page should be enabled")
def then_prev_disabled_next_enabled(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    assert view._prev_page_btn.disabled is True
    assert view._next_page_btn.disabled is False


@then(parsers.parse("{count:d} rows should be displayed"))
def then_row_count(ctx: dict[str, Any], count: int) -> None:
    assert len(ctx["view"]._table_column.controls) == count


@when("Next Page is clicked twice to reach page 3")
def when_next_twice(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    view._on_next_page_clicked()
    view._on_next_page_clicked()


@then(parsers.parse('the pagination indicator should show "{label}"'))
def then_indicator_label(ctx: dict[str, Any], label: str) -> None:
    assert ctx["view"]._page_indicator_text.value == label


@then("Previous Page should be enabled and Next Page should be disabled")
def then_prev_enabled_next_disabled(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    assert view._prev_page_btn.disabled is False
    assert view._next_page_btn.disabled is True


@given("a SourceLibraryView built with a mock sync coordinator and target provider")
def given_library_mock_reconcile(ctx: dict[str, Any], tmp_path: Path) -> None:
    view = SourceLibraryView(_make_app(tmp_path))
    sync_coord = MagicMock()
    sync_coord.reconcile_pending_deletes.return_value = 0
    provider = MagicMock(name="resolved_provider")
    view._resolve_sync_coordinator = lambda st_dir: sync_coord  # noqa: ARG005  # type: ignore[method-assign]
    view._resolve_target_provider = lambda: provider  # type: ignore[method-assign]
    ctx["view"] = view
    ctx["sync_coord"] = sync_coord
    ctx["provider"] = provider
    ctx["built"] = view.build()


@when("the built view is inspected for the Reconcile action")
def when_inspect_reconcile(ctx: dict[str, Any]) -> None:
    ctx["nodes"] = _walk_controls(ctx["built"])


@then("the Reconcile button should be wrapped in ft.Semantics")
def then_reconcile_semantics(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    sem_wrappers = [
        n for n in ctx["nodes"] if isinstance(n, ft.Semantics) and n.content is view._reconcile_btn
    ]
    assert sem_wrappers, "Expected Reconcile button to be wrapped in ft.Semantics"


@when("the Reconcile action callback runs")
def when_reconcile_runs(ctx: dict[str, Any]) -> None:
    ctx["view"]._on_reconcile_clicked()


@then("reconcile_pending_deletes should be called with the resolved target_provider")
def then_reconcile_called_with_provider(ctx: dict[str, Any]) -> None:
    spy = ctx["sync_coord"].reconcile_pending_deletes
    spy.assert_called_once()
    assert spy.call_args.kwargs["target_provider"] is ctx["provider"]


@given("a SourceLibraryView built with default configuration")
def given_library_default(ctx: dict[str, Any], tmp_path: Path) -> None:
    view = SourceLibraryView(_make_app(tmp_path))
    ctx["built"] = view.build()


@when("the built view is inspected for the Refresh action")
def when_inspect_refresh(ctx: dict[str, Any]) -> None:
    ctx["nodes"] = _walk_controls(ctx["built"])


@then(parsers.parse('the Refresh button should be wrapped in ft.Semantics labeled "{label}"'))
def then_refresh_semantics(ctx: dict[str, Any], label: str) -> None:
    matches = [
        n
        for n in ctx["nodes"]
        if isinstance(n, ft.Semantics)
        and n.label == label
        and isinstance(n.content, ft.IconButton)
        and n.content.icon == ft.Icons.REFRESH
    ]
    assert matches, f"Expected Refresh IconButton wrapped in ft.Semantics(label={label!r})"


@given("a SourceLibraryView with a selected entry and a coordinator returning failed_paths")
def given_library_delete_failed(ctx: dict[str, Any], tmp_path: Path) -> None:
    view = SourceLibraryView(_make_app(tmp_path))
    entry = _make_entry(7, tmp_path)
    view._entries = [entry]
    view._filtered_entries = [entry]
    view._selected_entry_ids = {entry.source_id}
    sync_coord = MagicMock()
    sync_coord.delete_local_sources.return_value = LocalDeletionResult(
        deleted_paths=[],
        failed_paths={entry.path: "Permission denied: locked by OS"},
        tombstoned_blobs=[],
        remote_result=None,
    )
    provider = MagicMock(name="delete_provider")
    view._resolve_sync_coordinator = lambda st_dir: sync_coord  # noqa: ARG005  # type: ignore[method-assign]
    view._resolve_target_provider = lambda: provider  # type: ignore[method-assign]
    view.record_error = MagicMock()  # type: ignore[method-assign]
    ctx["view"] = view
    ctx["entry"] = entry
    ctx["sync_coord"] = sync_coord
    ctx["provider"] = provider


@when("local deletion is confirmed with remove_remote enabled")
def when_delete_confirmed(ctx: dict[str, Any]) -> None:
    ctx["view"]._execute_local_deletion([ctx["entry"]], remove_remote=True)


@then("delete_local_sources should receive the resolved target_provider")
def then_delete_receives_provider(ctx: dict[str, Any]) -> None:
    spy = ctx["sync_coord"].delete_local_sources
    spy.assert_called_once()
    assert spy.call_args.kwargs["remove_remote"] is True
    assert spy.call_args.kwargs["target_provider"] is ctx["provider"]


@then("the failure message from failed_paths should be surfaced in the status error")
def then_failed_paths_surfaced(ctx: dict[str, Any]) -> None:
    spy = ctx["view"].record_error
    spy.assert_called_once()
    exc = spy.call_args.args[0]
    assert "Permission denied: locked by OS" in str(exc)


@given("a markdown file whose filename stem differs from its frontmatter source_id")
def given_frontmatter_mismatch_file(ctx: dict[str, Any], tmp_path: Path) -> None:
    ws_dir = tmp_path / "workspace"
    st_dir = tmp_path / "state"
    ws_dir.mkdir(parents=True, exist_ok=True)
    st_dir.mkdir(parents=True, exist_ok=True)
    md_path = ws_dir / "friendly_filename.md"
    md_path.write_text(
        "---\nsource_id: canonical_fm_id_99\ntitle: Friendly\n---\nBody content.\n",
        encoding="utf-8",
    )
    ctx["ws_dir"] = ws_dir
    ctx["st_dir"] = st_dir
    ctx["md_path"] = md_path


@given("a sync ledger entry keyed by that frontmatter source_id")
def given_ledger_entry_for_fm_id(ctx: dict[str, Any]) -> None:
    ledger_svc = SyncLedgerService(state_dir=ctx["st_dir"])
    ledger = ledger_svc.load_ledger()
    ledger.entries["canonical_fm_id_99"] = SyncLedgerEntry(
        source_id="canonical_fm_id_99",
        part_index=0,
        title="Friendly",
        content_hash="a" * 64,
        logical_hash="b" * 64,
        target_type="localrag",
        notebook_slug="default",
        locally_deleted=False,
    )
    ledger_svc.save_ledger(ledger)
    ctx["ledger_svc"] = ledger_svc


@when("NotebookSyncCoordinator deletes the local source file")
def when_coord_deletes_file(ctx: dict[str, Any]) -> None:
    st_dir = ctx["st_dir"]
    ledger_svc = ctx.get("ledger_svc") or SyncLedgerService(state_dir=st_dir)
    coord = NotebookSyncCoordinator(
        library_service=SourceLibraryService(),
        ledger_service=ledger_svc,
    )
    ctx["ledger_svc"] = ledger_svc
    ctx["delete_result"] = coord.delete_local_sources(
        [ctx["md_path"]],
        ctx["ws_dir"],
        remove_remote=False,
    )


@then("the ledger entry for the frontmatter source_id should be marked locally_deleted")
def then_fm_entry_marked_deleted(ctx: dict[str, Any]) -> None:
    ledger = ctx["ledger_svc"].load_ledger()
    assert ledger.entries["canonical_fm_id_99"].locally_deleted is True


@given("a local markdown source whose unlink raises PermissionError")
def given_unlink_permission_error(
    ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_dir = tmp_path / "ws_perm"
    st_dir = tmp_path / "st_perm"
    ws_dir.mkdir(parents=True, exist_ok=True)
    st_dir.mkdir(parents=True, exist_ok=True)
    md_path = ws_dir / "locked.md"
    md_path.write_text("locked content", encoding="utf-8")

    orig_unlink = Path.unlink

    def _deny_unlink(self: Path, *, missing_ok: bool = False) -> None:
        if self == md_path:
            err_msg = "Operation not permitted"
            raise PermissionError(err_msg)
        orig_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(Path, "unlink", _deny_unlink)
    ctx["ws_dir"] = ws_dir
    ctx["st_dir"] = st_dir
    ctx["md_path"] = md_path


@then("the path should be recorded in failed_paths")
def then_path_in_failed_paths(ctx: dict[str, Any]) -> None:
    res: LocalDeletionResult = ctx["delete_result"]
    assert ctx["md_path"] in res.failed_paths
    assert "not permitted" in res.failed_paths[ctx["md_path"]].lower()


@given("a workspace whose .library/blobs directory is reported non-writable")
def given_non_writable_blobs(
    ctx: dict[str, Any], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ws_dir = tmp_path / "ws_ro_blobs"
    st_dir = tmp_path / "st_ro_blobs"
    blobs_dir = ws_dir / ".library" / "blobs"
    blobs_dir.mkdir(parents=True, exist_ok=True)
    st_dir.mkdir(parents=True, exist_ok=True)
    md_path = ws_dir / "doc_ro.md"
    md_path.write_text("content", encoding="utf-8")

    orig_access = os.access

    def _deny_blobs_access(path: Any, mode: int, *args: Any, **kwargs: Any) -> bool:
        if Path(path).resolve() == blobs_dir.resolve():
            return False
        return orig_access(path, mode, *args, **kwargs)

    monkeypatch.setattr(os, "access", _deny_blobs_access)
    ctx["ws_dir"] = ws_dir
    ctx["st_dir"] = st_dir
    ctx["md_path"] = md_path
    ctx["ledger_svc"] = SyncLedgerService(state_dir=st_dir)


@when("NotebookSyncCoordinator deletes a local source file")
def when_coord_deletes_ro_file(ctx: dict[str, Any]) -> None:
    when_coord_deletes_file(ctx)


@then("the deletion should abort with failed_paths mentioning permission denied")
def then_ro_blobs_aborted(ctx: dict[str, Any]) -> None:
    res: LocalDeletionResult = ctx["delete_result"]
    assert res.deleted_paths == []
    assert ctx["md_path"] in res.failed_paths
    assert "permission denied" in res.failed_paths[ctx["md_path"]].lower()


@when("the dark theme color scheme is constructed")
def when_build_dark_theme(ctx: dict[str, Any]) -> None:
    ctx["dark_theme"] = build_dark_theme()


@then(parsers.parse('outline should be "{outline}" and outline_variant should be "{variant}"'))
def then_outline_values(ctx: dict[str, Any], outline: str, variant: str) -> None:
    scheme = ctx["dark_theme"].color_scheme
    assert scheme is not None
    assert scheme.outline == outline
    assert scheme.outline_variant == variant


@then(
    parsers.parse(
        'both outline colors should achieve at least {min_ratio:f} WCAG contrast against "{bg}"'
    )
)
def then_outline_wcag(ctx: dict[str, Any], min_ratio: float, bg: str) -> None:
    scheme = ctx["dark_theme"].color_scheme
    assert scheme is not None
    outline_ratio = _wcag_contrast_ratio(str(scheme.outline), bg)
    variant_ratio = _wcag_contrast_ratio(str(scheme.outline_variant), bg)
    assert outline_ratio >= min_ratio, f"outline contrast {outline_ratio:.2f} < {min_ratio}"
    assert variant_ratio >= min_ratio, f"outline_variant contrast {variant_ratio:.2f} < {min_ratio}"


@given("a SettingsToolsView initialized on desktop form factor")
def given_settings_desktop(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["view"] = SettingsToolsView(_make_app(tmp_path, form_factor="DESKTOP"))


@then(parsers.parse("the workspace, state, and downloads folder fields should have width {w:d}"))
def then_folder_widths(ctx: dict[str, Any], w: int) -> None:
    view: SettingsToolsView = ctx["view"]
    assert view.workspace_dir_field.width == w
    assert view.state_dir_field.width == w
    assert view.downloads_dir_field.width == w


@when("the viewport form factor changes to mobile")
def when_settings_mobile(ctx: dict[str, Any]) -> None:
    ctx["view"].on_form_factor_changed("MOBILE")


@given("an AddSyncWizardView instance")
def given_wizard_view(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["view"] = AddSyncWizardView(_make_app(tmp_path, form_factor="DESKTOP"))


@when("Step 1 and Step 3 views are built")
def when_wizard_steps_built(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    ctx["step1"] = view._build_screen1()
    ctx["step3"] = view._build_screen3()


@then("Step 1 and Step 3 bottom containers should have SPACING_XL bottom padding")
def then_step_bottom_padding(ctx: dict[str, Any]) -> None:
    for step_name in ("step1", "step3"):
        nodes = _walk_controls(ctx[step_name])
        has_xl_bottom = any(
            isinstance(n, ft.Container)
            and n.padding is not None
            and getattr(n.padding, "bottom", None) == SPACING_XL
            for n in nodes
        )
        assert has_xl_bottom, f"Expected {step_name} to include a container with SPACING_XL bottom"


@when("an error card is rendered with technical details")
def when_error_card_rendered(ctx: dict[str, Any]) -> None:
    ctx["view"].record_error(RuntimeError("Detailed diagnostic trace"), None)


@then("the error card should use margin 0 and a dense ExpansionTile with min_tile_height 32")
def then_error_card_compact(ctx: dict[str, Any]) -> None:
    card = ctx["view"]._error_card_container.content
    assert isinstance(card, ft.Card)
    assert card.margin == 0
    nodes = _walk_controls(card)
    tiles = [n for n in nodes if isinstance(n, ft.ExpansionTile)]
    assert tiles
    assert tiles[0].dense is True
    assert tiles[0].min_tile_height == 32

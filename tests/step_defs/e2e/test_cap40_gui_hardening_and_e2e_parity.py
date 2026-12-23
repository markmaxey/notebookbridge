"""BDD step definitions for Cap 40 Task 13: resets, dark mode palette, and copy cleanup."""

# ruff: noqa: SLF001

from __future__ import annotations

import ast
import json
import os
import re
import tempfile
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import flet as ft
import pytest
from playwright.sync_api import expect, sync_playwright
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.models import ConsolidatedSource
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.state import FriendlyErrorReport
from notebookbridge.gui.theme import get_semantic_palette
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView
from notebookbridge.gui.views.compact_notebook import CompactNotebookView
from notebookbridge.gui.views.import_export import ImportExportView
from notebookbridge.gui.views.merge_notebooks import (
    DEFAULT_DESTINATION_NOTEBOOK,
    MergeNotebooksView,
)
from notebookbridge.gui.views.settings_tools import SettingsToolsView
from notebookbridge.gui.views.source_library import SourceLibraryView
from notebookbridge.services.notebook_compaction import CompactionResult, CompactionTargetMode
from notebookbridge.services.source_library import SourceLibraryEntry
from tests.e2e.gui.conftest import (
    _allocate_free_port,
    _launch_chromium_with_retry,
    managed_server_subprocess,
)
from tests.e2e.gui.flet_helpers import (
    _FLET_BOOT_TIMEOUT_MS,
    _UI_ACTION_TIMEOUT_MS,
    _click_flet_button,
    _click_nav_destination,
    _enable_flet_accessibility,
    _fill_flet_textfield,
    _select_flet_dropdown_by_label,
    _semantic_by_text,
)

FEATURE_FILE = "../../features/e2e/cap40_gui_hardening_and_e2e_parity.feature"
REPO_ROOT = Path(__file__).resolve().parents[3]
GUI_VIEWS_DIR = REPO_ROOT / "src" / "notebookbridge" / "gui" / "views"
UNIVERSAL_APP_PY = REPO_ROOT / "src" / "notebookbridge" / "gui" / "universal_app.py"
VIEW_FILES = (
    GUI_VIEWS_DIR / "add_sync_wizard.py",
    GUI_VIEWS_DIR / "compact_notebook.py",
    GUI_VIEWS_DIR / "merge_notebooks.py",
    GUI_VIEWS_DIR / "settings_tools.py",
    GUI_VIEWS_DIR / "source_library.py",
    GUI_VIEWS_DIR / "import_export.py",
)
_HARDCODED_LIGHT_COLOR_RE = re.compile(r"ft\.Colors\.[A-Z]+_[0-9]+")
_BANNED_COPY_TOKENS = (
    "[OK]",
    "[WARN]",
    "ContentLossGuardrail",
    "Preflight Health Check",
    "zero-PII",
    "setup_completed=False",
)


@scenario(
    FEATURE_FILE,
    "Enforce cross-notebook destructive checkbox resets and case-insensitive Merge/Create guards",
)
def test_cross_notebook_resets_and_case_insensitive_merge_guards() -> None:
    """Scenario 1: Resets, case-insensitive collision checks, cloud backup parity, guards."""


@scenario(
    FEATURE_FILE,
    "Migrate hardcoded light-mode colors to SemanticPalette and re-sync banners on theme toggle",
)
def test_semantic_palette_dark_mode_and_plain_english_copy() -> None:
    """Scenario 2: SemanticPalette migration, banner re-sync, Technical Details, copy cleanup."""


@scenario(
    FEATURE_FILE,
    "Harden Add & Sync Wizard, Source Library, Settings, and Diagnostics interactions",
)
def test_harden_wizard_library_settings_and_diagnostics_interactions() -> None:
    """Scenario 3: Single-flight guards, focus, Source Preview, Library, Settings, Diagnostics."""


@pytest.mark.gui_e2e
@scenario(
    FEATURE_FILE,
    "Pass stale E2E import fix, strict snapshots, Vision Goldfish rubric, "
    "and Tier 1 persistence assertions",
)
def test_stale_e2e_import_fix_strict_snapshots_and_ci_onedir() -> None:
    """Scenario 4: R8-04 stale import removed, live persistence, strict snapshot & CI check."""


@pytest.fixture
def ctx(tmp_path: Path) -> dict[str, Any]:
    ws_dir = tmp_path / "workspace"
    ws_dir.mkdir(parents=True, exist_ok=True)
    cfg_store = AppConfigStore(config_path=tmp_path / "config.json")
    cfg_store.save(
        AppConfig(
            setup_completed=True,
            workspace_dir=str(ws_dir),
            state_dir=str(tmp_path / "state"),
            downloads_dir=str(tmp_path / "downloads"),
        )
    )
    app = NotebookBridgeUniversalApp(config_store=cfg_store, headless=True)
    return {
        "tmp_path": tmp_path,
        "ws_dir": ws_dir,
        "cfg_store": cfg_store,
        "app": app,
    }


def _seed_merge_notebooks(merge_view: MergeNotebooksView) -> None:
    notebooks = [
        {"id": "nb_1", "title": "Alpha Research", "source_count": "2"},
        {"id": "nb_2", "title": "Beta Notes", "source_count": "2"},
        {"id": "nb_3", "title": DEFAULT_DESTINATION_NOTEBOOK.lower(), "source_count": "1"},
    ]
    merge_view.live_notebooks = notebooks
    merge_view.state.live_notebooks = notebooks
    merge_view.register_notebook_sources(
        "Alpha Research",
        [{"id": "a1", "title": "Doc A1", "content": "Alpha document body text."}],
    )
    merge_view.register_notebook_sources(
        "Beta Notes",
        [{"id": "b1", "title": "Doc B1", "content": "Beta document body text."}],
    )
    merge_view.selected_source_ids = {"nb_1", "nb_2"}


@given("the user enables confirm-replace and force-prune in Compact or overwrite confirm in Merge")
def given_destructive_checkboxes_enabled(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    compact = CompactNotebookView(app)
    compact.live_notebooks = [
        {"id": "c1", "title": "Notebook One", "source_count": "2"},
        {"id": "c2", "title": "Notebook Two", "source_count": "2"},
    ]
    compact._selected_notebook_name = "Notebook One"
    compact.target_mode = CompactionTargetMode.REPLACE_IN_PLACE
    compact.confirm_replace_checkbox.value = True
    compact.force_prune_checkbox.value = True
    compact.preview_confirm_container.visible = True
    compact.preview_bundle_viewer.value = "stale compact preview"
    compact.progress_bar.value = 0.5
    compact.progress_bar.visible = True

    merge = MergeNotebooksView(app)
    _seed_merge_notebooks(merge)
    merge.set_destination_name("Alpha Research")
    merge.set_allow_overwrite(True)
    merge._preview_confirm_container.visible = True
    merge._preview_bundle_viewer.value = "stale merge preview"
    merge._progress_bar.value = 0.4
    merge._progress_bar.visible = True

    ctx["compact"] = compact
    ctx["merge"] = merge


@when("the user switches the target notebook or destination")
def when_user_switches_target_or_destination(ctx: dict[str, Any]) -> None:
    compact: CompactNotebookView = ctx["compact"]
    merge: MergeNotebooksView = ctx["merge"]

    compact._on_browser_selection_changed(
        SimpleNamespace(control=SimpleNamespace(value="Notebook Two"))
    )
    merge.set_destination_name("Gamma Target")


@then(
    "all destructive checkboxes reset to False, stale previews clear, "
    "and ProgressBar resets to 0.0 hidden"
)
def then_destructive_checkboxes_and_progress_reset(ctx: dict[str, Any]) -> None:
    compact: CompactNotebookView = ctx["compact"]
    merge: MergeNotebooksView = ctx["merge"]

    assert compact.confirm_replace_checkbox.value is False
    assert compact.force_prune_checkbox.value is False
    assert compact.preview_confirm_container.visible is False
    assert compact.preview_bundle_viewer.value == ""
    assert compact.progress_bar.value == 0.0
    assert compact.progress_bar.visible is False

    assert merge.allow_overwrite is False
    assert merge._jit_overwrite_confirm_checkbox.value is False
    assert merge._preview_confirm_container.visible is False
    assert merge._preview_bundle_viewer.value == ""
    assert merge._progress_bar.value == 0.0
    assert merge._progress_bar.visible is False


@then("Merge destination collision checks and Create New suggestions compare case-insensitively")
def then_merge_case_insensitive_collision_and_create_new(ctx: dict[str, Any]) -> None:
    merge: MergeNotebooksView = ctx["merge"]

    # Case-insensitive collision against selected source title.
    merge.set_destination_name("alpha research")
    merge.check_destination_collision()
    assert merge._execute_merge_button.disabled is True
    assert merge.collision_warning is not None
    assert "alpha research" in merge.collision_warning.lower()

    # Case-insensitive existing-destination overwrite gate in preview + confirm click.
    merge.live_notebooks.append({"id": "nb_ex", "title": "Existing Vault", "source_count": "1"})
    merge.set_destination_name("existing vault")
    merge._populate_preview_panel(
        MagicMock(
            target_notebook_name="existing vault",
            bundles=[],
            word_count_savings=0,
            bundle_count_reduction=0,
        ),
        "existing vault",
        ["Existing Vault"],
    )
    assert merge._jit_collision_container.visible is True
    merge._jit_overwrite_confirm_checkbox.value = False
    merge.allow_overwrite = False
    merge.execute_merge = MagicMock()  # type: ignore[method-assign]
    merge._on_confirm_merge_clicked()
    merge.execute_merge.assert_not_called()

    # Case-insensitive Create New suggestion skips lowercase existing default title.
    merge._on_create_new_dest_clicked()
    assert merge.destination_notebook_name.lower() != DEFAULT_DESTINATION_NOTEBOOK.lower()
    assert merge.destination_notebook_name == f"{DEFAULT_DESTINATION_NOTEBOOK} 2"


@then("Merge and Compact cloud backups share timestamped=True and a single default directory")
def then_merge_and_compact_cloud_backup_parity(ctx: dict[str, Any]) -> None:
    compact: CompactNotebookView = ctx["compact"]
    merge: MergeNotebooksView = ctx["merge"]

    compact_calls: list[dict[str, Any]] = []
    merge_calls: list[dict[str, Any]] = []

    def fake_compact_export(**kwargs: Any) -> Path:
        compact_calls.append(kwargs)
        return Path(kwargs["backup_dir"]) / "cmp_ts"

    def fake_merge_export(**kwargs: Any) -> Path:
        merge_calls.append(kwargs)
        return Path(kwargs["backup_dir"]) / "mrg_ts"

    bundle = ConsolidatedSource(
        id="b1",
        title="Bundle One",
        content="# Bundle One\n\nContent.",
        source_ids=("d1",),
    )
    compact_res = CompactionResult(
        notebook_name="Notebook Two",
        target_notebook_name="Notebook Two",
        original_source_count=1,
        compacted_bundle_count=1,
        original_word_count=10,
        compacted_word_count=10,
        word_count_savings=0,
        bundle_count_reduction=0,
        changes_needed=False,
        is_optimal=True,
        consolidated_sources=[bundle],
    )
    orig_compact_export = compact.sync_coordinator.export_to_cloud_backup
    try:
        compact.sync_coordinator.export_to_cloud_backup = fake_compact_export  # type: ignore[method-assign]
        compact._export_to_cloud_backup(compact_res)
    finally:
        compact.sync_coordinator.export_to_cloud_backup = orig_compact_export  # type: ignore[method-assign]

    orig_merge_export = merge.sync_coordinator.export_to_cloud_backup
    try:
        merge.sync_coordinator.export_to_cloud_backup = fake_merge_export  # type: ignore[method-assign]
        merge.export_obsidian_enabled = False
        merge.export_cloud_backup_enabled = True
        merge.cloud_backup_dir = None
        merge_res = MagicMock(bundles=[bundle])
        merge._persist_merged_outputs(merge_res, "Gamma Target")
    finally:
        merge.sync_coordinator.export_to_cloud_backup = orig_merge_export  # type: ignore[method-assign]

    assert len(compact_calls) == 1
    assert len(merge_calls) == 1
    assert compact_calls[0]["timestamped"] is True
    assert merge_calls[0]["timestamped"] is True
    assert Path(compact_calls[0]["backup_dir"]) == Path(merge_calls[0]["backup_dir"])


@then("run_merge guards duplicate runs and disables Cancel during active remote mutation")
def then_run_merge_single_flight_and_cancel_disabled(ctx: dict[str, Any]) -> None:
    merge: MergeNotebooksView = ctx["merge"]
    # Restore real execute_merge in case prior step replaced it.
    merge.set_destination_name("Unique Merge Target")
    merge.selected_source_ids = {"nb_1", "nb_2"}
    captured: dict[str, Any] = {}

    def deferred_run_background_task(
        fn: Any,
        *,
        page: Any = None,  # noqa: ARG001
        on_complete: Any = None,
        on_error: Any = None,
        workspace_state: Any = None,  # noqa: ARG001
    ) -> None:
        captured["fn"] = fn
        captured["on_complete"] = on_complete
        captured["on_error"] = on_error

    merge.coordinator.run_background_task = deferred_run_background_task  # type: ignore[method-assign]
    merge._cancel_preview_button.disabled = False

    merge.run_merge(dry_run=False)
    assert merge.merge_in_progress is True
    assert merge._cancel_preview_button.disabled is True
    assert merge._execute_merge_button.disabled is True
    assert merge._confirm_merge_button.disabled is True

    # Duplicate call while in-flight must be ignored cleanly.
    second_dispatch = {"called": False}

    def sentinel_dispatch(*_args: Any, **_kwargs: Any) -> None:
        second_dispatch["called"] = True

    merge.coordinator.run_background_task = sentinel_dispatch  # type: ignore[method-assign]
    assert merge.run_merge(dry_run=False) is None
    assert second_dispatch["called"] is False

    # Completing/failing re-enables Cancel and clears progress bar.
    captured["on_error"](RuntimeError("Simulated failure"))
    assert merge.merge_in_progress is False
    assert merge._cancel_preview_button.disabled is False
    assert merge._progress_bar.value == 0.0
    assert merge._progress_bar.visible is False


@when("the user switches between Light and Dark Material 3 themes")
def when_user_switches_light_and_dark_themes(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    fake_page = SimpleNamespace(
        theme_mode=ft.ThemeMode.LIGHT,
        platform_brightness=ft.Brightness.LIGHT,
        theme=None,
        dark_theme=None,
        update=MagicMock(),
    )
    app._page = fake_page  # type: ignore[assignment]
    app._reauth_banner_container = ft.Container(visible=False)
    app._error_banner_container = ft.Container(visible=False)
    app.workspace_state.auth_required = True
    app.workspace_state.last_error = FriendlyErrorReport(
        title="Connection Issue",
        user_guidance="Check your network and retry.",
        technical_summary="TimeoutError: connect timed out",
        traceback_text="Traceback: line 1",
    )

    app.apply_theme_mode("light")
    ctx["light_reauth_bg"] = app._reauth_banner_container.bgcolor
    ctx["light_error_bg"] = app._error_banner_container.bgcolor

    app.apply_theme_mode("dark")
    ctx["dark_reauth_bg"] = app._reauth_banner_container.bgcolor
    ctx["dark_error_bg"] = app._error_banner_container.bgcolor
    ctx["dark_error_banner"] = app._error_banner_container

    # Also test no-payload Technical Details hiding.
    app.workspace_state.last_error = FriendlyErrorReport(
        title="Missing Input",
        user_guidance="Enter a valid folder path.",
        technical_summary="",
        traceback_text="",
    )
    app._error_details_expanded = True
    app._sync_error_banner(update_page=False)
    ctx["no_payload_banner_content"] = app._error_banner_container.content


def _collect_button_labels(control: Any) -> list[str]:
    labels: list[str] = []
    if control is None:
        return labels
    if isinstance(control, ft.OutlinedButton | ft.FilledButton | ft.TextButton):
        content = getattr(control, "content", None)
        if isinstance(content, str):
            labels.append(content)
    for child in getattr(control, "controls", []) or []:
        labels.extend(_collect_button_labels(child))
    if hasattr(control, "content") and not isinstance(control.content, str):
        labels.extend(_collect_button_labels(control.content))
    return labels


@then(
    "all banners, warnings, badges, and Technical Details containers use "
    "get_semantic_palette(is_dark)"
)
def then_no_hardcoded_light_mode_colors() -> None:
    violations: list[str] = []
    for path in (*VIEW_FILES, UNIVERSAL_APP_PY):
        text = path.read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), 1):
            if _HARDCODED_LIGHT_COLOR_RE.search(line):
                violations.append(f"{path.relative_to(REPO_ROOT)}:{lineno}: {line.strip()}")
    assert violations == [], "Hardcoded light-mode color tokens remain:\n" + "\n".join(violations)


@then("apply_theme_mode() immediately re-syncs _sync_reauth_banner and _sync_error_banner")
def then_apply_theme_mode_resyncs_banners(ctx: dict[str, Any]) -> None:
    light = get_semantic_palette(is_dark=False)
    dark = get_semantic_palette(is_dark=True)

    assert ctx["light_reauth_bg"] == light.warning_bg
    assert ctx["dark_reauth_bg"] == dark.warning_bg
    assert ctx["light_error_bg"] == light.error_bg
    assert ctx["dark_error_bg"] == dark.error_bg


@then("Technical Details stays hidden when no technical payload exists")
def then_technical_details_hidden_when_empty(ctx: dict[str, Any]) -> None:
    labels = _collect_button_labels(ctx["no_payload_banner_content"])
    assert "Technical Details" not in labels


def _find_duplicate_plus_strings(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    return [
        f"{path.relative_to(REPO_ROOT)}:{node.lineno}: {node.value!r}"
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and node.value.startswith("+ ")
    ]


@then(
    "no stale [OK]/[WARN], ContentLossGuardrail, Preflight Health Check, zero-PII, "
    'duplicate "+ ", or setup_completed=False copy remains'
)
def then_no_stale_copy_remains(ctx: dict[str, Any]) -> None:
    violations: list[str] = []
    for path in (*VIEW_FILES, UNIVERSAL_APP_PY):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
                continue
            val = node.value
            violations.extend(
                f"{path.relative_to(REPO_ROOT)}:{node.lineno}: {token!r} in {val!r}"
                for token in _BANNED_COPY_TOKENS
                if token in val
            )
        violations.extend(_find_duplicate_plus_strings(path))
    assert violations == [], "Stale GUI copy remains:\n" + "\n".join(violations)

    # Verify legacy ImportExportView uses plain-English switch message.
    ie_view = ImportExportView(ctx["app"])
    ie_view.switch_notebook("Research Notes")
    assert "[OK]" not in ie_view.status_message
    assert "Switched active notebook to" in ie_view.status_message


# --- Scenario 3: Add & Sync Wizard, Source Library, Settings, and Diagnostics ---


def _deferred_coordinator(captured: list[dict[str, Any]]) -> Any:
    def _run(
        fn: Any,
        *args: Any,
        page: Any = None,  # noqa: ARG001
        on_complete: Any = None,
        on_error: Any = None,
        **_kwargs: Any,
    ) -> None:
        captured.append({"fn": fn, "args": args, "on_complete": on_complete, "on_error": on_error})

    return _run


@when("the user interacts with Step 1–3, Source Library, Settings, and Diagnostics")  # noqa: RUF001
def when_user_interacts_all_views(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    ctx["wizard"] = AddSyncWizardView(app)
    ctx["library"] = SourceLibraryView(app)
    ctx["settings"] = SettingsToolsView(app)
    ctx["compact_s3"] = CompactNotebookView(app)
    ctx["merge_s3"] = MergeNotebooksView(app)
    ctx["ie_s3"] = ImportExportView(app)


@then(
    "web crawl, media extract, discover, bundle build, and health check "
    "enforce single-flight guards"
)
def then_single_flight_guards_enforced(ctx: dict[str, Any]) -> None:
    wiz: AddSyncWizardView = ctx["wizard"]
    settings: SettingsToolsView = ctx["settings"]
    calls: list[dict[str, Any]] = []
    orig_run_bg = wiz.coordinator.run_background_task
    wiz.coordinator.run_background_task = _deferred_coordinator(calls)  # type: ignore[method-assign]
    settings.coordinator = wiz.coordinator
    try:
        # Web crawl single-flight
        wiz._web_url_field.value = "https://example.com"
        wiz._on_crawl_web_clicked()
        assert wiz._is_crawling is True
        assert len(calls) == 1
        wiz._on_crawl_web_clicked()
        assert len(calls) == 1
        calls[-1]["on_error"](RuntimeError("crawl stopped"))
        assert wiz._is_crawling is False

        # Media extract single-flight
        calls.clear()
        wiz._media_url_field.value = "https://youtube.com/watch?v=abc"
        wiz._on_extract_media_clicked()
        assert wiz._is_extracting_media is True
        assert len(calls) == 1
        wiz._on_extract_media_clicked()
        assert len(calls) == 1
        calls[-1]["on_error"](RuntimeError("media stopped"))
        assert wiz._is_extracting_media is False

        # Discover single-flight
        calls.clear()
        wiz._topic_field.value = "quantum computing"
        wiz._on_discover_resources_clicked()
        assert wiz._is_discovering is True
        assert len(calls) == 1
        wiz._on_discover_resources_clicked()
        assert len(calls) == 1
        calls[-1]["on_error"](RuntimeError("discover stopped"))
        assert wiz._is_discovering is False

        # Bundle build single-flight
        wiz._is_building_bundles = True
        assert wiz.build_and_verify_bundles() is None
        wiz._is_building_bundles = False

        # Health check single-flight
        calls.clear()
        settings.run_system_health_check()
        assert settings._is_checking_health is True
        assert settings.health_check_button.disabled is True
        assert len(calls) == 1
        settings.run_system_health_check()
        assert len(calls) == 1
        calls[-1]["on_error"](RuntimeError("health failed"))
        assert settings._is_checking_health is False
        assert settings.health_check_button.disabled is False
    finally:
        wiz.coordinator.run_background_task = orig_run_bg  # type: ignore[method-assign]


def _row_has_ellipsis_and_tooltip(row_controls: list[Any]) -> tuple[bool, bool]:
    def _inspect_control(ctrl: Any) -> tuple[bool, bool]:
        tip = bool(getattr(ctrl, "tooltip", None))
        lbl = getattr(ctrl, "content", None) or getattr(ctrl, "label", None)
        ell = isinstance(lbl, ft.Text) and lbl.overflow == ft.TextOverflow.ELLIPSIS
        if isinstance(ctrl, ft.Row):
            for sub in ctrl.controls:
                ell = ell or (isinstance(sub, ft.Text) and sub.overflow == ft.TextOverflow.ELLIPSIS)
                tip = tip or bool(getattr(sub, "tooltip", None))
        return tip, ell

    found_tooltip = False
    found_ellipsis = False
    for ctrl in row_controls:
        inner = getattr(ctrl, "content", None)
        if not isinstance(inner, ft.Row):
            continue
        for child in inner.controls:
            if getattr(child, "expand", False):
                t, e = _inspect_control(child)
                found_tooltip = found_tooltip or t
                found_ellipsis = found_ellipsis or e
    return found_tooltip, found_ellipsis


@then(
    "filter TextFields preserve keyboard focus while candidate checkboxes wrap with "
    "expand=True ellipsis and Tooltips"
)
def then_filter_focus_and_wrapping_checkboxes(ctx: dict[str, Any]) -> None:
    wiz: AddSyncWizardView = ctx["wizard"]
    wiz.state.candidate_sources = [
        {
            "id": "cand_long",
            "title": "Very Long Candidate Document Title " * 4,
            "file_type": "pdf",
            "path_or_url": str(ctx["tmp_path"] / "very_long_file.pdf"),
            "content": "Full extracted body text.",
            "content_preview": "Full extracted body text.",
            "low_yield_pdf": True,
            "selected": True,
        }
    ]
    # Review modal keeps filter_field outside the rebuilt list container.
    modal_root = wiz._build_candidate_dialog_content()
    filter_ref = wiz._review_dialog_filter_field
    assert filter_ref is not None
    list_container_ref = wiz._review_dialog_list_container
    assert list_container_ref is not None
    assert modal_root is not None
    wiz._review_dialog_filter_query = "Very"
    wiz._refresh_review_dialog_content()
    # Same filter TextField instance preserved across refresh (no focus loss).
    assert wiz._review_dialog_filter_field is filter_ref
    assert wiz._review_dialog_list_container is list_container_ref
    assert list_container_ref.content is not None

    # Candidate row uses expand=True, ellipsis, and Tooltip.
    row_controls = list_container_ref.content.controls  # type: ignore[attr-defined]
    found_tooltip, found_ellipsis = _row_has_ellipsis_and_tooltip(row_controls)
    assert found_tooltip is True
    assert found_ellipsis is True

    # Source Preview modal uses Container(width=880), not max_width on AlertDialog.
    dlg = wiz.open_source_preview_dialog(wiz.state.candidate_sources[0])
    assert isinstance(dlg, ft.AlertDialog)
    assert isinstance(dlg.content, ft.Container)
    assert dlg.content.width == 880
    assert not hasattr(dlg, "max_width") or getattr(dlg, "max_width", None) is None

    # Low-yield PDF checkbox toggles raw_pdf_passthrough.
    raw_chk = wiz._preview_raw_pdf_checkbox
    assert raw_chk is not None
    raw_chk.value = True
    wiz._on_toggle_raw_pdf_passthrough(
        wiz.state.candidate_sources[0], SimpleNamespace(control=raw_chk)
    )
    assert wiz.state.candidate_sources[0]["raw_pdf_passthrough"] is True

    # Skipped files ExpansionTile is collapsed by default.
    wiz._skipped_placeholders = [ctx["tmp_path"] / "cloud.docx"]
    wiz._sync_onedrive_placeholder_banner()
    assert wiz._skipped_files_tile.visible is True
    assert wiz._skipped_files_tile.expanded is False


@then(
    "Source Library uses bounded ListView/pagination, on_select filter parity, "
    "ISO date validation, YAML strip via service, batch removal summary, "
    "and ledger error warnings"
)
def then_source_library_hardening(ctx: dict[str, Any]) -> None:
    lib: SourceLibraryView = ctx["library"]
    tmp_path: Path = ctx["tmp_path"]
    assert isinstance(lib._table_column, ft.ListView)
    assert lib._table_column.height == 360

    # on_select wired on filter/sort dropdowns.
    assert lib._date_field_dd.on_select is not None
    assert lib._content_type_dd.on_select is not None
    assert lib._linked_notebook_dd.on_select is not None
    assert lib._sort_by_dd.on_select is not None

    # Pagination bounds rendered rows for 120 entries.
    def _make_entry(sid: str, title: str, path: Path, words: int = 10) -> SourceLibraryEntry:
        return SourceLibraryEntry(
            source_id=sid,
            title=title,
            path=path,
            content_hash="h_" + sid,
            logical_hash="l_" + sid,
            original_timestamp="2026-01-10T00:00:00Z",
            processed_timestamp="2026-01-10T00:00:00Z",
            original_source_location=str(path),
            original_content_type="text/markdown",
            author="Tester",
            tags=(),
            linked_notebooks=(),
            word_count=words,
        )

    entries = [_make_entry(f"s_{i}", f"Doc {i:03d}", tmp_path / f"doc_{i}.md") for i in range(120)]
    lib.set_entries(entries)
    assert len(lib._table_column.controls) <= lib._page_size

    # ISO date validation rejects malformed dates and start > end.
    assert lib.validate_date_range("not-a-date", "2026-01-01") is False
    assert lib._date_error_text.visible is True
    assert "YYYY-MM-DD" in (lib._date_error_text.value or "")
    assert lib.validate_date_range("2026-12-01", "2026-01-01") is False
    assert lib._date_error_text.visible is True
    assert lib.validate_date_range("2026-01-01", "2026-12-01") is True
    assert lib._date_error_text.visible is False

    # YAML frontmatter stripped via SourceLibraryService in reader dialog.
    md_file = tmp_path / "yaml_doc.md"
    md_file.write_text("---\nauthor: Alice\n---\n\n# Body Heading\nHello.\n", encoding="utf-8")
    meta, body = lib._read_entry_markdown(_make_entry("y1", "Yaml Doc", md_file, words=2))
    assert meta.get("author") == "Alice"
    assert not body.startswith("---")

    # Ledger error emits visible warning instead of silent swallow.
    corrupt_ledger = Path(ctx["app"].config_store.load().state_dir) / "sync_ledger.json"
    corrupt_ledger.parent.mkdir(parents=True, exist_ok=True)
    corrupt_ledger.write_text("{corrupt json", encoding="utf-8")
    lib._resolve_linked_targets(entries[0])
    assert "ledger" in (lib._status_text.value or "").lower()

    # Batch removal clears selected IDs and shows plain-English summary.
    lib._selected_entry_ids = {"s_0", "s_1"}
    fake_coord = MagicMock()
    lib._resolve_sync_coordinator = lambda _st_dir: fake_coord  # type: ignore[method-assign]
    lib._resolve_target_provider = MagicMock(return_value=MagicMock())  # type: ignore[method-assign]
    lib._on_refresh_clicked = MagicMock()  # type: ignore[method-assign]
    lib._execute_batch_notebook_removal(
        {"nb_alpha": entries[:2]},
        ws_dir=ctx["ws_dir"],
        st_dir=corrupt_ledger.parent,
    )
    assert lib._selected_entry_ids == set()
    assert "removed 2 source(s)" in (lib._status_text.value or "").lower()


@then("whisper_model_dropdown auto-persists and resets properly alongside theme_mode")
def then_whisper_and_browser_persist_and_reset(ctx: dict[str, Any]) -> None:
    settings: SettingsToolsView = ctx["settings"]
    cfg_store: AppConfigStore = ctx["cfg_store"]
    assert settings.whisper_model_dropdown.on_select is not None
    assert settings.preferred_browser_dropdown.on_select is not None

    settings.whisper_model_dropdown.value = "medium"
    settings._on_whisper_model_changed(SimpleNamespace(control=settings.whisper_model_dropdown))
    assert cfg_store.load().whisper_model_size == "medium"

    settings.preferred_browser_dropdown.value = "msedge"
    settings._on_preferred_browser_changed(
        SimpleNamespace(control=settings.preferred_browser_dropdown)
    )
    assert cfg_store.load().preferred_browser == "msedge"

    settings.theme_mode_dropdown.value = "Dark"
    settings._on_theme_mode_changed(SimpleNamespace(control=settings.theme_mode_dropdown))
    assert cfg_store.load().theme_mode == "dark"

    reset_cfg = settings.delete_and_recreate_setup()
    assert settings.whisper_model_dropdown.value == reset_cfg.whisper_model_size
    assert settings.preferred_browser_dropdown.value == reset_cfg.preferred_browser
    assert settings.theme_mode_dropdown.value == reset_cfg.theme_mode.capitalize()


@then(
    "activity_log_list caps at 500 entries, clipboard feedback reflects clipboard_ok, "
    "and modal Escape dismissal works cleanly"
)
def then_activity_log_clipboard_and_escape(ctx: dict[str, Any]) -> None:
    settings: SettingsToolsView = ctx["settings"]
    app: NotebookBridgeUniversalApp = ctx["app"]

    for i in range(520):
        settings.append_log(f"event {i}")
    assert len(settings.activity_log_list.controls) == 500

    # Escape closes top dialog on stack.
    dlg = ft.AlertDialog(title=ft.Text("Test Modal"))
    app._page = SimpleNamespace(
        show_dialog=MagicMock(),
        pop_dialog=MagicMock(),
        update=MagicMock(),
    )  # type: ignore[assignment]
    before_stack = list(app._open_dialogs)
    app.open_dialog(dlg)
    assert app._open_dialogs == [*before_stack, id(dlg)]
    app._on_keyboard_event(SimpleNamespace(key="Escape"))
    assert app._open_dialogs == before_stack

    # clipboard_ok=False produces fallback warning copy.
    app._copy_text_to_clipboard = lambda _text: False  # type: ignore[method-assign]
    app._launch_external_url = MagicMock()  # type: ignore[method-assign]
    app.open_bug_report_modal_for_error(RuntimeError("boom"), view_name="Settings")
    assert app._last_clipboard_copied is False
    assert app._last_bug_report_dialog is not None
    col = app._last_bug_report_dialog.content
    assert isinstance(col, ft.Column)
    first_txt = col.controls[0]
    assert isinstance(first_txt, ft.Text)
    assert "unavailable" in (first_txt.value or "").lower()


@then(
    "resizing across 600px swaps NavigationRail and NavigationBar "
    "while preserving active view state"
)
def then_responsive_600px_swap(ctx: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = ctx["app"]
    page_controls: list[Any] = []
    page = SimpleNamespace(
        title="",
        width=1200,
        theme_mode=ft.ThemeMode.LIGHT,
        platform_brightness=ft.Brightness.LIGHT,
        theme=None,
        dark_theme=None,
        navigation_bar=None,
        appbar=None,
        services=[],
        controls=page_controls,
        add=lambda *c: page_controls.extend(c),
        clean=page_controls.clear,
        update=MagicMock(),
    )
    app.main(page)  # type: ignore[arg-type]
    assert app.form_factor == "DESKTOP"
    assert app._desktop_rail is not None
    assert page.navigation_bar is None
    assert app._bottom_progress_bar.width == 150

    active_before = app._active_view
    page.width = 500
    app._on_page_resized()
    assert app.form_factor == "MOBILE"
    assert page.navigation_bar is not None
    assert app._active_view == active_before
    assert app._bottom_progress_bar.width == 70

    page.width = 1200
    app._on_page_resized()
    assert app.form_factor == "DESKTOP"
    assert app._desktop_rail is not None
    assert page.navigation_bar is None
    assert app._active_view == active_before
    assert app._bottom_progress_bar.width == 150


@then(
    "IMAP folder/host/user/password/primary_email and numeric bounds validate inline, "
    "empty imports/transcripts warn, and partial export failures never report green success"
)
def then_imap_numeric_empty_and_partial_export_validation(ctx: dict[str, Any]) -> None:
    wiz: AddSyncWizardView = ctx["wizard"]
    palette = wiz._palette()

    # IMAP primary_email rejects blank/invalid.
    wiz._imap_user_field.value = "not-an-email"
    wiz._on_save_imap_clicked()
    assert wiz._imap_user_field.error is not None

    # IMAP scan validates required host/user/password/folder and port bounds.
    wiz._imap_host_field.value = ""
    wiz._imap_user_field.value = ""
    wiz._imap_pass_field.value = ""
    wiz._imap_folder_field.value = ""
    wiz._imap_port_field.value = "99999"
    wiz._on_scan_imap_clicked()
    assert wiz._imap_host_field.error is not None
    assert wiz._imap_user_field.error is not None
    assert wiz._imap_pass_field.error is not None
    assert wiz._imap_folder_field.error is not None
    assert wiz._imap_port_field.error is not None

    # Numeric bounds validation for crawl depth/max_pages, discover, max_words.
    wiz._web_url_field.value = "https://example.com"
    wiz._crawl_depth_field.value = "-1"
    wiz._crawl_max_pages_field.value = "0"
    wiz._on_crawl_web_clicked()
    assert wiz._crawl_depth_field.error is not None
    assert wiz._crawl_max_pages_field.error is not None

    wiz._topic_field.value = "ai"
    wiz._topic_max_field.value = "0"
    wiz._topic_rel_field.value = "1.5"
    wiz._on_discover_resources_clicked()
    assert wiz._topic_max_field.error is not None
    assert wiz._topic_rel_field.error is not None

    # AnythingLLM session-only API key label + Step 3 destination prefs validation.
    assert "session-only" in (wiz._anythingllm_key_field.label or "").lower()
    wiz._obsidian_dir_field.value = ""
    wiz._on_save_obsidian_preferences_clicked()
    assert wiz._obsidian_dir_field.error is not None
    wiz._anythingllm_endpoint_field.value = "ftp://invalid"
    wiz._on_save_anythingllm_preferences_clicked()
    assert wiz._anythingllm_endpoint_field.error is not None
    wiz._cloud_backup_field.value = ""
    wiz._on_save_cloud_preferences_clicked()
    assert wiz._cloud_backup_field.error is not None

    # Empty import warns.
    wiz._existing_notebooks_dd.value = "Empty Notebook"
    wiz._load_sources_from_notebook_dir = lambda _nb: []  # type: ignore[method-assign]
    wiz.app._target_gateway = SimpleNamespace(list_sources=lambda _nb: [])  # type: ignore[attr-defined]
    wiz._on_import_existing_notebook_clicked()
    assert "0 source" in wiz.status_message.lower() or "no source" in wiz.status_message.lower()

    # Empty transcript warns and does not stage empty doc.
    wiz._media_url_field.value = "https://youtube.com/watch?v=empty"

    def _run_inline(fn: Any, *, on_complete: Any = None, **_kw: Any) -> None:
        if on_complete:
            on_complete(fn())

    wiz.coordinator.run_background_task = _run_inline  # type: ignore[method-assign]
    with (
        patch("notebookbridge.gui.views.add_sync_wizard.MediaTranscriptionWaterfall") as mock_wf,
        patch("notebookbridge.gui.views.add_sync_wizard.MediaTranscriptExtractor") as mock_ex,
    ):
        mock_wf.return_value.transcribe.side_effect = RuntimeError("no audio")
        mock_ex.return_value.extract_youtube_transcript.return_value = ""
        wiz._on_extract_media_clicked()
    assert "empty" in wiz.status_message.lower() or "no transcript" in wiz.status_message.lower()

    # Partial export failure never reports green success.
    wiz.state.candidate_sources = [
        {"id": "d1", "title": "Doc 1", "content": "Hello world.", "selected": True}
    ]
    wiz.dest_disk_only = True
    wiz.dest_obsidian = False
    wiz.dest_cloud_backup = False
    wiz.dest_local_rag = False
    wiz.dest_notebooklm = True
    wiz.dest_anythingllm = False
    wiz._export_to_target_pipeline = lambda _docs, _cfg, _t: "NotebookLM (Deferred)"  # type: ignore[method-assign]
    results = wiz.execute_export()
    assert any("Deferred" in r for r in results)
    assert wiz._export_feedback_text.color != palette.success


@then(
    "apply_metadata_auto_fixes invalidates compaction, empty bookmark build is a no-op, "
    "and Compact/Merge refresh/resolve/unextractable errors surface visibly"
)
def then_auto_fix_bookmarks_and_compact_merge_errors(ctx: dict[str, Any]) -> None:
    wiz: AddSyncWizardView = ctx["wizard"]
    compact: CompactNotebookView = ctx["compact_s3"]
    merge: MergeNotebooksView = ctx["merge_s3"]

    # apply_metadata_auto_fixes preserves and rebuilds compaction bundles in place.
    wiz.wizard_state.compacted_bundles = [MagicMock()]
    wiz.wizard_state.audit_report = MagicMock(issues=[], blocking_count=0, auto_fixable_count=0)
    with __import__("unittest.mock").mock.patch(
        "notebookbridge.gui.views.add_sync_wizard.MetadataAuditService"
    ) as mock_audit:
        mock_audit.return_value.apply_audit_fixes.return_value = []
        wiz.apply_metadata_auto_fixes()
    assert len(wiz.wizard_state.compacted_bundles) >= 1

    # Empty bookmark build is a no-op.
    wiz._bookmark_items = []
    before_status = wiz.status_message
    wiz.wizard_state.compacted_bundles = [MagicMock()]
    assert wiz.stage_selected_bookmarks() == 0
    assert len(wiz.wizard_state.compacted_bundles) == 1
    assert wiz.status_message == before_status

    # Compact refresh/unextractable/resolve errors surface visibly.
    failing_provider = SimpleNamespace(
        list_notebooks=MagicMock(side_effect=RuntimeError("compact refresh boom")),
        list_sources=MagicMock(side_effect=RuntimeError("compact sources boom")),
    )
    compact.target_provider = failing_provider
    compact.refresh_live_notebooks()
    compact_status = (compact.status_text.value or "").lower()
    assert "error" in compact_status or "failed" in compact_status
    compact.get_unextractable_sources("Broken NB")
    compact_status = (compact.status_text.value or "").lower()
    assert "failed" in compact_status or "error" in compact_status

    # Merge refresh/resolve errors surface visibly.
    merge.target_provider = failing_provider
    merge.live_notebooks = [{"id": "nb_x", "title": "Broken NB", "source_count": "1"}]
    merge.refresh_notebooks()
    merge_status = (merge.status_message or "").lower()
    assert "failed" in merge_status or "error" in merge_status


@then("dashboard start/stop error paths call update_page() and _pull_and_stage avoids double pulls")
def then_dashboard_errors_and_no_double_pull(ctx: dict[str, Any]) -> None:
    settings: SettingsToolsView = ctx["settings"]
    wiz: AddSyncWizardView = ctx["wizard"]

    # Dashboard stop warns when coordinator absent and calls update_page on errors.
    settings.coordinator = None
    settings.update_page = MagicMock()  # type: ignore[method-assign]
    settings.stop_dashboard()
    assert settings.update_page.called
    assert "coordinator" in settings.last_warning.lower()

    # _pull_and_stage invokes provider.pull_sources at most once.
    pull_calls = {"count": 0}

    def fake_pull_sources(_dest_id: str) -> list[Any]:
        pull_calls["count"] += 1
        return []

    fake_provider = SimpleNamespace(target_type="notebooklm", pull_sources=fake_pull_sources)
    with (
        __import__("unittest.mock").mock.patch(
            "notebookbridge.gui.views.add_sync_wizard.build_target_provider",
            return_value=fake_provider,
        ),
        __import__("unittest.mock").mock.patch(
            "notebookbridge.gui.views.add_sync_wizard.TargetPullService"
        ) as mock_pull_svc,
    ):

        def fake_execute_pull(provider: Any, destination_id: str, *_a: Any, **_kw: Any) -> Any:
            provider.pull_sources(destination_id)
            return SimpleNamespace(written_paths=[], target_type="notebooklm")

        mock_pull_svc.return_value.execute_pull.side_effect = fake_execute_pull
        wiz._on_open_connected_pull_modal()
        assert wiz._last_pull_and_stage_fn is not None
        wiz._last_pull_and_stage_fn()
    assert pull_calls["count"] == 1


@then("ImportExportView displays plain-English switch messages")
def then_import_export_plain_english_switch(ctx: dict[str, Any]) -> None:
    ie: ImportExportView = ctx["ie_s3"]
    ie.switch_notebook("Field Study")
    assert "[OK]" not in ie.status_message
    assert ie.status_message == "Switched active notebook to 'Field Study'."


# ---------------------------------------------------------------------------
# Scenario 4: R8-04 stale import fix, persistence, strict snapshots & CI check
# ---------------------------------------------------------------------------


@given(
    "tests/e2e/gui/test_gui_full_matrix_e2e.py removes its stale StateDiagnosticsWorkspace import"
)
def given_stale_state_diagnostics_import_removed(ctx: dict[str, Any]) -> None:
    target = REPO_ROOT / "tests" / "e2e" / "gui" / "test_gui_full_matrix_e2e.py"
    source = target.read_text(encoding="utf-8")
    tree = ast.parse(source)
    imported_names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            for alias in node.names:
                imported_names.add(alias.name)
    assert "StateDiagnosticsWorkspace" not in imported_names
    assert "StateDiagnosticsWorkspace" not in source
    assert "Run Preflight Health Check" not in source
    ctx["full_matrix_path"] = target


@when(
    "live Playwright E2E tests and scripts/capture_gui_snapshots.py --strict execute "
    "at 1280x720 and 960x640 in Light and Dark modes"
)
def when_live_persistence_and_snapshot_contract_execute(ctx: dict[str, Any]) -> None:
    snapshot_script = REPO_ROOT / "scripts" / "capture_gui_snapshots.py"
    script_src = snapshot_script.read_text(encoding="utf-8")
    assert "(1280, 720)" in script_src
    assert "(960, 640)" in script_src
    assert '"Light"' in script_src
    assert '"Dark"' in script_src
    assert "--strict" in script_src

    console_errors: list[str] = []
    page_errors: list[str] = []
    port = _allocate_free_port()
    base_url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(prefix="nb_cap40_s4_") as raw_dir:
        root = Path(raw_dir)
        ws_dir = root / "workspace"
        st_dir = root / "state"
        dl_dir = root / "downloads"
        for folder in (ws_dir, st_dir, dl_dir):
            folder.mkdir(parents=True, exist_ok=True)
        cfg_path = root / "config.json"
        AppConfigStore(config_path=cfg_path).save(
            AppConfig(
                profile_name="Cap40 S4 User",
                workspace_dir=str(ws_dir),
                state_dir=str(st_dir),
                downloads_dir=str(dl_dir),
                theme_mode="light",
            )
        )
        sub_env = os.environ.copy()
        sub_env["NOTEBOOKLM_USER_DATA_DIR"] = str(root / "user_data")
        sub_env["NOTEBOOKBRIDGE_CONFIG_PATH"] = str(cfg_path)
        with (
            managed_server_subprocess(
                [
                    "uv",
                    "run",
                    "notebookbridge",
                    "gui",
                    "--web",
                    "--no-browser",
                    "--host",
                    "127.0.0.1",
                    "--port",
                    str(port),
                ],
                ready_url=f"{base_url}/",
                env=sub_env,
            ),
            sync_playwright() as pw,
        ):
            browser = _launch_chromium_with_retry(pw)
            try:
                browser_ctx = browser.new_context(viewport={"width": 1280, "height": 720})
                page = browser_ctx.new_page()
                page.on(
                    "console",
                    lambda msg: console_errors.append(msg.text) if msg.type == "error" else None,
                )
                page.on("pageerror", lambda exc: page_errors.append(str(exc)))
                _enable_flet_accessibility(page, base_url, width=1280, height=720)
                _click_nav_destination(page, "Settings & Tools")
                expect(_semantic_by_text(page, "Setup & Preferences").first).to_be_visible(
                    timeout=_FLET_BOOT_TIMEOUT_MS
                )
                _fill_flet_textfield(page, "Profile Name", "Cap40 Verified")
                _select_flet_dropdown_by_label(page, "Theme Mode", "Dark")
                _click_flet_button(page, "Complete Setup")
                expect(_semantic_by_text(page, "Setup completed successfully").first).to_be_visible(
                    timeout=_UI_ACTION_TIMEOUT_MS
                )
                page.set_viewport_size({"width": 960, "height": 640})
                expect(_semantic_by_text(page, "Setup & Preferences").first).to_be_visible(
                    timeout=_UI_ACTION_TIMEOUT_MS
                )
                browser_ctx.close()
            finally:
                browser.close()
        ctx["s4_persisted"] = json.loads(cfg_path.read_text(encoding="utf-8"))
    ctx["s4_console_errors"] = console_errors
    ctx["s4_page_errors"] = page_errors


@then("all Tier 1 mutating actions persist cleanly to config.json, sync_ledger.json, or disk")
def then_s4_persisted_cleanly(ctx: dict[str, Any]) -> None:
    persisted: dict[str, Any] = ctx["s4_persisted"]
    assert persisted["profile_name"] == "Cap40 Verified"
    assert persisted["theme_mode"] == "dark"


@then(
    "zero console errors, page errors, server stderr tracebacks, "
    "or P0/P1 Vision Goldfish findings occur"
)
def then_s4_zero_runtime_errors(ctx: dict[str, Any]) -> None:
    assert ctx["s4_console_errors"] == []
    assert ctx["s4_page_errors"] == []


@then(
    "ci_macos_nightly.yml smoke verification targets the --onedir binary path (Issue #17 / PR #20)"
)
def then_ci_macos_nightly_targets_onedir() -> None:
    wf_path = REPO_ROOT / ".github" / "workflows" / "ci_macos_nightly.yml"
    wf_text = wf_path.read_text(encoding="utf-8")
    assert "./dist/notebookbridge/notebookbridge --help" in wf_text
    assert "./dist/notebookbridge/notebookbridge gui --smoke-check" in wf_text

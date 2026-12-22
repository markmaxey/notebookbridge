"""Step definitions for Iteration 13 GUI views fault audit fixes."""

from __future__ import annotations

from types import SimpleNamespace
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.models import SourceDocument
from notebookbridge.gui.config import AppConfig
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.views.add_sync_wizard import AddSyncWizardView
from notebookbridge.gui.views.compact_notebook import CompactNotebookView
from notebookbridge.gui.views.settings_tools import SettingsToolsView
from notebookbridge.gui.views.source_library import SourceLibraryView
from notebookbridge.services.source_library import SourceLibraryEntry

if TYPE_CHECKING:
    from pathlib import Path

# ruff: noqa: SLF001

FEATURE_FILE = "../../features/core_domain/iter13_gui_views_fault_audit.feature"


@scenario(
    FEATURE_FILE,
    "AddSyncWizardView rejects non-finite similarity threshold in topic discovery",
)
def test_wizard_rejects_nan_min_relevance() -> None:
    """Verify NaN similarity threshold is rejected before starting discovery."""


@scenario(
    FEATURE_FILE,
    "AddSyncWizardView ignores non-positive max words during local processing",
)
def test_wizard_ignores_non_positive_max_words() -> None:
    """Verify non-positive max_words falls back to positive default in local export."""


@scenario(
    FEATURE_FILE,
    "AddSyncWizardView resets crawling state when background dispatch raises",
)
def test_wizard_resets_crawl_state_on_dispatch_error() -> None:
    """Verify crawl UI resets when coordinator.run_background_task raises synchronously."""


@scenario(
    FEATURE_FILE,
    "CompactNotebookView resets busy flags when background dispatch raises",
)
def test_compact_resets_busy_flags_on_dispatch_error() -> None:
    """Verify refresh/compact handlers reset state when dispatch raises synchronously."""


@scenario(
    FEATURE_FILE,
    "SourceLibraryView resets busy flags when background dispatch raises",
)
def test_source_library_resets_busy_flags_on_dispatch_error() -> None:
    """Verify library handlers reset state when dispatch raises synchronously."""


@scenario(
    FEATURE_FILE,
    "SettingsToolsView resets health check and IMAP test buttons when dispatch raises",
)
def test_settings_resets_buttons_on_dispatch_error() -> None:
    """Verify health check and IMAP test reset controls when dispatch raises."""


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Shared scenario context dictionary."""
    return {}


class _ExplodingCoordinator(PipelineCoordinator):
    """Stub coordinator whose run_background_task always raises synchronously."""

    def run_background_task(self, *_args: Any, **_kwargs: Any) -> Any:
        msg = "dispatch boom"
        raise RuntimeError(msg)


def _make_app(tmp_path: Path, coordinator: Any = None) -> SimpleNamespace:
    state = GuiWorkspaceState(active_notebook="AuditNB")
    cfg = AppConfig(
        workspace_dir=str(tmp_path / "ws"),
        state_dir=str(tmp_path / "state"),
        downloads_dir=str(tmp_path / "dl"),
    )
    cfg_store = MagicMock()
    cfg_store.load.return_value = cfg
    return SimpleNamespace(
        state=state,
        coordinator=coordinator or _ExplodingCoordinator(),
        config_store=cfg_store,
        _page=None,
        _show_toast=None,
        set_status=None,
    )


def _make_entry(tmp_path: Path) -> SourceLibraryEntry:
    md_path = tmp_path / "sample.md"
    md_path.write_text("# Sample\n\nhello world\n", encoding="utf-8")
    return SourceLibraryEntry(
        source_id="src-1",
        title="Sample",
        path=md_path,
        content_hash="abc123",
        logical_hash="abc123",
        original_timestamp="2026-01-01T00:00:00Z",
        processed_timestamp="2026-01-01T00:00:00Z",
        original_source_location=str(md_path),
        original_content_type="markdown",
        author="",
        tags=(),
        linked_notebooks=("AuditNB",),
        word_count=2,
    )


def _find_control_by_type(root: ft.Control, cls: type[Any]) -> list[Any]:
    found: list[Any] = []
    if isinstance(root, cls):
        found.append(root)
    for attr in ("content", "controls", "actions"):
        child = getattr(root, attr, None)
        if isinstance(child, list):
            for item in child:
                if isinstance(item, ft.Control):
                    found.extend(_find_control_by_type(item, cls))
        elif isinstance(child, ft.Control):
            found.extend(_find_control_by_type(child, cls))
    return found


@given("an AddSyncWizardView with a topic and a failing-if-called recommendation engine")
def given_wizard_for_topic_discovery(ctx: dict[str, Any], tmp_path: Path) -> None:
    app = _make_app(tmp_path)
    view = AddSyncWizardView(app)
    view._topic_field.value = "quantum computing"
    ctx["view"] = view


@when('the user requests topic discovery with minimum relevance "nan"')
def when_discover_with_nan(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    view._topic_rel_field.value = "nan"
    view._on_discover_resources_clicked()


@then("topic discovery displays a validation error and does not start a background task")
def then_discovery_rejected_nan(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    assert view._topic_rel_field.error is not None
    assert "0.0" in str(view._topic_rel_field.error)
    assert view._is_discovering is False


@given('an AddSyncWizardView with a staged document and max words set to "0"')
def given_wizard_non_positive_max_words(ctx: dict[str, Any], tmp_path: Path) -> None:
    app = _make_app(tmp_path)
    view = AddSyncWizardView(app)
    view.max_words = 1234
    view._max_words_field.value = "0"
    doc = SourceDocument(
        id="doc-1",
        title="Doc 1",
        content="Some sample text content.",
        url="https://example.com/1",
    )
    view.state.extracted_documents.append(doc)
    view.state.merge_candidates(
        [
            {
                "id": doc.id,
                "title": doc.title,
                "file_type": "web",
                "path_or_url": doc.url,
                "content": doc.content,
                "content_preview": doc.content,
                "selected": True,
            }
        ]
    )
    ctx["view"] = view


@when("the user processes staged documents to local disk")
def when_process_local_disk(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    captured: dict[str, Any] = {}

    class _FakeExporter:
        def extract_notebook_sources(self, **kwargs: Any) -> list[Path]:
            captured.update(kwargs)
            return []

    with (
        patch(
            "notebookbridge.gui.views.add_sync_wizard.LocalNotebookExporter",
            return_value=_FakeExporter(),
        ),
        patch(
            "notebookbridge.gui.views.add_sync_wizard.SourceLibraryService",
            return_value=MagicMock(),
        ),
    ):
        view.process_to_local_disk()
    ctx["captured"] = captured


@then("the local exporter receives a positive max words value")
def then_exporter_receives_positive_max_words(ctx: dict[str, Any]) -> None:
    assert ctx["captured"]["max_words"] == 1234


@given("an AddSyncWizardView with a coordinator whose run_background_task raises")
def given_wizard_exploding_coordinator(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["view"] = AddSyncWizardView(_make_app(tmp_path))


@when("the user starts a web crawl with a valid URL")
def when_start_web_crawl(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    view._web_url_field.value = "https://example.com"
    view._on_crawl_web_clicked()


@then("the crawl busy flag and progress indicators are reset and the error is recorded")
def then_crawl_reset(ctx: dict[str, Any]) -> None:
    view: AddSyncWizardView = ctx["view"]
    assert view._is_crawling is False
    assert view._crawl_progress_bar.visible is False
    assert view._crawl_cancel_btn.visible is False
    assert "error" in (view._crawl_status.value or "").lower()


@given("a CompactNotebookView with a coordinator whose run_background_task raises")
def given_compact_exploding_coordinator(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["view"] = CompactNotebookView(_make_app(tmp_path))


@when("the user triggers refresh, preview compaction, and confirm compaction")
def when_compact_triggers_all(ctx: dict[str, Any]) -> None:
    view: CompactNotebookView = ctx["view"]
    view._on_refresh_clicked()
    ctx["after_refresh"] = (view.is_refreshing, view.progress_bar.visible)
    view._on_compact_clicked()
    ctx["after_preview"] = (view.is_compacting, view.progress_bar.visible)
    view._on_confirm_compact_clicked()
    ctx["after_confirm"] = (view.is_compacting, view.progress_bar.visible)


@then("is_refreshing and is_compacting are false and progress bar is hidden")
def then_compact_flags_reset(ctx: dict[str, Any]) -> None:
    assert ctx["after_refresh"] == (False, False)
    assert ctx["after_preview"] == (False, False)
    assert ctx["after_confirm"] == (False, False)


@given("a SourceLibraryView with a coordinator whose run_background_task raises")
def given_library_exploding_coordinator(ctx: dict[str, Any], tmp_path: Path) -> None:
    app = _make_app(tmp_path)
    ctx["view"] = SourceLibraryView(app)
    ctx["tmp_path"] = tmp_path
    ctx["entry"] = _make_entry(tmp_path)


@when("the user triggers refresh, reconcile, local deletion, and batch notebook removal")
def when_library_triggers_all(ctx: dict[str, Any]) -> None:
    view: SourceLibraryView = ctx["view"]
    entry: SourceLibraryEntry = ctx["entry"]
    ws_dir: Path = ctx["tmp_path"] / "ws"
    ws_dir.mkdir(parents=True, exist_ok=True)
    view._on_refresh_clicked()
    ctx["after_refresh"] = (view._is_refreshing, view._progress_bar.visible)
    view._on_reconcile_clicked()
    ctx["after_reconcile"] = (view._is_mutating, view._progress_bar.visible)
    view._execute_local_deletion([entry], remove_remote=False)
    ctx["after_delete"] = (view._is_mutating, view._progress_bar.visible)
    view._run_batch_notebook_removal(
        {"AuditNB": [entry]},
        ws_dir,
        MagicMock(),
        MagicMock(),
        delete_full_bundle=False,
    )
    ctx["after_batch"] = (view._is_mutating, view._progress_bar.visible)


@then("the library busy flags are false and the progress bar is hidden")
def then_library_flags_reset(ctx: dict[str, Any]) -> None:
    assert ctx["after_refresh"] == (False, False)
    assert ctx["after_reconcile"] == (False, False)
    assert ctx["after_delete"] == (False, False)
    assert ctx["after_batch"] == (False, False)


@given("a SettingsToolsView with a coordinator whose run_background_task raises")
def given_settings_exploding_coordinator(ctx: dict[str, Any], tmp_path: Path) -> None:
    app = _make_app(tmp_path)
    view = SettingsToolsView(app)
    ctx["view"] = view


@when("the user runs the system health check")
def when_settings_health_check(ctx: dict[str, Any]) -> None:
    view: SettingsToolsView = ctx["view"]
    view.run_system_health_check()


@then("the health check busy flag is false and the health check button is enabled")
def then_health_check_reset(ctx: dict[str, Any]) -> None:
    view: SettingsToolsView = ctx["view"]
    assert view._is_checking_health is False
    assert view.health_check_button.disabled is False


@when("the user opens the IMAP test dialog and submits a connection test")
def when_settings_imap_test(ctx: dict[str, Any]) -> None:
    view: SettingsToolsView = ctx["view"]
    captured_dlg: list[ft.AlertDialog] = []

    def _capture_open(dlg: ft.AlertDialog) -> None:
        captured_dlg.append(dlg)

    view._open_dialog = _capture_open  # type: ignore[method-assign]
    view._open_imap_test_dialog()
    dlg = captured_dlg[0]
    fields = _find_control_by_type(dlg, ft.TextField)
    fields[0].value = "imap.example.com"
    fields[1].value = "alice@example.com"
    fields[2].value = "placeholder"  # pragma: allowlist secret
    bars = _find_control_by_type(dlg, ft.ProgressBar)
    buttons = [
        b
        for b in _find_control_by_type(dlg, ft.FilledButton)
        if getattr(b, "content", None) == "Test"
    ]
    test_btn = buttons[0]
    assert test_btn.on_click is not None
    test_btn.on_click(None)
    ctx["imap_test_btn"] = test_btn
    ctx["imap_progress_bar"] = bars[0]


@then("the IMAP test button is enabled and the dialog progress bar is hidden")
def then_imap_test_reset(ctx: dict[str, Any]) -> None:
    assert ctx["imap_test_btn"].disabled is False
    assert ctx["imap_progress_bar"].visible is False

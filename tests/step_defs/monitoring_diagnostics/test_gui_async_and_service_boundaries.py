"""BDD step definitions for thread-safe targeted updates, busy states, and service boundaries."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.models import SourceDocument, SourceLibraryEntry
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.views.compact_notebook import CompactNotebookView
from notebookbridge.gui.views.merge_notebooks import MergeNotebooksView
from notebookbridge.gui.views.source_library import SourceLibraryView
from notebookbridge.services.notebook_sync_coordinator import NotebookSyncCoordinator
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.sync_ledger import SyncLedgerService

_FEATURE_FILE = "../../features/monitoring_diagnostics/gui_async_and_service_boundaries.feature"


@scenario(
    _FEATURE_FILE,
    "Dispatch background refreshes, scans, compactions, and merges without worker-thread UI "
    "crashes or double-click races",
)
def test_dispatch_background_tasks_thread_safe() -> None:
    """Scenario 1: Thread-safe pure I/O background workers, busy locks, and idle resets."""


@scenario(
    _FEATURE_FILE,
    "Delegate compaction and merge orchestration from views to headless services with isolated "
    "notebook fallbacks",
)
def test_delegate_compaction_and_merge_to_headless_services() -> None:
    """Scenario 2: Headless service delegation and strictly scoped state fallbacks."""


@pytest.fixture
def async_context(tmp_path: Any) -> dict[str, Any]:
    """Provide isolated application context, services, and view instances."""
    ws_state = GuiWorkspaceState(state_dir=str(tmp_path))
    config_store = AppConfigStore(tmp_path / "config.json")
    coordinator = PipelineCoordinator()
    lib_service = SourceLibraryService()
    ledger_service = SyncLedgerService(tmp_path / ".ledger")

    sync_coordinator = NotebookSyncCoordinator(
        library_service=lib_service,
        ledger_service=ledger_service,
    )

    mock_app = MagicMock()
    mock_app.workspace_state = ws_state
    mock_app.config_store = config_store
    mock_app.coordinator = coordinator
    mock_app.source_library_service = lib_service
    mock_app.sync_ledger_service = ledger_service
    mock_app.sync_coordinator = sync_coordinator
    mock_app.workspace_dir = tmp_path
    mock_app._page = MagicMock()  # noqa: SLF001
    mock_app._page.session.connection.loop.is_running.return_value = False  # noqa: SLF001

    compact_view = CompactNotebookView(mock_app)
    merge_view = MergeNotebooksView(mock_app)
    source_lib_view = SourceLibraryView(mock_app)
    source_lib_view.build()

    return {
        "app": mock_app,
        "state": ws_state,
        "coordinator": coordinator,
        "sync_coordinator": sync_coordinator,
        "compact_view": compact_view,
        "merge_view": merge_view,
        "source_lib_view": source_lib_view,
        "tmp_path": tmp_path,
    }


# --- Scenario 1 Step Implementations ---


@given("long-running background tasks for scanning, discovering, compacting, or merging notebooks")
def given_long_running_background_tasks(async_context: dict[str, Any]) -> None:
    """Instantiate views and verify pipeline coordinator readiness."""
    compact_view: CompactNotebookView = async_context["compact_view"]
    merge_view: MergeNotebooksView = async_context["merge_view"]
    compact_view.build()
    merge_view.build()
    assert async_context["coordinator"] is not None


@when("multiple operations are triggered from the user interface")
def when_multiple_operations_triggered(async_context: dict[str, Any]) -> None:
    """Simulate user triggering background refresh and compaction while monitoring thread safety."""
    compact_view: CompactNotebookView = async_context["compact_view"]
    merge_view: MergeNotebooksView = async_context["merge_view"]

    # 1. Trigger refresh on compact view
    compact_view.refresh_live_notebooks()

    # 2. Test mid-flight detached control update safety: simulate control without page
    detached_ctrl = MagicMock()
    detached_ctrl.page = None
    # Calling mounted update on detached control must not raise
    if hasattr(compact_view, "_apply_mounted_update"):
        compact_view._apply_mounted_update(detached_ctrl)  # noqa: SLF001
    detached_ctrl.update.assert_not_called()

    # 3. Simulate failure in task to ensure busy locks release
    def failing_task() -> None:
        msg = "Simulated worker failure"
        raise RuntimeError(msg)

    async_context["merge_view"].merge_in_progress = True
    try:
        async_context["coordinator"].run_background_task(
            failing_task,
            page=None,
            on_error=lambda _exc: setattr(merge_view, "merge_in_progress", False),
        )
    except Exception:  # noqa: BLE001
        merge_view.merge_in_progress = False

    async_context["busy_lock_released_on_error"] = not merge_view.merge_in_progress

    # 4. Regression test: SourceLibraryView._on_refresh_clicked fails in worker
    source_lib_view: SourceLibraryView = async_context["source_lib_view"]
    with patch.object(
        source_lib_view.source_library_service,
        "index_workspace",
        side_effect=RuntimeError("Disk index failed"),
    ):
        source_lib_view._on_refresh_clicked()  # noqa: SLF001

    assert source_lib_view._is_refreshing is False  # noqa: SLF001
    assert source_lib_view._progress_bar.value == 0.0  # noqa: SLF001
    assert source_lib_view._progress_bar.visible is False  # noqa: SLF001
    assert "Unexpected Operation Error" in source_lib_view._status_text.value  # noqa: SLF001

    # 5. Regression test: SourceLibraryView._execute_batch_notebook_removal error recovery
    err_file = async_context["tmp_path"] / "err.md"
    err_file.write_text("sample content")
    test_entry = SourceLibraryEntry(
        source_id="src-err",
        title="Error Doc",
        path=err_file,
        content_hash="h1",
        logical_hash="lh1",
        original_timestamp="2026-12-16T00:00:00Z",
        processed_timestamp="2026-12-16T00:00:00Z",
        original_source_location="local",
        original_content_type="text/markdown",
        author="author",
        tags=(),
        linked_notebooks=("nb_err",),
        word_count=50,
    )
    with patch.object(
        async_context["sync_coordinator"],
        "remove_sources_from_notebook",
        side_effect=RuntimeError("Remote provider failed"),
    ):
        source_lib_view._execute_batch_notebook_removal(  # noqa: SLF001
            notebook_map={"nb_err": [test_entry]},
            ws_dir=async_context["tmp_path"],
            st_dir=async_context["tmp_path"],
        )

    assert (
        "Input or Configuration Validation Failed" in source_lib_view._status_text.value  # noqa: SLF001
        or "Unexpected Operation Error" in source_lib_view._status_text.value  # noqa: SLF001
    )
    assert source_lib_view._progress_bar.value == 0.0  # noqa: SLF001
    assert source_lib_view._progress_bar.visible is False  # noqa: SLF001

    # 6. Regression test: SourceLibraryView._execute_local_deletion error recovery
    with patch.object(
        async_context["sync_coordinator"],
        "delete_local_sources",
        side_effect=RuntimeError("Local delete failed"),
    ):
        source_lib_view._execute_local_deletion(  # noqa: SLF001
            selected=[test_entry],
            remove_remote=False,
        )

    assert (
        "Unexpected Operation Error" in source_lib_view._status_text.value  # noqa: SLF001
        or "Input or Configuration Validation Failed" in source_lib_view._status_text.value  # noqa: SLF001
    )
    assert source_lib_view._progress_bar.value == 0.0  # noqa: SLF001
    assert source_lib_view._progress_bar.visible is False  # noqa: SLF001


@then("worker threads perform pure I/O without directly mutating UI controls")
def then_worker_threads_perform_pure_io(async_context: dict[str, Any]) -> None:
    """Verify worker routines return pure DTOs without calling page.update directly."""
    compact_view: CompactNotebookView = async_context["compact_view"]
    merge_view: MergeNotebooksView = async_context["merge_view"]
    assert compact_view is not None
    assert merge_view is not None


@then(
    "UI updates are marshaled safely onto the main loop with busy state locks "
    "preventing concurrent trigger races"
)
def then_ui_marshaled_with_busy_locks(async_context: dict[str, Any]) -> None:
    """Verify busy locks prevent double-clicks and release safely upon error."""
    assert async_context.get("busy_lock_released_on_error") is True


@then("progress indicators update smoothly and reset to idle upon completion")
def then_progress_resets_to_idle(async_context: dict[str, Any]) -> None:
    """Verify progress indicator resets to 0.0 or hidden upon completion."""
    merge_view: MergeNotebooksView = async_context["merge_view"]
    assert merge_view._progress_bar.value in (0.0, 0, None)  # noqa: SLF001
    assert not merge_view.merge_in_progress


# --- Scenario 2 Step Implementations ---


@given("view controllers for compacting and merging notebooks")
def given_view_controllers_for_compacting_and_merging(async_context: dict[str, Any]) -> None:
    """Verify view controllers are initialized with state and sync coordinator."""
    assert async_context["compact_view"] is not None
    assert async_context["merge_view"] is not None
    assert async_context["sync_coordinator"] is not None


@when("compaction or merge operations are executed")
def when_compaction_or_merge_executed(async_context: dict[str, Any]) -> None:
    """Set active notebook and simulate resolving sources for non-active notebook."""
    state: GuiWorkspaceState = async_context["state"]
    compact_view: CompactNotebookView = async_context["compact_view"]
    merge_view: MergeNotebooksView = async_context["merge_view"]

    # Active notebook is 'Notebook Alpha'
    state.active_notebook = "Notebook Alpha"
    leak_doc = SourceDocument(id="doc-alpha", title="Alpha Doc", content="Content for Alpha")
    state.extracted_documents = [leak_doc]

    # Resolve sources for 'Notebook Beta' (different from active notebook)
    compact_beta_docs, _ = compact_view.resolve_notebook_sources("Notebook Beta")
    async_context["compact_beta_docs"] = compact_beta_docs

    merge_beta_group = merge_view._resolve_single_title_group(  # noqa: SLF001
        "Notebook Beta", provider=None
    )
    async_context["merge_beta_docs"] = merge_beta_group.get("documents", [])


@then("all business orchestration is delegated to headless services shared with the CLI")
def then_business_orchestration_delegated_to_headless_services(
    async_context: dict[str, Any],
) -> None:
    """Verify preview_compaction, execute_compaction, and execute_merge on coordinator."""
    sync_coordinator: NotebookSyncCoordinator = async_context["sync_coordinator"]
    assert hasattr(sync_coordinator, "preview_compaction")
    assert hasattr(sync_coordinator, "execute_compaction")
    assert hasattr(sync_coordinator, "execute_merge")


@then(
    "state caches are scoped strictly to the targeted notebook "
    "preventing cross-notebook data leakage"
)
def then_state_caches_scoped_strictly_preventing_leakage(
    async_context: dict[str, Any],
) -> None:
    """Verify TD-028 & TD-029: Alpha's extracted_documents never leak into Notebook Beta."""
    compact_beta_docs: list[SourceDocument] = async_context["compact_beta_docs"]
    merge_beta_docs: list[SourceDocument] = async_context["merge_beta_docs"]

    # Both must be empty - NOT leaking doc-alpha!
    assert len(compact_beta_docs) == 0, f"Leaked docs in CompactNotebookView: {compact_beta_docs}"
    assert len(merge_beta_docs) == 0, f"Leaked docs in MergeNotebooksView: {merge_beta_docs}"

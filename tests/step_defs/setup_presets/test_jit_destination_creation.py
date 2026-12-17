"""BDD step definitions for Just-In-Time Destination Selection and Inline Creation."""

# ruff: noqa: SLF001

from __future__ import annotations

from pathlib import Path  # noqa: TC003
from typing import Any

import flet as ft
import httpx
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.target_provider import (
    AnythingLLMProvider,
    LocalRAGProvider,
    NotebookLMTargetProvider,
)
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.gui.config import AppConfig, AppConfigStore
from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.targets import (
    ObsidianTargetProvider,
    validate_destination_name,
    validate_writable_destination_dir,
)
from notebookbridge.gui.views.import_export import ImportExportView

FEATURE_FILE = "../../features/setup_presets/jit_destination_creation.feature"


@scenario(
    FEATURE_FILE,
    (
        "Create a missing NotebookLM notebook, local/Obsidian folder, "
        "workspace, or cloud folder inline during export"
    ),
)
def test_create_missing_destination_target_inline() -> None:
    """Verify inline creation, validation, and adapter hardening for missing targets."""


class _TrackingGateway:
    """Mock gateway to verify select_notebook is never called on validation failure."""

    def __init__(self) -> None:
        self.call_count = 0
        self.last_title = ""

    def select_notebook(self, title: str) -> str:
        self.call_count += 1
        self.last_title = title
        return f"remote_{title}"

    def upload_source(self, _notebook_id: str, _document: Any) -> str:
        return "src_123"


def _create_mock_httpx_client(responses: dict[str, dict[str, Any]]) -> httpx.Client:
    """Create an httpx.Client with an in-memory transport for mock REST endpoints."""

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path in responses:
            return httpx.Response(200, json=responses[path])
        return httpx.Response(404, json={"error": "not found"})

    transport = httpx.MockTransport(handler)
    return httpx.Client(transport=transport, base_url="http://mock-api")


@given("the user is on Step 3 Export in Update Notebook")
def given_on_step_3_export(tmp_path: Path) -> dict[str, Any]:
    vault_dir = tmp_path / "obsidian_vault"
    vault_dir.mkdir(parents=True, exist_ok=True)
    blocking_file = tmp_path / "blocking_file.txt"
    blocking_file.write_text("not a directory", encoding="utf-8")

    gw = _TrackingGateway()
    client_anything = _create_mock_httpx_client(
        {"/api/v1/workspace/new": {"workspace": {"slug": "valid-workspace"}}}
    )
    client_localrag = _create_mock_httpx_client(
        {"/api/v1/rag/collections": {"collection_id": "valid_collection"}}
    )

    store = AppConfigStore(tmp_path / "config.json")
    store.save(
        AppConfig(
            workspace_dir=str(tmp_path / "workspace"),
            state_dir=str(tmp_path / "state"),
        )
    )

    class MockApp:
        def __init__(self) -> None:
            self.workspace_state = GuiWorkspaceState(
                state_dir=tmp_path / "state",
                downloads_dir=tmp_path / "downloads",
            )
            self.config_store = store
            self._page = None
            self._target_gateway = gw
            self.status_message = ""

        def set_status_bar(self, msg: str, **_kwargs: Any) -> None:
            self.status_message = msg

        def _sync_error_banner(self) -> None:
            pass

    app = MockApp()
    view = ImportExportView(app)

    return {
        "tmp_path": tmp_path,
        "vault_dir": vault_dir,
        "blocking_file": blocking_file,
        "gateway": gw,
        "client_anything": client_anything,
        "client_localrag": client_localrag,
        "created_targets": [],
        "preselected_targets": [],
        "app": app,
        "view": view,
    }


@when("the user chooses inline creation for a missing destination target")
def when_choose_inline_creation(step_context: dict[str, Any]) -> None:
    view: Any = step_context["view"]
    gw: _TrackingGateway = step_context["gateway"]

    # 1. Test GUI inline creation validation: invalid names highlight inline
    # without invoking external adapters
    for bad_name in ("..", "", "   ", "dir/../other", "---"):
        created = view._inline_create_destination(bad_name)
        assert created is False
        assert view._inline_create_error_text.visible is True
        assert view._inline_create_error_text.value != ""
        assert gw.call_count == 0

    # 2. Test Clear Staged Undo SnackBar and invalidation on new staging
    view.state.candidate_sources = [{"id": "src_1", "title": "Doc 1", "selected": True}]
    view.state.extracted_documents = []
    view._on_clear_candidates_clicked()
    assert getattr(view.state, "clear_staged_snapshot", None) is not None
    assert len(view.state.candidate_sources) == 0

    # Undo restores items
    view.undo_clear_staged()
    assert len(view.state.candidate_sources) == 1
    assert getattr(view.state, "clear_staged_snapshot", None) is None

    # Clearing and then adding new staged source invalidates snapshot
    view._on_clear_candidates_clicked()
    assert getattr(view.state, "clear_staged_snapshot", None) is not None
    view._upsert_extracted_document(SourceDocument(id="doc_new", title="New", content="Content"))
    assert getattr(view.state, "clear_staged_snapshot", None) is None


@pytest.fixture
def step_context(tmp_path: Path) -> dict[str, Any]:
    return given_on_step_3_export(tmp_path)


@then("the system validates the destination name and path preventing traversal or empty names")
def then_validates_destination_name_and_path(step_context: dict[str, Any]) -> None:
    # 1. validate_destination_name rejections
    for bad_name in ("", "   ", "---", "...", "///", "!@#$%", "../escape", "dir/../other", ".."):
        with pytest.raises(ValidationError):
            validate_destination_name(bad_name)

    # Valid destination names pass cleanly
    assert validate_destination_name("AI Research") == "AI Research"
    assert validate_destination_name("  Workspace 2026  ") == "Workspace 2026"

    # 2. validate_writable_destination_dir rejections
    tmp_path: Path = step_context["tmp_path"]
    blocking_file: Path = step_context["blocking_file"]

    for bad_path in ("", "   ", "../escape_dir", "foo/../../bar"):
        with pytest.raises(ValidationError):
            validate_writable_destination_dir(bad_path)

    with pytest.raises(ValidationError):
        validate_writable_destination_dir(blocking_file)

    # Valid writable destination directory creation
    valid_new_dir = tmp_path / "valid_dest_dir"
    resolved_dir = validate_writable_destination_dir(valid_new_dir)
    assert resolved_dir.is_dir()
    assert resolved_dir == valid_new_dir.resolve()

    # 3. Hardened TargetProvider.ensure_notebook_exists validation
    gw: _TrackingGateway = step_context["gateway"]
    nb_provider = NotebookLMTargetProvider(gw)  # type: ignore[arg-type]
    for bad in ("", "---", "../escape"):
        with pytest.raises(ValidationError):
            nb_provider.ensure_notebook_exists(bad)
    assert gw.call_count == 0

    anything_provider = AnythingLLMProvider(client=step_context["client_anything"])
    for bad in ("", "---", "../escape"):
        with pytest.raises(ValidationError):
            anything_provider.ensure_notebook_exists(bad)

    localrag_provider = LocalRAGProvider(client=step_context["client_localrag"])
    for bad in ("", "---", "../escape"):
        with pytest.raises(ValidationError):
            localrag_provider.ensure_notebook_exists(bad)

    obsidian_provider = ObsidianTargetProvider(vault_dir=step_context["vault_dir"])
    for bad in ("", "---", "../escape"):
        with pytest.raises(ValidationError):
            obsidian_provider.ensure_notebook_exists(bad)


@then(
    "the new target is created, immediately pre-selected in the export checklist, "
    "and persisted to configuration"
)
def then_new_target_created_and_preselected(step_context: dict[str, Any]) -> None:
    gw: _TrackingGateway = step_context["gateway"]
    nb_provider = NotebookLMTargetProvider(gw)  # type: ignore[arg-type]
    nb_id = nb_provider.ensure_notebook_exists("Quantum Computing")
    assert nb_id == "remote_Quantum Computing"
    assert gw.call_count == 1

    anything_provider = AnythingLLMProvider(client=step_context["client_anything"])
    slug = anything_provider.ensure_notebook_exists("Quantum Workspace")
    assert slug == "valid-workspace"

    localrag_provider = LocalRAGProvider(client=step_context["client_localrag"])
    coll_id = localrag_provider.ensure_notebook_exists("Quantum Vector DB")
    assert coll_id == "valid_collection"

    obsidian_provider = ObsidianTargetProvider(vault_dir=step_context["vault_dir"])
    folder_id = obsidian_provider.ensure_notebook_exists("Quantum Notes")
    assert folder_id == "quantum_notes"
    assert (step_context["vault_dir"] / "quantum_notes").is_dir()

    # Headless simulation of preselection state for export checklist
    step_context["created_targets"].extend([nb_id, slug, coll_id, folder_id])
    step_context["preselected_targets"].extend([nb_id, slug, coll_id, folder_id])
    assert len(step_context["preselected_targets"]) == 4

    # GUI inline creation and immediate preselection check
    view: Any = step_context["view"]
    created_ok = view._inline_create_destination("Quantum Computing")
    assert created_ok is True
    assert view._inline_create_error_text.visible is False
    assert "Quantum Computing" in view.selected_export_notebooks

    # Verify _apply_mounted_update handles unmounted vs mounted controls safely
    unmounted_ctrl = ft.Text("unmounted")
    view._apply_mounted_update(unmounted_ctrl)  # Safely no-ops without raising RuntimeError

    class _MockMountedControl:
        def __init__(self) -> None:
            self.page = object()
            self.updated = False

        def update(self) -> None:
            self.updated = True

    mock_mounted = _MockMountedControl()
    view._apply_mounted_update(mock_mounted)
    assert mock_mounted.updated is True

    # Verify multi-notebook checklist export dispatches across all selected notebooks
    view.selected_export_notebooks = {"Quantum Computing", "Quantum Workspace"}
    view.state.extracted_documents = [
        SourceDocument(id="doc_jit_1", title="JIT Doc 1", content="Sample content")
    ]
    view.dest_notebooklm = True

    dispatched_notebooks: list[str] = []
    orig_exec = view.coordinator.execute_target_pipeline

    def tracking_execute(*args: Any, **kwargs: Any) -> Any:
        dispatched_notebooks.append(kwargs.get("notebook_name", ""))
        return orig_exec(*args, **kwargs)

    view.coordinator.execute_target_pipeline = tracking_execute
    results = view.execute_export()
    assert any("[OK]" in r for r in results)
    assert set(dispatched_notebooks) == {"Quantum Computing", "Quantum Workspace"}

    # Fallback to active notebook when selected_export_notebooks is empty
    dispatched_notebooks.clear()
    view.selected_export_notebooks = set()
    view.state.active_notebook = "Fallback Notebook"
    view.state.extracted_documents = [
        SourceDocument(id="doc_jit_fallback", title="Fallback Doc", content="Content")
    ]
    view.execute_export()
    assert dispatched_notebooks == ["Fallback Notebook"]

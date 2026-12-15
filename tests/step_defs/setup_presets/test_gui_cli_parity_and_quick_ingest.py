"""BDD step definitions for CLI-to-GUI parity controls (Task 9, Story 31.2.1)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.playwright_gateway import (
    _UNAUTHENTICATED_SESSION_MSG,
    resolve_default_playwright_profile_dir,
)
from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContentHash, SourceDocument
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import GuiWorkspaceState, WorkspaceName
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.workspaces.monitor_extract import MonitorExtractWorkspace
from notebookbridge.gui.workspaces.process_targets import ProcessTargetsWorkspace
from notebookbridge.gui.workspaces.state_diagnostics import StateDiagnosticsWorkspace

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/setup_presets/gui_cli_parity_and_quick_ingest.feature"


class _HostAppStub:
    """Minimal host app stub providing workspace state and coordinator."""

    def __init__(self, state: GuiWorkspaceState) -> None:
        self.workspace_state = state
        self.coordinator = PipelineCoordinator(workspace_state=state)
        self._page: ft.Page | None = None
        self._runtime_mode = "LOCAL_ENGINE"
        self._server_endpoint = "http://localhost:8000"
        self._config_overrides: dict[str, Any] = {}

    def get_candidate_sources(self) -> list[dict[str, Any]]:
        return list(self.workspace_state.candidate_sources)

    def get_visible_candidate_sources(self) -> list[dict[str, Any]]:
        return list(self.workspace_state.candidate_sources)

    def get_selected_candidate_count(self) -> int:
        return len(self.workspace_state.candidate_sources)


@scenario(
    FEATURE_FILE,
    "Importing JSON source-file payloads and upserting state entries directly in the GUI",
)
def test_importing_json_payloads_and_upserting_state_entries() -> None:
    """Test JSON payload ingestion and state entry upserts in GUI."""


@scenario(
    FEATURE_FILE,
    "Managing individual watchlist entries and auth timeout settings in the GUI",
)
def test_managing_watchlist_entries_and_auth_settings() -> None:
    """Test watchlist CRUD and authentication options in GUI."""


@scenario(
    FEATURE_FILE,
    "Running Quick Ingest with shared active-notebook context and dry-run diff preview",
)
def test_quick_ingest_shared_context_and_diff_preview() -> None:
    """Test shared active notebook context, Quick Ingest diff preview, and 1-click re-auth."""


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared test scenario context container."""
    return {}


@given("a valid JSON source payload file and manual state entry fields")
def given_valid_json_payload_and_state_fields(tmp_path: Path, context: dict[str, Any]) -> None:
    """Prepare a valid JSON file and manual state entry data."""
    state_dir = tmp_path / "gui_state"
    state_dir.mkdir(parents=True, exist_ok=True)

    json_path = tmp_path / "source_payload.json"
    payload_data = [
        {
            "id": "doc-json-1",
            "title": "JSON Source Document 1",
            "content": "Full extracted content for document one.",
            "url": "https://example.com/doc-1",
        },
        {
            "id": "doc-json-2",
            "title": "JSON Source Document 2",
            "content": "Full extracted content for document two.",
            "url": "https://example.com/doc-2",
        },
    ]
    with json_path.open("w", encoding="utf-8") as f:
        json.dump(payload_data, f)

    state = GuiWorkspaceState(state_dir=state_dir, downloads_dir=tmp_path / "downloads")
    host = _HostAppStub(state)
    process_workspace = ProcessTargetsWorkspace(host)
    state_workspace = StateDiagnosticsWorkspace(host)
    state_workspace.build()

    context["state_dir"] = state_dir
    context["json_path"] = json_path
    context["state"] = state
    context["host"] = host
    context["process_workspace"] = process_workspace
    context["state_workspace"] = state_workspace
    context["manual_entry"] = {
        "source_id": "manual-source-99",
        "content_hash": "a" * 64,
        "notebooklm_id": "nlm-uuid-9999",
        "url": "https://example.com/manual-source",
    }


@when(
    "the user loads the JSON payload in Process & Targets and upserts a state entry in State"
    " Inspector"
)
def when_load_json_and_upsert_state(context: dict[str, Any]) -> None:
    """Load JSON payload into ProcessTargetsWorkspace and upsert state entry."""
    process_workspace: ProcessTargetsWorkspace = context["process_workspace"]
    state_workspace: StateDiagnosticsWorkspace = context["state_workspace"]
    json_path: Path = context["json_path"]
    manual: dict[str, str] = context["manual_entry"]

    loaded_docs = process_workspace.load_source_json_payload(json_path)
    context["loaded_docs"] = loaded_docs

    # Also verify loading raw JSON payload strings: dict with "sources" and single dict
    raw_dict_docs = process_workspace.load_source_json_payload(
        '{"sources": [{"id": "doc-json-3", "title": "Doc 3", "content": "Content 3", "source_url":'
        ' "https://example.com/doc-3"}]}'
    )
    assert len(raw_dict_docs) == 1

    single_dict_docs = process_workspace.load_source_json_payload(
        '{"id": "doc-json-4", "title": "Doc 4", "content": "Content 4"}'
    )
    assert len(single_dict_docs) == 1

    # Verify large raw JSON payload (>255 bytes) does not crash Path.is_file
    large_payload = json.dumps(
        [
            {
                "id": "doc-json-large",
                "title": "Large Payload Document",
                "content": "A" * 400,
                "url": "https://example.com/large",
            }
        ]
    )
    assert len(large_payload) > 255
    large_docs = process_workspace.load_source_json_payload(large_payload)
    assert len(large_docs) == 1

    # Verify ID-less documents append without colliding or overwriting each other
    no_id_docs = process_workspace.load_source_json_payload(
        json.dumps(
            [
                {"title": "Doc No ID 1", "content": "Content 1"},
                {"title": "Doc No ID 2", "content": "Content 2"},
            ]
        )
    )
    assert len(no_id_docs) == 2

    # Verify inspector starts without manual entry
    assert state_workspace._active_inspector is not None  # noqa: SLF001
    assert (
        manual["source_id"] not in state_workspace._active_inspector.state.entries  # noqa: SLF001
    )

    upserted = state_workspace.upsert_state_entry(
        source_id=manual["source_id"],
        content_hash=manual["content_hash"],
        notebooklm_id=manual["notebooklm_id"],
        url=manual["url"],
    )
    context["upserted_entry"] = upserted


@then("the documents stage for consolidation and the state entry persists in state.json")
def then_docs_staged_and_state_persisted(context: dict[str, Any]) -> None:
    """Assert documents are staged in workspace state and state.json persists on disk."""
    state: GuiWorkspaceState = context["state"]
    state_dir: Path = context["state_dir"]
    manual: dict[str, str] = context["manual_entry"]
    state_workspace: StateDiagnosticsWorkspace = context["state_workspace"]

    # 2 from file + 1 from dict sources + 1 from single dict + 1 from large + 2 without id = 7
    assert len(state.extracted_documents) == 7
    doc_ids = {d.id for d in state.extracted_documents if d.id}
    assert {
        "doc-json-1",
        "doc-json-2",
        "doc-json-3",
        "doc-json-4",
        "doc-json-large",
    }.issubset(doc_ids)

    doc_urls = {d.url for d in state.extracted_documents if d.url}
    assert {
        "https://example.com/doc-1",
        "https://example.com/doc-2",
        "https://example.com/doc-3",
        "https://example.com/large",
    }.issubset(doc_urls)

    state_file = state_dir / "state.json"
    assert state_file.exists(), f"Expected {state_file} to exist"

    repo = AtomicJsonStateRepository(state_file)
    persisted_state = repo.load()
    assert manual["source_id"] in persisted_state.entries

    saved_entry = persisted_state.entries[manual["source_id"]]
    assert saved_entry.source_id == manual["source_id"]
    assert saved_entry.notebooklm_id == manual["notebooklm_id"]
    assert saved_entry.url == manual["url"]
    assert str(saved_entry.content_hash).lower() == manual["content_hash"].lower()

    # Verify state inspector was refreshed with the newly upserted entry
    assert state_workspace._active_inspector is not None  # noqa: SLF001
    assert (
        manual["source_id"] in state_workspace._active_inspector.state.entries  # noqa: SLF001
    )
    stats = state_workspace._active_inspector.get_stats()  # noqa: SLF001
    assert stats.total_sources >= 1


@given("the Monitor & Extract and Preflight & Diagnostics GUI panels")
def given_monitor_and_diagnostics_panels(tmp_path: Path, context: dict[str, Any]) -> None:
    """Set up Monitor & Extract and State Diagnostics workspaces."""
    state_dir = tmp_path / "gui_state_monitor"
    state_dir.mkdir(parents=True, exist_ok=True)

    state = GuiWorkspaceState(state_dir=state_dir, downloads_dir=tmp_path / "downloads")
    host = _HostAppStub(state)
    monitor_workspace = MonitorExtractWorkspace(host)
    state_workspace = StateDiagnosticsWorkspace(host)

    context["state_dir"] = state_dir
    context["state"] = state
    context["host"] = host
    context["monitor_workspace"] = monitor_workspace
    context["state_workspace"] = state_workspace
    context["custom_profile_dir"] = str(tmp_path / "custom_auth_profile")


@when(
    "the user adds or removes a watchlist item with custom interval and sets auth timeout and"
    " headless options"
)
def when_user_manages_watchlist_and_auth(context: dict[str, Any]) -> None:
    """Add and remove watchlist items, set auth configuration, and execute authentication."""
    monitor_workspace: MonitorExtractWorkspace = context["monitor_workspace"]
    state_workspace: StateDiagnosticsWorkspace = context["state_workspace"]
    state: GuiWorkspaceState = context["state"]
    custom_profile: str = context["custom_profile_dir"]

    entry1 = monitor_workspace.add_watchlist_entry(
        target_uri="https://example.com/watchlist-1",
        interval_seconds=1800,
        title="Custom Interval Watchlist",
        notebook_name="custom_research",
        webhook_url="https://example.com/webhook",
        webhook_secret="shh_secret_99",  # noqa: S106 # pragma: allowlist secret
    )
    context["entry1_id"] = entry1["entry_id"]

    entry2 = monitor_workspace.add_watchlist_entry(
        target_uri="https://example.com/watchlist-to-delete",
        interval_seconds=7200,
        title="Temporary Entry",
    )
    entry2_id = entry2["entry_id"]

    # Test webhook endpoint registration and cleanup upon removal
    entry_temp = monitor_workspace.add_watchlist_entry(
        target_uri="https://example.com/temp-wh",
        interval_seconds=1200,
        webhook_url="https://example.com/temp-webhook",
    )
    endpoints_before = [ep.url for ep in monitor_workspace.webhook_hub.get_endpoints()]
    assert "https://example.com/temp-webhook" in endpoints_before

    monitor_workspace.remove_watchlist_entry(entry_temp["entry_id"])
    endpoints_after = [ep.url for ep in monitor_workspace.webhook_hub.get_endpoints()]
    assert "https://example.com/temp-webhook" not in endpoints_after

    removed_ok = monitor_workspace.remove_watchlist_entry(entry2_id)
    assert removed_ok is True

    # Test custom auth options
    state.auth_timeout_seconds = 420
    state.auth_headless = True
    state.auth_profile_dir = custom_profile

    user_dir_field = ft.TextField(value=state.auth_profile_dir)
    session_health_text = ft.Text("")
    diag_status = ft.Text("")

    with patch(
        "notebookbridge.adapters.playwright_gateway.PlaywrightNotebookLMGateway"
    ) as mock_gateway_cls:
        mock_instance = MagicMock()
        mock_instance.authenticate.return_value = True
        mock_gateway_cls.return_value = mock_instance

        state_workspace._run_authenticate_action(  # noqa: SLF001
            user_dir_field=user_dir_field,
            session_health_text=session_health_text,
            diag_status=diag_status,
        )

        context["mock_gateway_cls"] = mock_gateway_cls
        context["mock_gateway_instance"] = mock_instance

    # Test fallback to resolve_default_playwright_profile_dir when auth_profile_dir is empty
    state.auth_profile_dir = ""
    empty_dir_field = ft.TextField(value="")
    with patch(
        "notebookbridge.adapters.playwright_gateway.PlaywrightNotebookLMGateway"
    ) as mock_default_gateway_cls:
        mock_def_instance = MagicMock()
        mock_def_instance.authenticate.return_value = True
        mock_default_gateway_cls.return_value = mock_def_instance

        state_workspace._run_authenticate_action(  # noqa: SLF001
            user_dir_field=empty_dir_field,
            session_health_text=session_health_text,
            diag_status=diag_status,
        )
        context["mock_default_gateway_cls"] = mock_default_gateway_cls
        context["mock_default_instance"] = mock_def_instance

    with patch.object(monitor_workspace.webhook_hub, "dispatch_event") as mock_dispatch:
        monitor_workspace.refresh_change_summaries()
        context["mock_dispatch"] = mock_dispatch


@then(
    "the watchlist store updates per entry and auth invocations receive the configured parameters"
)
def then_watchlist_store_and_auth_invocations(context: dict[str, Any]) -> None:
    """Assert watchlist repo persistence and auth parameter forwarding."""
    state_dir: Path = context["state_dir"]
    state: GuiWorkspaceState = context["state"]
    entry1_id: str = context["entry1_id"]
    custom_profile: str = context["custom_profile_dir"]
    mock_gateway_cls = context["mock_gateway_cls"]
    mock_instance = context["mock_gateway_instance"]
    mock_default_gateway_cls = context["mock_default_gateway_cls"]

    watchlist_file = state_dir / "watchlist.json"
    assert watchlist_file.exists()

    repo = AtomicWatchlistRepository(file_path=watchlist_file)
    persisted_entries = repo.load_entries()

    ids_on_disk = {e.entry_id for e in persisted_entries}
    assert entry1_id in ids_on_disk
    assert len(persisted_entries) == 1

    entry1 = next(e for e in persisted_entries if e.entry_id == entry1_id)
    assert entry1.interval_seconds == 1800
    assert entry1.notebook_name == "custom_research"

    with watchlist_file.open(encoding="utf-8") as f:
        disk_raw = f.read()
    assert "shh_secret_99" not in disk_raw

    mem_ids = {e["entry_id"] for e in state.watchlist_entries}
    assert entry1_id in mem_ids
    assert len(state.watchlist_entries) == 1

    mock_gateway_cls.assert_called_once_with(
        user_data_dir=custom_profile,
        headless=True,
    )
    mock_instance.authenticate.assert_called_once_with(timeout_ms=420_000)

    # Verify fallback called with resolve_default_playwright_profile_dir()
    mock_default_gateway_cls.assert_called_once_with(
        user_data_dir=str(resolve_default_playwright_profile_dir()),
        headless=True,
    )

    mock_dispatch = context.get("mock_dispatch")
    assert mock_dispatch is not None
    assert mock_dispatch.called
    dispatched_event = mock_dispatch.call_args[0][0]
    assert dispatched_event.event_type == "watchlist.change_summary"
    assert "summaries_count" in dispatched_event.payload


@given("a user selecting an active notebook in the shared context bar")
def given_user_selecting_active_notebook(tmp_path: Path, context: dict[str, Any]) -> None:
    """Initialize app with persistent state, pre-existing records, and active notebook selection."""
    state_dir = tmp_path / "gui_quick_state"
    state_dir.mkdir(parents=True, exist_ok=True)
    downloads_dir = tmp_path / "downloads"
    downloads_dir.mkdir(parents=True, exist_ok=True)

    app = NotebookBridgeUniversalApp(headless=True)
    app.workspace_state.state_dir = state_dir
    app.workspace_state.downloads_dir = downloads_dir

    # Register pre-existing records in state for diff classification
    # 1. Unchanged target: source_id="doc_unchanged", content="Stable unchanging document body"
    app.workspace_state.upsert_state_entry(
        source_id="doc_unchanged",
        content_hash=ContentHash.from_payload("Stable unchanging document body"),
        notebooklm_id="nlm_unchanged_1",
    )
    # 2. Version family target: source_id="Specification_v1.0.0"
    app.workspace_state.upsert_state_entry(
        source_id="Specification_v1.0.0",
        content_hash=ContentHash.from_payload("Spec v1 payload content"),
        notebooklm_id="nlm_spec_v1",
    )
    # 3. Modified target: source_id="doc_modified", original content
    app.workspace_state.upsert_state_entry(
        source_id="doc_modified",
        content_hash=ContentHash.from_payload("Original document content prior to edits"),
        notebooklm_id="nlm_modified_1",
    )

    # Verify typing with spaces does not swallow trailing spaces while typing
    app.set_active_notebook("Project Alpha ", _sync_field=False)
    assert app.workspace_state.active_notebook == "Project Alpha "

    # User selects active notebook in shared context bar
    target_notebook = "Project Alpha Deep Dive"
    app.set_active_notebook(target_notebook)

    context["app"] = app
    context["target_notebook"] = target_notebook


@when("they stage sources in Quick Ingest and request a dry-run diff preview")
def when_stage_sources_and_request_preview(context: dict[str, Any]) -> None:
    """Stage 5 test documents representing each status and run quick ingest preview."""
    app: NotebookBridgeUniversalApp = context["app"]

    test_docs = [
        # 1. UNCHANGED
        SourceDocument(
            id="doc_unchanged",
            title="Stable Doc",
            content="Stable unchanging document body",
        ),
        # 2. VERSION_UPGRADE (v2.0.0 > v1.0.0)
        SourceDocument(
            id="Specification_v2.0.0",
            title="Specification v2.0.0",
            content="Spec v2 payload content",
        ),
        # 3. NEW
        SourceDocument(
            id="doc_completely_new",
            title="Brand New Document",
            content="Fresh content never ingested before",
        ),
        # 4. MODIFIED
        SourceDocument(
            id="doc_modified",
            title="Modified Doc",
            content="Altered document content with new revisions",
        ),
        # 5. SUPERSEDED_OLDER (v0.9.0 < v1.0.0)
        SourceDocument(
            id="Specification_v0.9.0",
            title="Specification v0.9.0",
            content="Spec v0.9 legacy payload content",
        ),
    ]

    mock_gateway = MagicMock()
    mock_gateway.authenticate.return_value = True
    mock_gateway.upload_document.return_value = "remote-doc-123"
    app._target_gateway = mock_gateway  # noqa: SLF001

    # Stage URL in Quick Ingest drawer and verify URL staging without path error
    assert app._quick_ingest_source_field is not None  # noqa: SLF001
    app._quick_ingest_source_field.value = "https://example.com/quick-web-doc"  # noqa: SLF001
    app._on_quick_ingest_preview_click()  # noqa: SLF001
    assert any(
        d.url == "https://example.com/quick-web-doc"
        for d in app.workspace_state.extracted_documents
    )

    preview_counts = app.run_quick_ingest_preview(test_docs)
    context["preview_counts"] = preview_counts

    # Assert run_quick_ingest_preview executed zero uploads
    assert mock_gateway.upload_document.call_count == 0

    # Trigger unauthenticated ValidationError via coordinator background task
    def _unauthed_action() -> None:
        raise ValidationError(_UNAUTHENTICATED_SESSION_MSG)

    app.coordinator.run_background_task(
        _unauthed_action,
        on_error=lambda _exc: None,
        workspace_state=app.workspace_state,
    )
    app._sync_error_banner()  # noqa: SLF001
    context["mock_gateway"] = mock_gateway


@then(
    "all workspaces reflect the active notebook and display logical skip and version"
    " replacement counts before sync"
)
def then_workspaces_reflect_active_notebook_and_diff_counts(context: dict[str, Any]) -> None:
    """Verify shared active notebook, preview counts, and 1-click re-auth."""
    app: NotebookBridgeUniversalApp = context["app"]
    target_notebook: str = context["target_notebook"]
    preview_counts: dict[str, int] = context["preview_counts"]
    mock_gateway: MagicMock = context["mock_gateway"]

    # 1. Active notebook is reflected in state and across workspaces
    assert app.workspace_state.active_notebook == target_notebook
    process_ws = app._workspaces[WorkspaceName.PROCESS_TARGETS.value]  # noqa: SLF001
    assert getattr(process_ws, "_compaction_notebook_title", None) == target_notebook
    monitor_ws = app._workspaces[WorkspaceName.MONITOR_EXTRACT.value]  # noqa: SLF001
    assert monitor_ws._os_schedule_notebook_field.value == target_notebook  # noqa: SLF001
    assert monitor_ws._wl_notebook_field.value == target_notebook  # noqa: SLF001

    # Test selected_notebook_id reconciliation on set_active_notebook
    process_ws.live_notebooks = [
        {"id": "nb-active-1", "title": target_notebook, "source_count": "3"},
        {"id": "nb-other-2", "title": "Other Notebook", "source_count": "1"},
    ]
    app.set_active_notebook(target_notebook)
    assert process_ws.selected_notebook_id == "nb-active-1"
    app.set_active_notebook("Different Project")
    assert process_ws.selected_notebook_id is None
    app.set_active_notebook(target_notebook)
    assert process_ws.selected_notebook_id == "nb-active-1"

    # 2. Diff preview counts for all statuses
    assert preview_counts["UNCHANGED"] == 1
    assert preview_counts["VERSION_UPGRADE"] == 1
    assert preview_counts["NEW"] == 1
    assert preview_counts["MODIFIED"] == 1
    assert preview_counts["SUPERSEDED_OLDER"] == 1

    # 3. 1-Click Re-Auth exposure & recovery
    assert app.workspace_state.auth_required is True
    assert app._reauth_banner_container.visible is True  # noqa: SLF001
    assert isinstance(app._reauth_banner_container.content, ft.Row)  # noqa: SLF001

    reauth_btn = next(
        (
            c
            for c in app._reauth_banner_container.content.controls  # noqa: SLF001
            if isinstance(c, ft.FilledButton) and getattr(c, "content", None) == "1-Click Re-Auth"
        ),
        None,
    )
    assert reauth_btn is not None
    assert reauth_btn.on_click is not None

    # Invoke re-auth button click
    reauth_btn.on_click(None)
    assert app.workspace_state.auth_required is False
    assert app._reauth_banner_container.visible is False  # noqa: SLF001
    mock_gateway.authenticate.assert_called_once()

    # Verify that without an authenticating gateway, auth_required is not falsely cleared
    app.workspace_state.auth_required = True
    app._target_gateway = None  # noqa: SLF001
    app._on_reauth_click()  # noqa: SLF001
    assert app.workspace_state.auth_required is True

    # 4. Test ProcessTargetsWorkspace trigger_reauth with timeout_ms parameter passing
    reauth_gw = MagicMock()
    reauth_gw.authenticate.return_value = True
    app._target_gateway = reauth_gw  # noqa: SLF001
    app.workspace_state.auth_required = True
    app.workspace_state.auth_timeout_seconds = 180
    process_ws.trigger_reauth()
    reauth_gw.authenticate.assert_called_with(timeout_ms=180000)
    assert app.workspace_state.auth_required is False

    # Also test fallback to provider.gateway when app._target_gateway is None
    provider_gw = MagicMock()
    provider_gw.authenticate.return_value = True
    app._target_gateway = None  # noqa: SLF001
    process_ws.attach_target_provider(MagicMock(gateway=provider_gw))
    app.workspace_state.auth_required = True
    process_ws.trigger_reauth()
    provider_gw.authenticate.assert_called_with(timeout_ms=180000)
    assert app.workspace_state.auth_required is False

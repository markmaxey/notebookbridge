"""BDD step definitions for CLI-to-GUI parity controls (Task 9, Story 31.2.1)."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import flet as ft
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.playwright_gateway import resolve_default_playwright_profile_dir
from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.gui.state import GuiWorkspaceState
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
        self.coordinator = PipelineCoordinator(state)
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

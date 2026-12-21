"""BDD step definitions for Feature 25.6 Unmocked Flet Control-Tree & Real-Backend E2E Matrix."""

from __future__ import annotations

import json
import threading
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, Any, TypeVar, cast
from unittest.mock import MagicMock

import flet as ft
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.domain.audio_studio import (
    AudioGenerationState,
    AudioOverviewArtifactHandle,
    PodcastHostProfile,
    TranscriptSegment,
)
from notebookbridge.domain.models import ContentHash, ContextMetadata, SourceDocument
from notebookbridge.domain.state import IngestionState
from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.state import FriendlyErrorTranslator, UseCaseDestination, WorkspaceName
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.services.consolidation import ConsolidationMode
from notebookbridge.services.session_recovery import SessionRecoveryEngine

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator

scenarios("../../features/e2e/gui_control_tree_e2e_matrix.feature")

_TControl = TypeVar("_TControl", bound=ft.Control)


# ---------------------------------------------------------------------------
# Unmocked Flet Session / Control-Tree Traversal & Interaction Helpers
# ---------------------------------------------------------------------------


class InMemoryConnection(Connection):
    """Real in-memory Flet Connection for unmocked Session/Page mounting."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[Any] = []
        self.pubsubhub = PubSubHub()

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


def mount_real_page(
    app: NotebookBridgeUniversalApp,
) -> tuple[Session, ft.Page, InMemoryConnection]:
    """Mount NotebookBridgeUniversalApp onto a real Flet Session and Page (zero MagicMock)."""
    conn = InMemoryConnection()
    sess = Session(conn)
    page = sess.page
    assert isinstance(page, ft.Page)
    assert not isinstance(page, MagicMock)
    app.main(page)
    assert sess.get_page_patch() is not None
    return sess, page, conn


def walk_controls(root: Any) -> list[ft.Control]:
    """Traverse a real Flet control tree breadth/depth-first without mocks."""
    visited: list[ft.Control] = []
    stack: list[Any] = [root]
    seen_ids: set[int] = set()
    while stack:
        node = stack.pop()
        if node is None or id(node) in seen_ids:
            continue
        seen_ids.add(id(node))
        if isinstance(node, ft.Control):
            visited.append(node)
        for attr in ("controls", "tabs", "actions", "destinations"):
            children = getattr(node, attr, None)
            if isinstance(children, list):
                stack.extend(reversed(children))
        for attr in ("content", "title", "drawer", "navigation_bar", "appbar", "_dialogs"):
            child = getattr(node, attr, None)
            if child is not None and not isinstance(child, str):
                stack.append(child)
    return visited


def _control_matches_label(ctrl: ft.Control, label: str) -> bool:
    ctrl_label = getattr(ctrl, "label", None)
    if isinstance(ctrl_label, str) and (ctrl_label == label or label in ctrl_label):
        return True
    if isinstance(ctrl_label, ft.Text) and (
        ctrl_label.value == label or (ctrl_label.value and label in ctrl_label.value)
    ):
        return True
    ctrl_text = getattr(ctrl, "text", None)
    if isinstance(ctrl_text, str) and (ctrl_text == label or label in ctrl_text):
        return True
    ctrl_content = getattr(ctrl, "content", None)
    if isinstance(ctrl_content, str) and (ctrl_content == label or label in ctrl_content):
        return True
    return isinstance(ctrl_content, ft.Text) and (
        ctrl_content.value == label or (ctrl_content.value and label in ctrl_content.value)
    )


def find_control_by_label(
    root: Any,
    control_type: type[_TControl],
    label: str,
) -> _TControl:
    """Locate a real Flet control of control_type matching label or text content."""
    for ctrl in walk_controls(root):
        if isinstance(ctrl, control_type) and _control_matches_label(ctrl, label):
            return ctrl
    msg = f"Control {control_type.__name__} with label {label!r} not found in control tree"
    raise AssertionError(msg)


def find_button(
    root: Any,
    label: str,
) -> ft.FilledButton | ft.OutlinedButton | ft.TextButton:
    """Locate a clickable Flet button by its visible label."""
    for ctrl in walk_controls(root):
        if isinstance(
            ctrl, ft.FilledButton | ft.OutlinedButton | ft.TextButton
        ) and _control_matches_label(ctrl, label):
            return ctrl
    msg = f"Button with label {label!r} not found in control tree"
    raise AssertionError(msg)


def find_textfield(root: Any, label: str) -> ft.TextField:
    """Locate a Flet TextField by its label."""
    return find_control_by_label(root, ft.TextField, label)


def find_dropdown(root: Any, label: str) -> ft.Dropdown:
    """Locate a Flet Dropdown by its label."""
    return find_control_by_label(root, ft.Dropdown, label)


def find_checkbox(root: Any, label: str) -> ft.Checkbox:
    """Locate a Flet Checkbox by its label."""
    return find_control_by_label(root, ft.Checkbox, label)


def find_tabs(root: Any) -> ft.Tabs:
    """Locate the active workspace ft.Tabs container."""
    for ctrl in walk_controls(root):
        if isinstance(ctrl, ft.Tabs):
            return ctrl
    msg = "ft.Tabs container not found in control tree"
    raise AssertionError(msg)


def invoke_control_callback(
    control: ft.Control,
    event_name: str,
    *,
    data: Any = None,
    value: Any = None,
) -> None:
    """Mutate control value if supplied and invoke its real Flet event handler."""
    if value is not None and hasattr(control, "value"):
        cast("Any", control).value = value

    callback_attr = {
        "click": "on_click",
        "change": "on_change",
        "select": "on_select",
        "submit": "on_submit",
    }[event_name]
    handler = getattr(control, callback_attr, None)
    assert callable(handler), f"{type(control).__name__} is missing {callback_attr} handler"
    typed_handler = cast("Callable[[ft.Event[Any]], Any]", handler)
    typed_handler(ft.Event(name=event_name, control=control, data=data))


def select_tab(root: Any, label: str) -> int:
    """Select a sub-tab by label on ft.Tabs or click a button matching label."""
    try:
        tabs = find_tabs(root)
        tab_bar = next((c for c in walk_controls(tabs) if isinstance(c, ft.TabBar)), None)
        if tab_bar is not None:
            for idx, tab in enumerate(tab_bar.tabs):
                if isinstance(tab, ft.Tab) and _control_matches_label(tab, label):
                    tabs.selected_index = idx
                    if callable(tabs.on_change):
                        invoke_control_callback(tabs, "change", data=str(idx))
                    return idx
    except AssertionError:
        """Fallback to finding button by label when ft.Tabs is not present."""

    btn = find_button(root, label)
    invoke_control_callback(btn, "click")
    return 0


def navigate_via_rail_or_nav(  # noqa: C901, PLR0912
    page: ft.Page,
    destination: str,
    section: str | None = None,
) -> None:
    """Navigate workspaces via NavigationRail, NavigationBar, or PopupMenuButton."""
    legacy_map = {
        WorkspaceName.SETUP_PRESETS.value: (
            UseCaseDestination.SETTINGS_TOOLS.value,
            section or "setup",
        ),
        WorkspaceName.SOURCES_DISCOVERY.value: (
            UseCaseDestination.ADD_SYNC_SOURCES.value,
            None,
        ),
        WorkspaceName.PROCESS_TARGETS.value: (
            UseCaseDestination.ADD_SYNC_SOURCES.value,
            None,
        ),
        UseCaseDestination.IMPORT_PROCESS_EXPORT.value: (
            UseCaseDestination.ADD_SYNC_SOURCES.value,
            None,
        ),
        UseCaseDestination.UPDATE_NOTEBOOK.value: (
            UseCaseDestination.ADD_SYNC_SOURCES.value,
            None,
        ),
        WorkspaceName.MONITOR_EXTRACT.value: (
            UseCaseDestination.SETTINGS_TOOLS.value,
            section or "activity",
        ),
        WorkspaceName.STATE_SETTINGS_DIAGNOSTICS.value: (
            UseCaseDestination.SETTINGS_TOOLS.value,
            section or "diagnostics",
        ),
    }
    target_dest, target_sec = legacy_map.get(destination, (destination, section))

    if target_dest == UseCaseDestination.SETTINGS_TOOLS.value or destination in (
        "Setup & Preferences",
        "Activity Log & Metrics",
        "Diagnostics & Bug Report",
    ):
        sec = target_sec or "setup"
        if destination == "Setup & Preferences":
            sec = "setup"
        elif destination == "Activity Log & Metrics":
            sec = "activity"
        elif destination == "Diagnostics & Bug Report":
            sec = "diagnostics"

        for ctrl in walk_controls(page):
            if isinstance(ctrl, ft.PopupMenuButton):
                for item in ctrl.items or []:
                    item_texts = [
                        c.value
                        for c in walk_controls(item)
                        if isinstance(c, ft.Text) and isinstance(c.value, str)
                    ]
                    if sec == "setup" and any("Setup" in t for t in item_texts):
                        if callable(item.on_click):
                            cast("Callable[..., Any]", item.on_click)(
                                ft.Event(name="click", control=item)
                            )
                        return
                    if sec == "activity" and any("Activity" in t for t in item_texts):
                        if callable(item.on_click):
                            cast("Callable[..., Any]", item.on_click)(
                                ft.Event(name="click", control=item)
                            )
                        return
                    if sec == "diagnostics" and any("Diagnostics" in t for t in item_texts):
                        if callable(item.on_click):
                            cast("Callable[..., Any]", item.on_click)(
                                ft.Event(name="click", control=item)
                            )
                        return

    for ctrl in walk_controls(page):
        if isinstance(ctrl, ft.NavigationRail):
            for idx, dest in enumerate(ctrl.destinations or []):
                if isinstance(dest, ft.NavigationRailDestination) and (
                    dest.label in (target_dest, destination)
                ):
                    ctrl.selected_index = idx
                    invoke_control_callback(ctrl, "change", data=str(idx))
                    return

    nav_bar = getattr(page, "navigation_bar", None)
    if isinstance(nav_bar, ft.NavigationBar):
        for idx, dest in enumerate(nav_bar.destinations or []):
            if isinstance(dest, ft.NavigationBarDestination) and (
                dest.label in (target_dest, destination)
            ):
                nav_bar.selected_index = idx
                invoke_control_callback(nav_bar, "change", data=str(idx))
                return

    drawer = getattr(page, "drawer", None)
    if isinstance(drawer, ft.NavigationDrawer):
        for idx, dest in enumerate(drawer.controls or []):
            if isinstance(dest, ft.NavigationDrawerDestination) and (
                dest.label in (target_dest, destination)
            ):
                drawer.selected_index = idx
                invoke_control_callback(drawer, "change", data=str(idx))
                return

    msg = f"Workspace {destination!r} (resolved: {target_dest!r}) not found in NavigationRail/Bar"
    raise AssertionError(msg)


navigate_via_drawer_or_nav = navigate_via_rail_or_nav


def _set_textfield(root: Any, label: str, value: str) -> ft.TextField:
    field = find_textfield(root, label)
    field.value = value
    if callable(field.on_change):
        invoke_control_callback(field, "change", data=value, value=value)
    return field


def _select_dropdown(root: Any, label: str, value: str) -> ft.Dropdown:
    dropdown = find_dropdown(root, label)
    valid_options = {(opt.key or opt.text) for opt in (dropdown.options or [])}
    assert value in valid_options, (
        f"Option {value!r} not in {dropdown.label!r} options "
        f"{sorted(opt for opt in valid_options if opt)}"
    )
    invoke_control_callback(dropdown, "select", data=value, value=value)
    return dropdown


def _set_checkbox(root: Any, label: str, *, value: bool) -> ft.Checkbox:
    checkbox = find_checkbox(root, label)
    invoke_control_callback(checkbox, "change", data=str(value).lower(), value=value)
    return checkbox


def _click_button(root: Any, label: str) -> ft.Control:
    btn = find_button(root, label)
    invoke_control_callback(btn, "click")
    return btn


def _all_text_values(root: Any) -> list[str]:
    return [
        ctrl.value
        for ctrl in walk_controls(root)
        if isinstance(ctrl, ft.Text | ft.TextField) and isinstance(ctrl.value, str) and ctrl.value
    ]


# ---------------------------------------------------------------------------
# Deterministic Local Boundary Fixtures (HTTP Servers & Audio Studio Doubles)
# ---------------------------------------------------------------------------


def _start_http_server(
    handler_cls: type[BaseHTTPRequestHandler],
    servers: list[ThreadingHTTPServer],
) -> tuple[ThreadingHTTPServer, str]:
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    servers.append(srv)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    host, port = srv.server_address[:2]
    host_str = host.decode("utf-8") if isinstance(host, bytes) else str(host)
    return srv, f"http://{host_str}:{port}"


class _MockAudioGateway:
    """Deterministic AudioGatewayProtocol boundary double."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, PodcastHostProfile]] = []

    def trigger_audio_overview(
        self,
        notebook_id: str,
        host_profile: PodcastHostProfile,
    ) -> AudioOverviewArtifactHandle:
        self.calls.append((notebook_id, host_profile))
        return AudioOverviewArtifactHandle(
            artifact_id="art-e2e-256",
            notebook_id=notebook_id,
            host_profile=host_profile,
            state=AudioGenerationState.COMPLETED,
            audio_url="http://127.0.0.1:0/audio.mp3",
            generation_time_seconds=0.1,
        )


class _MockAudioDownloadGateway:
    """Deterministic AudioDownloadGatewayProtocol boundary double."""

    def download_audio_and_transcript(
        self,
        handle: AudioOverviewArtifactHandle,
        target_dir: Path,
    ) -> tuple[Path, Path, list[TranscriptSegment]]:
        target_dir.mkdir(parents=True, exist_ok=True)
        audio_path = target_dir / f"{handle.artifact_id}.mp3"
        transcript_path = target_dir / f"{handle.artifact_id}_transcript.txt"
        audio_path.write_bytes(b"ID3-E2E-STUDIO-AUDIO")
        segments = [
            TranscriptSegment(
                speaker="Host A",
                start_time_seconds=0.0,
                end_time_seconds=7.5,
                text="NotebookBridge unifies universal ingestion and citation verification.",
            ),
            TranscriptSegment(
                speaker="Host B",
                start_time_seconds=7.5,
                end_time_seconds=14.0,
                text="Unanchored closing remark without direct source backing.",
            ),
        ]
        transcript_path.write_text("\n".join(s.text for s in segments), encoding="utf-8")
        return audio_path, transcript_path, segments


@pytest.fixture
def context() -> Iterator[dict[str, Any]]:
    """Shared scenario context with automatic HTTP server and coordinator cleanup."""
    ctx: dict[str, Any] = {"servers": [], "apps": []}
    yield ctx
    for app in ctx.get("apps", []):
        app.coordinator.shutdown()
    for srv in ctx.get("servers", []):
        srv.shutdown()
        srv.server_close()


# ---------------------------------------------------------------------------
# Scenario 1: Setup -> Sources -> Process -> LocalRAG/Obsidian Control-Tree
# ---------------------------------------------------------------------------


@given("an unmocked NotebookBridgeUniversalApp mounted on a real Flet control tree")
def given_unmocked_app_on_real_tree(context: dict[str, Any], tmp_path: Path) -> None:
    config_store = AppConfigStore(config_path=tmp_path / "config.json")
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=config_store)
    context["apps"].append(app)
    sess, page, conn = mount_real_page(app)
    app.navigate_to_view(UseCaseDestination.SETTINGS_TOOLS.value, section="setup", force=True)
    assert app.get_active_view_title() == UseCaseDestination.SETTINGS_TOOLS.value
    context.update({"app": app, "sess": sess, "page": page, "conn": conn, "tmp_path": tmp_path})


@when(
    "tests traverse real Flet widgets to complete Setup, scan local documents, "
    "consolidate, and export to LocalRAG and Obsidian"
)
def when_traverse_setup_sources_process_and_targets(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    tmp_path: Path = context["tmp_path"]

    custom_state = tmp_path / "e2e_state"
    custom_dl = tmp_path / "e2e_downloads"
    custom_state.mkdir(parents=True, exist_ok=True)
    custom_dl.mkdir(parents=True, exist_ok=True)
    context["state_dir"] = custom_state
    context["downloads_dir"] = custom_dl

    # 1. Settings & Tools (Setup): configure folders and complete setup
    _set_textfield(page, "State Folder", str(custom_state))
    _set_textfield(page, "Downloads Folder", str(custom_dl))
    _click_button(page, "Complete Setup")
    app.workspace_state.sync_state_dir(custom_state)
    app.workspace_state.downloads_dir = custom_dl

    # 2. UC-1: Add & Sync Sources
    navigate_via_rail_or_nav(page, UseCaseDestination.IMPORT_PROCESS_EXPORT.value)
    assert app.get_active_view_title() == UseCaseDestination.ADD_SYNC_SOURCES.value

    # Prepare real local documents
    docs_dir = tmp_path / "local_docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    (docs_dir / "architecture.txt").write_text(
        "architecture.txt\n"
        "NotebookBridge distributed ingestion pipeline coordinates local extraction.",
        encoding="utf-8",
    )
    (docs_dir / "protocol.html").write_text(
        "<!DOCTYPE html><html><head><title>Protocol Spec</title></head>"
        "<body><main><h1>Protocol Spec</h1>"
        "<p>LocalRAG and Obsidian exporters persist consolidated knowledge bundles.</p>"
        "</main></body></html>",
        encoding="utf-8",
    )
    (docs_dir / "notes.md").write_text(
        "# Field Notes\n\nDeterministic consolidation preserves source provenance.",
        encoding="utf-8",
    )

    docs_field = _set_textfield(page, "Directory or File Path to Ingest", str(docs_dir))
    if callable(docs_field.on_submit):
        invoke_control_callback(docs_field, "submit", data=str(docs_dir), value=str(docs_dir))
    assert len(app.workspace_state.extracted_documents) == 3

    checklist_labels = [
        str(c.semantics_label or (c.label.value if isinstance(c.label, ft.Text) else c.label) or "")
        for c in walk_controls(page)
        if isinstance(c, ft.Checkbox)
    ]
    assert (
        sum(
            any(t in lbl for lbl in checklist_labels)
            for t in ("architecture.txt", "Protocol Spec", "Field Notes")
        )
        >= 3
    )

    # Step 2: Process & Local Staging (Wizard Screen 2)
    _click_button(page, "Next: Clean & Inspect")
    _set_textfield(page, "Max words per bundle", "5000")
    _click_button(page, "Build & Verify Bundles")

    process_ws = app._workspaces[WorkspaceName.PROCESS_TARGETS.value]  # noqa: SLF001
    process_root = process_ws.build()
    select_tab(process_root, "Clean, Prune & Cluster")
    _select_dropdown(process_root, "Consolidation Mode", ConsolidationMode.FULL_SYNC.value)
    _set_textfield(process_root, "Max Words Cap", "5000")
    _click_button(process_root, "Consolidate Bundles")
    assert len(app.workspace_state.consolidated_bundles) >= 1

    localrag_requests: list[tuple[str, dict[str, Any]]] = []

    def _handle_localrag(handler: BaseHTTPRequestHandler) -> None:
        length = int(handler.headers.get("Content-Length", "0"))
        body = json.loads(handler.rfile.read(length).decode("utf-8"))
        localrag_requests.append((handler.path, body))
        resp = (
            {"collection_id": "col-e2e-256"}
            if handler.path == "/api/v1/rag/collections"
            else {"document_id": f"rag-doc-{len(localrag_requests)}"}
        )
        payload = json.dumps(resp).encode("utf-8")
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(payload)))
        handler.end_headers()
        handler.wfile.write(payload)

    handler_cls = cast(
        "type[BaseHTTPRequestHandler]",
        type(
            "_LocalRAGHandler",
            (BaseHTTPRequestHandler,),
            {
                "do_POST": _handle_localrag,
                "log_message": lambda _self, _fmt, *_args: None,
            },
        ),
    )
    _, rag_url = _start_http_server(handler_cls, context["servers"])
    context["localrag_requests"] = localrag_requests

    select_tab(process_root, "Targets & Webhooks")
    _select_dropdown(process_root, "Target Backend", "LocalRAG")
    _set_textfield(process_root, "Target Endpoint URL", rag_url)
    _click_button(process_root, "Execute Sync Pipeline")

    vault_dir = tmp_path / "obsidian_vault_export"
    context["vault_dir"] = vault_dir
    _select_dropdown(process_root, "Target Backend", "Obsidian")
    _set_textfield(process_root, "Obsidian Vault Directory", str(vault_dir))
    _click_button(process_root, "Execute Sync Pipeline")


@then(
    "real ConsolidatedSource bundles and Obsidian Markdown notes should exist on disk "
    "with updated state.json"
)
def then_verify_bundles_obsidian_and_state(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    state_dir: Path = context["state_dir"]
    vault_dir: Path = context["vault_dir"]
    localrag_requests: list[tuple[str, dict[str, Any]]] = context["localrag_requests"]

    # LocalRAG HTTP endpoint received collection creation and bundle ingestion
    assert any(path == "/api/v1/rag/collections" for path, _ in localrag_requests)
    ingest_bodies = [body for path, body in localrag_requests if "/ingest" in path]
    assert len(ingest_bodies) >= 1
    combined_rag_content = "\n".join(body["content"] for body in ingest_bodies)
    assert "distributed ingestion pipeline" in combined_rag_content
    assert "LocalRAG and Obsidian exporters" in combined_rag_content

    # Real ConsolidatedSource bundles exist
    bundles = app.workspace_state.consolidated_bundles
    assert len(bundles) >= 1
    assert all(b.word_count > 0 for b in bundles)

    # Obsidian Markdown notes exist on disk
    md_files = list(vault_dir.rglob("*.md"))
    assert len(md_files) >= 1
    vault_text = "\n".join(p.read_text(encoding="utf-8") for p in md_files)
    assert "distributed ingestion pipeline" in vault_text
    assert "Deterministic consolidation preserves source provenance" in vault_text

    # state.json persisted on disk with synced entries
    state_file = state_dir / "state.json"
    assert state_file.is_file()
    persisted = AtomicJsonStateRepository(state_file).load()
    assert len(persisted.entries) >= 1
    for bundle in bundles:
        entry = persisted.get_entry(bundle.id)
        assert entry is not None
        assert entry.notebooklm_id


# ---------------------------------------------------------------------------
# Scenario 2: Media/STT, Pruning Guardrail, Compaction & Audio Studio
# ---------------------------------------------------------------------------


@given(
    "an unmocked NotebookBridgeUniversalApp with local media, pruning, and mock gateway boundaries"
)
def given_app_with_media_pruning_and_studio(context: dict[str, Any], tmp_path: Path) -> None:
    shared_para = (
        "Distributed knowledge pipelines validate semantic boundaries and eliminate "
        "duplicate paragraphs across multi-source ingestion workflows safely and deterministically."
    )
    routes: dict[str, tuple[int, str, bytes]] = {
        "/audio/ep_stt.mp3": (200, "audio/mpeg", b"ID3-E2E-MP3-BYTES"),
        "/podcast.xml": (200, "application/rss+xml; charset=utf-8", b""),
    }

    def _handle_get(handler: BaseHTTPRequestHandler) -> None:
        entry = routes.get(handler.path)
        if entry is None:
            handler.send_response(404)
            handler.end_headers()
            handler.wfile.write(b"Not Found")
            return
        status, ctype, body = entry
        handler.send_response(status)
        handler.send_header("Content-Type", ctype)
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)

    handler_cls = cast(
        "type[BaseHTTPRequestHandler]",
        type(
            "_MediaFeedHandler",
            (BaseHTTPRequestHandler,),
            {
                "do_GET": _handle_get,
                "log_message": lambda _self, _fmt, *_args: None,
            },
        ),
    )
    _, base_url = _start_http_server(handler_cls, context["servers"])
    rss_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        "<rss version='2.0'><channel><title>E2E Media Feed</title>"
        "<item><title>Episode 1: Native Captions</title>"
        f"<enclosure url='{base_url}/audio/ep1.mp3' type='audio/mpeg'/>"
        "<description>NotebookBridge unifies universal ingestion and citation verification.\n\n"
        f"{shared_para}</description></item>"
        "<item><title>Episode 2: STT Fallback Required</title>"
        f"<enclosure url='{base_url}/audio/ep_stt.mp3' type='audio/mpeg'/>"
        "<description></description></item>"
        "</channel></rss>"
    ).encode()
    routes["/podcast.xml"] = (200, "application/rss+xml; charset=utf-8", rss_xml)

    audio_gw = _MockAudioGateway()
    dl_gw = _MockAudioDownloadGateway()
    app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        audio_gateway=audio_gw,
        audio_download_gateway=dl_gw,
    )
    context["apps"].append(app)

    state_dir = tmp_path / "state"
    downloads_dir = tmp_path / "downloads"
    state_dir.mkdir(parents=True, exist_ok=True)
    downloads_dir.mkdir(parents=True, exist_ok=True)
    app.workspace_state.sync_state_dir(state_dir)
    app.workspace_state.downloads_dir = downloads_dir

    # Seed a short document with unique named entities so Min Word Count pruning triggers guardrail
    app.workspace_state.extracted_documents.append(
        SourceDocument(
            id="doc_unique_entities",
            title="Dr. Elena Vance Field Memo",
            content=(
                "Dr. Elena Vance discovered Hyperion Array anomalies at CERN Geneva "
                "using CryoCore Sensor Beta."
            ),
            metadata=ContextMetadata(title="Dr. Elena Vance Field Memo", is_local=True),
        )
    )

    def _stt_engine(audio_path: str | Path) -> str:
        return (
            f"{shared_para}\n\n"
            f"Spoken audio synthesis transcript generated via STT for {Path(audio_path).name} "
            "with complete deterministic fallback coverage."
        )

    setattr(app, "_stt_engine", _stt_engine)  # noqa: B010
    sess, page, conn = mount_real_page(app)
    context.update(
        {
            "app": app,
            "sess": sess,
            "page": page,
            "conn": conn,
            "tmp_path": tmp_path,
            "media_feed_url": f"{base_url}/podcast.xml",
            "audio_gw": audio_gw,
        }
    )


@when(
    "tests invoke real Flet widget callbacks for media STT fallback, pruning guardrail override, "
    "and dry-run compaction"
)
def when_invoke_media_pruning_compaction_and_studio(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    _page: ft.Page = context["page"]

    # 1. Sources & Discovery -> Media & Recommender (RSS + STT fallback)
    sources_ws = app._workspaces[WorkspaceName.SOURCES_DISCOVERY.value]  # noqa: SLF001
    sources_root = sources_ws.build()
    select_tab(sources_root, "Media & Recommender")
    _set_textfield(sources_root, "Media / Playlist URL", context["media_feed_url"])
    _select_dropdown(sources_root, "Media Source Type", "rss")
    _set_textfield(sources_root, "Max Media Items", "5")
    _set_textfield(sources_root, "Title Filter Pattern (regex)", "")
    _set_checkbox(sources_root, "Enable Local Audio STT Fallback", value=True)
    _click_button(sources_root, "Expand & Extract Media")
    assert len(app.workspace_state.extracted_documents) == 3, (
        f"Expected 3 extracted documents after media expansion, "
        f"got {len(app.workspace_state.extracted_documents)}; "
        f"last_error={app.workspace_state.last_error!r}"
    )

    # 2. Process & Targets -> Clean, Prune & Cluster (Guardrail block -> force_prune override)
    process_ws = app._workspaces[WorkspaceName.PROCESS_TARGETS.value]  # noqa: SLF001
    process_root = process_ws.build()
    select_tab(process_root, "Clean, Prune & Cluster")
    _set_textfield(process_root, "Min Word Count", "20")
    _set_checkbox(process_root, "Force Prune (override ContentLossGuardrail)", value=False)
    _click_button(process_root, "Apply Pruning & Guardrail")

    context["guardrail_error"] = app.workspace_state.last_error
    context["docs_after_blocked_prune"] = list(app.workspace_state.extracted_documents)
    context["guardrail_ui_texts"] = _all_text_values(process_root)

    _set_checkbox(process_root, "Force Prune (override ContentLossGuardrail)", value=True)
    _click_button(process_root, "Apply Pruning & Guardrail")
    assert len(app.workspace_state.extracted_documents) == 2

    # 3. Process & Targets -> Compact & Merge (Dry-Run Compaction)
    select_tab(process_root, "Compact & Merge")
    _set_checkbox(process_root, "Dry-Run Preview Only", value=True)
    _set_textfield(process_root, "Target Notebook Title", "Media Study Notebook")
    _click_button(process_root, "Preview Compaction")
    context["compaction_ui_texts"] = _all_text_values(process_root)

    # 4. Verify Audio Studio is retired in GUI
    with pytest.raises(ValueError, match="Audio Studio is no longer available in the GUI"):
        app.navigate_to_view(WorkspaceName.AUDIO_STUDIO.value)


@then("extracted transcripts and compacted bundle metrics should render in the control tree")
def then_verify_transcripts_compaction_and_lineage(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]

    # STT fallback transcript extracted to disk & documents
    assert (app.workspace_state.downloads_dir / "ep_stt.mp3").is_file()
    assert (app.workspace_state.downloads_dir / "ep_stt_transcript.txt").is_file()
    joined_docs = "\n".join(d.content for d in app.workspace_state.extracted_documents)
    assert "Spoken audio synthesis transcript generated via STT" in joined_docs

    # Pruning guardrail blocked first, then succeeded with force_prune=True
    guardrail_err = context["guardrail_error"]
    assert guardrail_err is not None
    assert "Content Loss Guardrail" in guardrail_err.title
    assert len(context["docs_after_blocked_prune"]) == 3
    assert any("Content Loss Guardrail" in t for t in context["guardrail_ui_texts"])

    # Dry-run compaction metrics rendered without remote mutation
    compaction_joined = "\n".join(context["compaction_ui_texts"])
    assert "dry_run=True" in compaction_joined
    assert "savings=" in compaction_joined
    assert "bundle_reduction=" in compaction_joined
    assert "remote_synced=False" in compaction_joined


# ---------------------------------------------------------------------------
# Scenario 3: Checkpoint Recovery, State Retry, Config Portability & Diagnostics
# ---------------------------------------------------------------------------


@given(
    "an unmocked NotebookBridgeUniversalApp with an interrupted session checkpoint "
    "and failed state entry"
)
def given_app_with_checkpoint_and_failed_state(context: dict[str, Any], tmp_path: Path) -> None:
    state_dir = (tmp_path / "state").resolve()
    downloads_dir = (tmp_path / "downloads").resolve()
    state_dir.mkdir(parents=True, exist_ok=True)
    downloads_dir.mkdir(parents=True, exist_ok=True)

    # Write PII-containing log to verify DiagnosticExporter scrubs it cleanly
    (state_dir / "errors.log").write_text(
        "2026-12-13 ERROR user alice.dev@example.com failed reading "
        "/home/alice/secrets/report.pdf\n",
        encoding="utf-8",
    )

    # Seed state.json with one synced and one failed entry
    initial_state = IngestionState()
    initial_state.register_source(
        "src_synced",
        ContentHash.from_payload("already synced content"),
        "remote_synced_1",
    )
    initial_state.register_source(
        "src_failed",
        ContentHash.from_payload("failed entry awaiting retry"),
        "",
    )
    repo = AtomicJsonStateRepository(state_dir / "state.json")
    repo.save(initial_state)

    # Seed interrupted checkpoint
    recovery = SessionRecoveryEngine(state_dir / "session_checkpoint.json")
    recovery.create_checkpoint("sess_interrupted", {"target_backend": "Obsidian"})
    recovery.record_progress("sess_interrupted", "prev_doc", "parsed")

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    context["apps"].append(app)
    app.workspace_state.sync_state_dir(state_dir)
    app.workspace_state.downloads_dir = downloads_dir
    app.workspace_state.target_backend = "Obsidian"
    app.workspace_state.target_api_key = "secret_api_token_256"  # pragma: allowlist secret
    app.workspace_state.target_endpoint = "https://alice.dev@example.com/rag"
    app.workspace_state.extracted_documents = [
        SourceDocument(
            id="src_failed",
            title="Failed Recovery Source",
            content="Recovered knowledge payload for retry and Obsidian persistence.",
            metadata=ContextMetadata(title="Failed Recovery Source", is_local=True),
        )
    ]
    app.workspace_state.last_error = FriendlyErrorTranslator.translate(
        RuntimeError("Upload failed for alice.dev@example.com at /home/alice/secrets/report.pdf")
    )

    sess, page, conn = mount_real_page(app)
    context.update(
        {
            "app": app,
            "sess": sess,
            "page": page,
            "conn": conn,
            "state_dir": state_dir,
            "downloads_dir": downloads_dir,
            "recovery": recovery,
            "repo": repo,
        }
    )


@when(
    "tests invoke real Flet widget callbacks to resume the checkpoint, "
    "retry the failed state entry, and export diagnostics"
)
def when_resume_checkpoint_retry_state_and_export_diagnostics(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    downloads_dir: Path = context["downloads_dir"]

    # 1. Monitor & Extract: inspect & resume checkpoint
    monitor_ws = app._workspaces[WorkspaceName.MONITOR_EXTRACT.value]  # noqa: SLF001
    monitor_root = monitor_ws.build()
    select_tab(monitor_root, "Live Monitor & Tray")
    _click_button(monitor_root, "Inspect Checkpoint")
    assert any("sess_interrupted" in t for t in _all_text_values(monitor_root))
    _click_button(monitor_root, "Resume Session")

    # 2. State, Settings & Diagnostics -> State Inspector: filter FAILED, retry, export JSON
    diag_ws = app._workspaces[WorkspaceName.STATE_SETTINGS_DIAGNOSTICS.value]  # noqa: SLF001
    diag_root = diag_ws.build()
    select_tab(diag_root, "State Inspector")
    _select_dropdown(diag_root, "Sync Status Filter", "FAILED")
    filtered_texts = "\n".join(_all_text_values(diag_root))
    assert "src_failed" in filtered_texts
    assert "src_synced" not in filtered_texts

    _click_button(diag_root, "Retry Failed Entries")
    _select_dropdown(diag_root, "Sync Status Filter", "ALL")
    history_path = downloads_dir / "sync_history.json"
    _set_textfield(diag_root, "Sync History Export Path", str(history_path))
    _click_button(diag_root, "Export Sync History JSON")
    context["history_path"] = history_path

    # 3. Settings & Overrides: PII-scrubbed config export, reset, re-import
    select_tab(diag_root, "Settings & Overrides")
    config_path = downloads_dir / "config_overrides.json"
    _set_textfield(diag_root, "Maximum Words Cap (max_words)", "250000")
    _select_dropdown(diag_root, "Log Level", "DEBUG")
    _set_textfield(diag_root, "Config Export/Import Path", str(config_path))
    _click_button(diag_root, "Export Config JSON")

    _click_button(diag_root, "Reset to Defaults")
    assert app.get_config_value("max_words") == 500000
    assert app.get_config_value("log_level") == "INFO"

    _click_button(diag_root, "Import Config JSON")
    assert app.get_config_value("max_words") == 250000
    assert app.get_config_value("log_level") == "DEBUG"
    context["config_path"] = config_path

    # Restore isolated test directories when PII scrubbing redacted user-home temp paths (Windows)
    state_dir: Path = context["state_dir"]
    _set_textfield(diag_root, "State Directory (state_dir)", str(state_dir))
    _set_textfield(diag_root, "Downloads Directory (downloads_dir)", str(downloads_dir))
    assert app.workspace_state.state_dir.resolve() == state_dir.resolve()
    assert app.workspace_state.downloads_dir.resolve() == downloads_dir.resolve()

    # 4. Preflight & Diagnostics: preflight, diagnostics.zip, HelpLinker modal
    select_tab(diag_root, "Preflight & Diagnostics")
    _click_button(diag_root, "Run Preflight Check")
    preflight_texts = _all_text_values(diag_root)
    assert any("Preflight OK" in t for t in preflight_texts), (
        f"Expected 'Preflight OK' in UI texts, got: {preflight_texts!r}; "
        f"last_error={app.workspace_state.last_error!r}"
    )

    _click_button(diag_root, "Export Diagnostics Bundle")
    _select_dropdown(diag_root, "Help Topic", "PREFLIGHT_HEALTH")
    _click_button(diag_root, "View Help")
    help_dialog = next(
        (c for c in walk_controls(page) if isinstance(c, ft.AlertDialog) and c.open),
        None,
    )
    assert isinstance(help_dialog, ft.AlertDialog)
    context["help_dialog_text"] = "\n".join(_all_text_values(help_dialog))
    close_btn = find_button(help_dialog, "Close")
    invoke_control_callback(close_btn, "click")
    assert help_dialog.open is False
    assert page.pop_dialog() is None


@then(
    "checkpoint should purge on completion, state.json should record the synced entry, "
    "and diagnostics.zip should pass PII scrubbing"
)
def then_verify_checkpoint_purged_state_and_diagnostics(context: dict[str, Any]) -> None:
    recovery: SessionRecoveryEngine = context["recovery"]
    repo: AtomicJsonStateRepository = context["repo"]
    downloads_dir: Path = context["downloads_dir"]
    history_path: Path = context["history_path"]
    config_path: Path = context["config_path"]

    # Checkpoint purged on completion
    assert recovery.load_checkpoint() is None

    # state.json persisted retried entry with real Obsidian export path
    persisted = repo.load()
    retried_entry = persisted.get_entry("src_failed")
    assert retried_entry is not None
    assert retried_entry.notebooklm_id
    assert Path(retried_entry.notebooklm_id).is_file()

    # Sync history JSON recorded SUCCESS for src_failed
    assert history_path.is_file()
    history = json.loads(history_path.read_text(encoding="utf-8"))
    assert any(
        item["source_id"] == "src_failed" and item["status"] == "SUCCESS" for item in history
    )

    # Exported config JSON passed PII scrubbing
    raw_cfg = config_path.read_text(encoding="utf-8")
    assert "alice.dev@example.com" not in raw_cfg
    assert "secret_api_token_256" not in raw_cfg
    assert "[REDACTED_EMAIL]" in raw_cfg
    assert "[REDACTED_SECRET]" in raw_cfg

    # diagnostics.zip exists and passes PII scrubbing
    diag_zip = downloads_dir / "diagnostics.zip"
    assert diag_zip.is_file()
    with zipfile.ZipFile(diag_zip, "r") as zf:
        errors_log = zf.read("errors.log").decode("utf-8")
        assert "alice.dev@example.com" not in errors_log
        assert "/home/alice/secrets/report.pdf" not in errors_log
        assert "[REDACTED_EMAIL]" in errors_log
        assert "[REDACTED_PATH]" in errors_log

    # HelpLinker modal opened via page.show_dialog, displayed guide content, and closed cleanly
    dialog_text = context["help_dialog_text"].lower()
    assert "preflight" in dialog_text or "pre-flight" in dialog_text

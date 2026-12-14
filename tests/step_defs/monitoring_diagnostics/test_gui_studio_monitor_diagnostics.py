"""BDD step definitions for Feature 25.5 Audio Studio, Monitor, Tray, State & Diagnostics."""

from __future__ import annotations

import http.server
import json
import threading
import time
import zipfile
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import flet as ft
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.tray_scheduler import (
    TraySchedulerStatus,
    TrayStatusIcon,
)
from notebookbridge.domain.audio_studio import (
    AudioGenerationState,
    AudioOverviewArtifactHandle,
    PodcastHostProfile,
    TranscriptSegment,
)
from notebookbridge.domain.models import (
    ConsolidatedSource,
    ContentHash,
    ContextMetadata,
    SourceDocument,
)
from notebookbridge.domain.state import IngestionState
from notebookbridge.gui.state import FriendlyErrorReport, FriendlyErrorTranslator, WorkspaceName
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.workspaces.state_diagnostics import StateDiagnosticsWorkspace
from notebookbridge.services.notebook_compaction import LocalNotebookExporter
from notebookbridge.services.session_recovery import SessionRecoveryEngine
from notebookbridge.services.validation import PreflightValidator

if TYPE_CHECKING:
    from collections.abc import Callable

scenarios("../../features/monitoring_diagnostics/gui_studio_monitor_diagnostics.feature")


class InMemoryConnection(Connection):
    """Real in-memory Flet Connection for unmocked Session/Page mounting."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[Any] = []
        self.pubsubhub = PubSubHub()

    def send_message(self, message: Any) -> None:
        self.sent.append(message)


def _create_real_flet_session() -> tuple[Session, ft.Page, InMemoryConnection]:
    conn = InMemoryConnection()
    sess = Session(conn)
    return sess, sess.page, conn


def _walk_controls(root: Any) -> list[ft.Control]:
    """Traverse a Flet control tree without mocks."""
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
        for attr in ("content", "title"):
            child = getattr(node, attr, None)
            if child is not None and not isinstance(child, str):
                stack.append(child)
    return visited


def _find_textfield(controls: list[ft.Control], label: str) -> ft.TextField:
    return next(c for c in controls if isinstance(c, ft.TextField) and c.label == label)


def _find_dropdown(controls: list[ft.Control], label: str) -> ft.Dropdown:
    return next(c for c in controls if isinstance(c, ft.Dropdown) and c.label == label)


def _find_checkbox(controls: list[ft.Control], label: str) -> ft.Checkbox:
    return next(c for c in controls if isinstance(c, ft.Checkbox) and c.label == label)


def _find_switch(controls: list[ft.Control], label: str) -> ft.Switch:
    return next(c for c in controls if isinstance(c, ft.Switch) and c.label == label)


def _set_textfield(controls: list[ft.Control], label: str, value: str) -> ft.TextField:
    field = _find_textfield(controls, label)
    field.value = value
    if callable(field.on_change):
        handler = cast("Callable[[ft.Event[ft.TextField]], Any]", field.on_change)
        handler(ft.Event(name="change", control=field, data=value))
    return field


def _select_dropdown(controls: list[ft.Control], label: str, value: str) -> ft.Dropdown:
    dd = _find_dropdown(controls, label)
    dd.value = value
    if callable(dd.on_select):
        handler = cast("Callable[[ft.Event[ft.Dropdown]], Any]", dd.on_select)
        handler(ft.Event(name="select", control=dd, data=value))
    return dd


def _set_switch(controls: list[ft.Control], label: str, *, value: bool) -> ft.Switch:
    sw = _find_switch(controls, label)
    sw.value = value
    if callable(sw.on_change):
        handler = cast("Callable[[ft.Event[ft.Switch]], Any]", sw.on_change)
        handler(ft.Event(name="change", control=sw, data=str(value).lower()))
    return sw


def _click_button(controls: list[ft.Control], label: str) -> None:
    btn = next(
        c
        for c in controls
        if isinstance(c, ft.FilledButton | ft.OutlinedButton | ft.TextButton) and c.content == label
    )
    assert callable(btn.on_click), f"Button {label!r} missing on_click handler"
    handler = cast("Callable[[ft.Event[Any]], Any]", btn.on_click)
    handler(ft.Event(name="click", control=btn))


def _all_texts(controls: list[ft.Control]) -> list[str]:
    return [
        c.value for c in controls if isinstance(c, ft.Text) and isinstance(c.value, str) and c.value
    ]


def _translate_runtime_error(msg: str) -> FriendlyErrorReport:
    return FriendlyErrorTranslator.translate(RuntimeError(msg))


class _MockAudioGateway:
    def __init__(self) -> None:
        self.calls: list[tuple[str, PodcastHostProfile]] = []

    def trigger_audio_overview(
        self,
        notebook_id: str,
        host_profile: PodcastHostProfile,
    ) -> AudioOverviewArtifactHandle:
        self.calls.append((notebook_id, host_profile))
        return AudioOverviewArtifactHandle(
            artifact_id="art-gui-255",
            notebook_id=notebook_id,
            host_profile=host_profile,
            state=AudioGenerationState.COMPLETED,
            audio_url="http://127.0.0.1:0/audio.mp3",
            generation_time_seconds=0.1,
        )


class _MockAudioDownloadGateway:
    def download_audio_and_transcript(
        self,
        handle: AudioOverviewArtifactHandle,
        target_dir: Path,
    ) -> tuple[Path, Path, list[TranscriptSegment]]:
        audio_path = target_dir / f"{handle.artifact_id}.mp3"
        transcript_path = target_dir / f"{handle.artifact_id}_transcript.txt"
        audio_path.write_bytes(b"ID3-AUDIO-BYTES")
        segments = [
            TranscriptSegment(
                speaker="Host A",
                start_time_seconds=0.0,
                end_time_seconds=8.0,
                text="NotebookBridge unifies universal ingestion and citation verification.",
            ),
            TranscriptSegment(
                speaker="Host B",
                start_time_seconds=8.0,
                end_time_seconds=15.0,
                text="Unanchored remark without source backing.",
            ),
        ]
        transcript_path.write_text("\n".join(s.text for s in segments), encoding="utf-8")
        return audio_path, transcript_path, segments


def _start_session_health_server() -> tuple[http.server.ThreadingHTTPServer, int]:
    def _handle_get(handler: http.server.BaseHTTPRequestHandler) -> None:
        if handler.path.startswith("/expired"):
            handler.send_response(302)
            handler.send_header("Location", "https://accounts.google.com/ServiceLogin")
            handler.end_headers()
            return
        handler.send_response(200)
        handler.send_header("Content-Type", "text/plain")
        handler.end_headers()
        handler.wfile.write(b"OK")

    def _silence_log(
        _handler: http.server.BaseHTTPRequestHandler,
        format: str,  # noqa: A002
        *args: Any,
    ) -> None:
        _ = (format, args)

    handler_cls = cast(
        "type[http.server.BaseHTTPRequestHandler]",
        type(
            "_Handler",
            (http.server.BaseHTTPRequestHandler,),
            {"do_GET": _handle_get, "log_message": _silence_log},
        ),
    )
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    port = int(server.server_address[1])
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


# --- Scenario 1: Audio Studio & Citation Lineage ---


@given('a mock AudioGateway and source documents in the "Audio Studio" workspace')
def given_audio_studio_workspace(context: dict[str, Any], tmp_path: Path) -> None:
    audio_gw = _MockAudioGateway()
    dl_gw = _MockAudioDownloadGateway()
    app = NotebookBridgeUniversalApp(
        form_factor="DESKTOP",
        audio_gateway=audio_gw,
        audio_download_gateway=dl_gw,
    )
    app.workspace_state.sync_state_dir(tmp_path / "state")
    app.workspace_state.downloads_dir = tmp_path / "downloads"
    app.workspace_state.downloads_dir.mkdir(parents=True, exist_ok=True)
    app.workspace_state.extracted_documents = [
        SourceDocument(
            id="doc_arch",
            title="Architecture Overview",
            content="NotebookBridge unifies universal ingestion and citation verification.",
            metadata=ContextMetadata(title="Architecture Overview", is_local=True),
        )
    ]

    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    app.navigate_to_view(WorkspaceName.AUDIO_STUDIO.value)
    assert sess.get_page_patch() is not None

    context["app"] = app
    context["sess"] = sess
    context["page"] = page
    context["audio_gw"] = audio_gw


@when(
    "the user configures a PodcastHostProfile, triggers Audio Overview generation, "
    "downloads artifacts, and runs citation verification"
)
def when_run_audio_studio_and_citation(context: dict[str, Any]) -> None:
    page: ft.Page = context["page"]
    controls = _walk_controls(page)

    _set_textfield(controls, "Notebook ID", "nb-studio-255")
    _set_textfield(controls, "Host Focus Prompt", "Compare ingestion targets and citation checks")
    _select_dropdown(controls, "Host Tone", "deep_dive")

    # Verify positive-integer field.error validation on Target Length (minutes)
    length_field = _set_textfield(controls, "Target Length (minutes)", "-5")
    _click_button(controls, "Generate Audio Overview")
    assert length_field.error is not None

    _set_textfield(controls, "Target Length (minutes)", "12")
    assert length_field.error is None
    _set_textfield(controls, "Language", "fr")

    _click_button(controls, "Generate Audio Overview")
    _set_textfield(controls, "Minimum Confidence", "0.2")
    _click_button(controls, "Verify Citation Lineage")


@then(
    "AudioStudioService, AudioDownloaderService, and CitationVerificationService "
    "should display artifact paths and verified lineage edges"
)
def then_verify_audio_and_lineage(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    audio_gw: _MockAudioGateway = context["audio_gw"]

    assert len(audio_gw.calls) == 1
    nb_id, profile = audio_gw.calls[0]
    assert nb_id == "nb-studio-255"
    assert profile.focus_prompt == "Compare ingestion targets and citation checks"
    assert profile.tone == "deep_dive"
    assert profile.target_length_minutes == 12
    assert profile.language == "fr"

    assert len(app.workspace_state.audio_artifacts) == 1
    artifact = app.workspace_state.audio_artifacts[0]
    assert Path(artifact.audio_path).exists()
    assert Path(artifact.transcript_path).exists()

    joined = "\n".join(_all_texts(_walk_controls(page)))
    assert artifact.audio_path in joined
    assert "src-doc_arch" in joined
    assert "tx-0" in joined
    assert "direct_match" in joined


# --- Scenario 2: Monitor, Checkpoint Recovery & Tray Scheduler ---


@given(
    "a configured pipeline with SessionRecoveryEngine checkpoint data and "
    'TrayScheduler in "Monitor & Extract"'
)
def given_monitor_with_checkpoint_and_tray(context: dict[str, Any], tmp_path: Path) -> None:
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    state_dir = tmp_path / "state"
    downloads_dir = tmp_path / "downloads"
    state_dir.mkdir(parents=True, exist_ok=True)
    downloads_dir.mkdir(parents=True, exist_ok=True)
    app.workspace_state.sync_state_dir(state_dir)
    app.workspace_state.downloads_dir = downloads_dir
    app.workspace_state.target_backend = "Obsidian"

    src_file = tmp_path / "monitor_doc.txt"
    src_file.write_text("Live monitor and checkpoint verification document.", encoding="utf-8")
    app.workspace_state.merge_candidates(
        [
            {
                "id": "mon_doc_1",
                "title": "Monitor Doc 1",
                "file_type": "txt",
                "word_count": 6,
                "selected": True,
                "path_or_url": str(src_file),
            }
        ]
    )

    recovery = SessionRecoveryEngine(state_dir / "session_checkpoint.json")
    recovery.create_checkpoint("sess_preexisting", {"target_backend": "Obsidian"})
    recovery.record_progress("sess_preexisting", "prev_doc", "parsed")

    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    app.navigate_to_view(WorkspaceName.MONITOR_EXTRACT.value)
    assert sess.get_page_patch() is not None

    context["app"] = app
    context["sess"] = sess
    context["page"] = page
    context["recovery"] = recovery


@when(
    "the user inspects checkpoint state, resumes or runs an ingestion job, "
    "and toggles TrayScheduler"
)
def when_inspect_checkpoint_run_job_and_toggle_tray(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    controls = _walk_controls(page)

    _click_button(controls, "Inspect Checkpoint")
    inspected_texts = "\n".join(_all_texts(_walk_controls(page)))
    assert "sess_preexisting" in inspected_texts
    context["inspected_texts"] = inspected_texts

    # Resume session runs pipeline to completion & purges checkpoint
    _click_button(controls, "Resume Session")

    # Toggle TrayScheduler controls
    _click_button(controls, "Start Tray")
    scheduler = getattr(app, "_tray_scheduler", None)
    adapter = getattr(app, "_tray_adapter", None)
    assert scheduler is not None
    assert adapter is not None
    context["status_after_start"] = scheduler.status

    _click_button(controls, "Pause Tray")
    deadline = time.monotonic() + 1.0
    while scheduler.is_syncing and time.monotonic() < deadline:
        time.sleep(0.005)
    context["status_after_pause"] = scheduler.status
    context["icon_after_pause"] = adapter.current_status_icon

    _click_button(controls, "Trigger Now")
    deadline = time.monotonic() + 2.0
    while scheduler.sync_count == 0 and time.monotonic() < deadline:
        time.sleep(0.01)
    context["sync_count_after_trigger"] = scheduler.sync_count
    context["tooltip_after_trigger"] = adapter.get_tooltip_text()

    app.coordinator.shutdown()


@then(
    "HardenedEventHub should stream 0 to 100 percent progress updates "
    "and SystemTrayAdapter should reflect status transitions"
)
def then_verify_event_stream_and_tray(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    recovery: SessionRecoveryEngine = context["recovery"]

    assert app.get_job_progress() == 100
    assert app.get_stage_status_label() == "Ingestion complete"
    assert recovery.load_checkpoint() is None

    events = app.coordinator.event_hub.get_recent_events(limit=50)
    progress_vals = [
        int(ev.payload["progress"])
        for ev in events
        if "progress" in ev.payload and isinstance(ev.payload["progress"], int)
    ]
    assert progress_vals
    assert progress_vals[-1] == 100
    assert any(ev.event_type == "pipeline_completed" for ev in events)

    assert context["status_after_start"] == TraySchedulerStatus.RUNNING
    assert context["status_after_pause"] == TraySchedulerStatus.PAUSED
    assert context["icon_after_pause"] == TrayStatusIcon.PAUSED
    assert context["sync_count_after_trigger"] >= 1
    assert "Synced:" in context["tooltip_after_trigger"]

    joined = "\n".join(_all_texts(_walk_controls(page)))
    assert "pipeline_completed" in joined


# --- Scenario 3: LocalNotebookExporter ---


@given("a TargetProvider containing remote notebook sources and a target output directory")
def given_notebook_sources_and_output_dir(context: dict[str, Any], tmp_path: Path) -> None:
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    out_dir = tmp_path / "extracted_md"
    shared_para = " ".join(["Redundant shared paragraph across remote notebook sources."] * 4)
    docs = [
        SourceDocument(
            id="remote_1",
            title="Remote Source 1",
            content=f"{shared_para}\n\nUnique insight one for extraction.",
            metadata=ContextMetadata(
                source_url="https://example.com/remote1",
                title="Remote Source 1",
                file_format="text/markdown",
            ),
        ),
        SourceDocument(
            id="remote_2",
            title="Remote Source 2",
            content=f"{shared_para}\n\nUnique insight two for extraction.",
            metadata=ContextMetadata(
                source_url="https://example.com/remote2",
                title="Remote Source 2",
                file_format="text/markdown",
            ),
        ),
    ]
    exporter = LocalNotebookExporter()
    exporter.compaction_engine.register_notebook("ResearchNB", docs)
    cast("Any", app)._notebook_exporter = exporter  # noqa: SLF001
    app.workspace_state.extracted_documents = docs

    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    app.navigate_to_view(WorkspaceName.MONITOR_EXTRACT.value)
    assert sess.get_page_patch() is not None

    context["app"] = app
    context["sess"] = sess
    context["page"] = page
    context["out_dir"] = out_dir


@when(
    'the user executes notebook extraction with inline compaction enabled from "Monitor & Extract"'
)
def when_execute_notebook_extraction(context: dict[str, Any]) -> None:
    page: ft.Page = context["page"]
    out_dir: Path = context["out_dir"]
    controls = _walk_controls(page)

    _set_textfield(controls, "Notebook Name or ID", "ResearchNB")
    _set_textfield(controls, "Export Output Directory", str(out_dir))
    compact_chk = _find_checkbox(controls, "Enable Inline Compaction (--compact)")
    compact_chk.value = True
    _set_textfield(controls, "Compaction Max Words", "5000")
    _click_button(controls, "Extract Notebook to Markdown")


@then("LocalNotebookExporter should write YAML-enriched compacted Markdown files to disk")
def then_verify_extracted_yaml_markdown(context: dict[str, Any]) -> None:
    out_dir: Path = context["out_dir"]
    md_files = list(out_dir.glob("*.md"))
    assert len(md_files) >= 1
    body = md_files[0].read_text(encoding="utf-8")
    assert body.startswith("---\n")
    assert 'title: "' in body
    assert "Unique insight one for extraction." in body
    assert "Unique insight two for extraction." in body
    # Shared paragraph deduplicated once by inline compaction
    assert body.count("Redundant shared paragraph across remote notebook sources.") == 4


# --- Scenario 4: State Inspector ---


@given(
    'an IngestionState with synced and failed entries loaded into "State, Settings & Diagnostics"'
)
def given_ingestion_state_with_failed_and_synced(context: dict[str, Any], tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    downloads_dir = tmp_path / "downloads"
    state_dir.mkdir(parents=True, exist_ok=True)
    downloads_dir.mkdir(parents=True, exist_ok=True)

    state = IngestionState()
    state.register_source("src_ok", ContentHash.from_payload("synced payload"), "remote_ok_1")
    state.register_source("src_fail", ContentHash.from_payload("failed payload"), "")
    repo = AtomicJsonStateRepository(state_dir / "state.json")
    repo.save(state)

    retried_ids: list[str] = []

    def _retry_handler(source_id: str) -> str:
        retried_ids.append(source_id)
        return f"retried_{source_id}"

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    app.workspace_state.sync_state_dir(state_dir)
    app.workspace_state.downloads_dir = downloads_dir
    app.workspace_state.extracted_documents = [
        SourceDocument(id="src_ok", title="Synced Doc", content="synced payload words"),
        SourceDocument(id="src_fail", title="Failed Doc", content="failed payload words here"),
    ]
    cast("Any", app)._retry_handler = _retry_handler  # noqa: SLF001

    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    app.navigate_to_view("State Inspector")
    assert sess.get_page_patch() is not None

    context["app"] = app
    context["sess"] = sess
    context["page"] = page
    context["repo"] = repo
    context["retried_ids"] = retried_ids
    context["history_path"] = downloads_dir / "sync_history.json"


@when('the user filters by "FAILED", retries failed entries, and exports sync history JSON')
def when_filter_retry_and_export_history(context: dict[str, Any]) -> None:
    page: ft.Page = context["page"]
    controls = _walk_controls(page)

    _select_dropdown(controls, "Sync Status Filter", "FAILED")
    filtered_texts = "\n".join(_all_texts(_walk_controls(page)))
    assert "src_fail" in filtered_texts
    assert "src_ok" not in filtered_texts

    _click_button(controls, "Retry Failed Entries")
    _select_dropdown(controls, "Sync Status Filter", "ALL")
    _set_textfield(controls, "Sync History Export Path", str(context["history_path"]))
    _click_button(controls, "Export Sync History JSON")


@then(
    "SourceInspectorDashboard should update state entries via AtomicJsonStateRepository "
    "and export valid JSON history"
)
def then_verify_state_persisted_and_history_exported(context: dict[str, Any]) -> None:
    repo: AtomicJsonStateRepository = context["repo"]
    history_path: Path = context["history_path"]

    assert context["retried_ids"] == ["src_fail"]
    persisted = repo.load()
    entry = persisted.get_entry("src_fail")
    assert entry is not None
    assert entry.notebooklm_id == "retried_src_fail"

    assert history_path.exists()
    history_data = json.loads(history_path.read_text(encoding="utf-8"))
    assert isinstance(history_data, list)
    assert any(
        item["source_id"] == "src_fail" and item["status"] == "SUCCESS" for item in history_data
    )

    # Also verify _provider_retry resolves ConsolidatedSource bundles from consolidated_bundles
    bundle_downloads = history_path.parent / "bundle_retry"
    bundle_state_dir = history_path.parent / "bundle_state"
    bundle_downloads.mkdir(parents=True, exist_ok=True)
    bundle_state_dir.mkdir(parents=True, exist_ok=True)
    bundle_content = "Consolidated bundle body text for Obsidian retry upload."
    bundle_hash = ContentHash.from_payload(bundle_content)
    bundle = ConsolidatedSource(
        id="bundle_retry_1",
        title="Bundle Retry Note",
        content=bundle_content,
        source_ids=("src_a",),
        composite_hash=bundle_hash,
    )
    bundle_state = IngestionState()
    bundle_state.register_source("bundle_retry_1", bundle_hash, "")
    AtomicJsonStateRepository(bundle_state_dir / "state.json").save(bundle_state)

    bundle_app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    bundle_app.workspace_state.sync_state_dir(bundle_state_dir)
    bundle_app.workspace_state.downloads_dir = bundle_downloads
    bundle_app.workspace_state.target_backend = "Obsidian"
    bundle_app.workspace_state.consolidated_bundles = [bundle]
    ws = StateDiagnosticsWorkspace(bundle_app)
    tree = ws.build()
    _click_button(_walk_controls(tree), "Retry Failed Entries")

    vault_files = list((bundle_downloads / "obsidian_vault").rglob("*.md"))
    assert vault_files
    assert bundle_content in vault_files[0].read_text(encoding="utf-8")


# --- Scenario 5: Config Portability & Preflight Session Health ---


@given(
    "custom configuration overrides and a local HTTP session health fixture in "
    '"State, Settings & Diagnostics"'
)
def given_overrides_and_session_health_fixture(context: dict[str, Any], tmp_path: Path) -> None:
    server, port = _start_session_health_server()
    context["http_server"] = server
    context["port"] = port

    user_data_dir = tmp_path / "pw_profile"
    user_data_dir.mkdir(parents=True, exist_ok=True)
    (user_data_dir / "cookies.json").write_text(
        '[{"name": "SID", "value": "cookie_255"}]',
        encoding="utf-8",
    )

    state_dir = tmp_path / "custom_state"
    downloads_dir = tmp_path / "custom_downloads"
    state_dir.mkdir(parents=True, exist_ok=True)
    downloads_dir.mkdir(parents=True, exist_ok=True)

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    app.workspace_state.sync_state_dir(state_dir)
    app.workspace_state.downloads_dir = downloads_dir
    app.workspace_state.target_api_key = "super_secret_key_999"  # pragma: allowlist secret
    app.workspace_state.target_endpoint = "https://alice@example.com/api"
    app.update_config_override("state_dir", str(state_dir))
    app.update_config_override("max_words", 123456)
    app.update_config_override("log_level", "DEBUG")
    app.update_config_override("auto_compaction", value=False)
    app.update_config_override("target_backend", "LocalRAG")

    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    app.navigate_to_view("Settings & Overrides")
    assert sess.get_page_patch() is not None

    context["app"] = app
    context["sess"] = sess
    context["page"] = page
    context["user_data_dir"] = user_data_dir
    context["config_path"] = downloads_dir / "config_overrides.json"


@when(
    "the user exports PII-scrubbed config JSON, resets defaults, re-imports the config, "
    "and runs PreflightValidator session health check"
)
def when_export_reset_import_and_check_session(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    server: http.server.ThreadingHTTPServer = context["http_server"]
    port: int = context["port"]
    controls = _walk_controls(page)

    try:
        # Verify positive-integer field.error validation and control identity preservation
        max_words_field = _find_textfield(controls, "Maximum Words Cap (max_words)")
        settings_status = next(
            c for c in controls if isinstance(c, ft.Text) and c.value == "Settings synchronized."
        )
        _set_textfield(controls, "Maximum Words Cap (max_words)", "-10")
        assert max_words_field.error is not None
        assert max_words_field is _find_textfield(
            _walk_controls(page), "Maximum Words Cap (max_words)"
        )
        _set_textfield(controls, "Maximum Words Cap (max_words)", "123456")
        assert max_words_field.error is None

        _set_textfield(controls, "Config Export/Import Path", str(context["config_path"]))
        _click_button(controls, "Export Config JSON")
        assert "Exported PII-scrubbed config" in str(settings_status.value)

        _click_button(controls, "Reset to Defaults")
        assert app.get_config_value("max_words") == 500000
        assert app.get_config_value("log_level") == "INFO"
        assert "reset to defaults" in str(settings_status.value).lower()
        assert max_words_field is _find_textfield(
            _walk_controls(page), "Maximum Words Cap (max_words)"
        )

        # Invalid max_words in imported JSON must set field.error and surface an error status
        bad_cfg_path = context["config_path"].parent / "bad_config.json"
        bad_cfg_path.write_text(json.dumps({"max_words": -99}), encoding="utf-8")
        _set_textfield(controls, "Config Export/Import Path", str(bad_cfg_path))
        _click_button(controls, "Import Config JSON")
        assert max_words_field.error is not None
        assert "Imported configuration overrides" not in str(settings_status.value)

        # Re-import valid exported config using same control instances (no page rebuild needed)
        _set_textfield(controls, "Config Export/Import Path", str(context["config_path"]))
        _click_button(controls, "Import Config JSON")
        assert max_words_field.error is None
        assert "Imported configuration overrides" in str(settings_status.value)
        assert max_words_field is _find_textfield(
            _walk_controls(page), "Maximum Words Cap (max_words)"
        )
        assert settings_status in _walk_controls(page)

        # Run PreflightValidator.check_session_health against local HTTP fixture
        _set_textfield(controls, "Session Health Endpoint", f"http://127.0.0.1:{port}/ok")
        _set_textfield(controls, "Playwright User Data Dir", str(context["user_data_dir"]))
        _click_button(controls, "Check Session Health")

        redirect_res = PreflightValidator().check_session_health(
            endpoint=f"http://127.0.0.1:{port}/expired",
            user_data_dir=context["user_data_dir"],
            timeout=1.0,
        )
        context["redirect_res"] = redirect_res
    finally:
        server.shutdown()
        server.server_close()


@then(
    "exported config should contain zero raw PII, overrides should restore cleanly, "
    "and preflight metrics should render"
)
def then_verify_config_portability_and_session_metrics(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    config_path: Path = context["config_path"]

    raw_exported = config_path.read_text(encoding="utf-8")
    assert "alice@example.com" not in raw_exported
    assert "super_secret_key_999" not in raw_exported
    assert "[REDACTED_EMAIL]" in raw_exported
    assert "[REDACTED_SECRET]" in raw_exported

    assert app.get_config_value("max_words") == 123456
    assert app.get_config_value("log_level") == "DEBUG"
    assert app.get_config_value("auto_compaction") is False
    assert app.get_config_value("target_backend") == "LocalRAG"

    redirect_res = context["redirect_res"]
    assert redirect_res.is_valid is False
    assert redirect_res.metrics["status_code"] == 302
    assert redirect_res.metrics["redirected"] is True
    assert "ServiceLogin" in str(redirect_res.metrics["redirect_location"])

    joined = "\n".join(_all_texts(_walk_controls(page)))
    assert "status_code=200" in joined
    assert "latency_ms=" in joined
    assert "redirected=False" in joined


# --- Scenario 6: Diagnostic Bundle, GitHub Bug Reporter & Help Modal ---


@given('a simulated error message with PII email/path strings in "State, Settings & Diagnostics"')
def given_simulated_pii_error_in_diagnostics(context: dict[str, Any], tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    downloads_dir = tmp_path / "downloads"
    state_dir.mkdir(parents=True, exist_ok=True)
    downloads_dir.mkdir(parents=True, exist_ok=True)

    err_log = state_dir / "errors.log"
    err_log.write_text(
        "2026-12-13 ERROR user bob.smith@example.com failed reading /home/bob/private/file.pdf\n",
        encoding="utf-8",
    )

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    app.workspace_state.sync_state_dir(state_dir)
    app.workspace_state.downloads_dir = downloads_dir
    app.workspace_state.last_error = _translate_runtime_error(
        "Upload failed for bob.smith@example.com at /home/bob/private/file.pdf"
    )

    opened_urls: list[str] = []
    cast("Any", app)._browser_opener = lambda url: opened_urls.append(url) or True  # noqa: SLF001

    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    app.navigate_to_view("Diagnostics")
    assert sess.get_page_patch() is not None

    context["app"] = app
    context["sess"] = sess
    context["page"] = page
    context["downloads_dir"] = downloads_dir
    context["opened_urls"] = opened_urls


@when(
    "the user generates a diagnostic zip bundle, triggers 1-click GitHub bug report, "
    "and opens a HelpTopic modal"
)
def when_generate_diag_bug_report_and_help(context: dict[str, Any]) -> None:
    page: ft.Page = context["page"]
    controls = _walk_controls(page)

    _click_button(controls, "Export Diagnostics Bundle")
    _click_button(controls, "Report Bug on GitHub")
    _select_dropdown(controls, "Help Topic", "PREFLIGHT_HEALTH")
    _click_button(controls, "View Help")

    dialog = page.pop_dialog()
    context["help_dialog"] = dialog
    _click_button(controls, "Open Help in Browser")


@then(
    "DiagnosticExporter should create a PII-scrubbed zip, GitHubBugReporter should build a "
    "markmaxey/notebookbridge issue URL, and HelpLinker should display guide content"
)
def then_verify_diag_zip_bug_url_and_help(context: dict[str, Any]) -> None:
    page: ft.Page = context["page"]
    downloads_dir: Path = context["downloads_dir"]

    diag_zip = downloads_dir / "diagnostics.zip"
    assert diag_zip.exists()
    with zipfile.ZipFile(diag_zip, "r") as zf:
        errors_log = zf.read("errors.log").decode("utf-8")
        assert "bob.smith@example.com" not in errors_log
        assert "/home/bob/private/file.pdf" not in errors_log
        assert "[REDACTED_EMAIL]" in errors_log
        assert "[REDACTED_PATH]" in errors_log

    joined = "\n".join(_all_texts(_walk_controls(page)))
    assert "https://github.com/markmaxey/notebookbridge/issues/new?" in joined
    assert "bob.smith@example.com" not in joined
    assert "/home/bob/private/file.pdf" not in joined

    dialog = context["help_dialog"]
    assert isinstance(dialog, ft.AlertDialog)
    dialog_texts = "\n".join(_all_texts(_walk_controls(dialog))).lower()
    assert "preflight" in dialog_texts or "pre-flight" in dialog_texts

    assert any(isinstance(svc, ft.UrlLauncher) for svc in page.services)
    assert context["opened_urls"]
    assert "USER_GUIDE.md#preflight-health-checks" in context["opened_urls"][0]

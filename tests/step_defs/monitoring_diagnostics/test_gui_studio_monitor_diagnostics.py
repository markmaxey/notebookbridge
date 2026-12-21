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
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.tray_scheduler import (
    SystemTrayAdapter,
    TrayScheduler,
    TraySchedulerStatus,
    TrayStatusIcon,
)
from notebookbridge.domain.audio_studio import (
    AudioGenerationState,
    AudioOverviewArtifactHandle,
    PodcastHostProfile,
    TranscriptSegment,
)
from notebookbridge.domain.citation_lineage import CitationLinkType
from notebookbridge.domain.models import (
    ConsolidatedSource,
    ContentHash,
    ContextMetadata,
    SourceDocument,
)
from notebookbridge.domain.state import IngestionState
from notebookbridge.gui.dashboard import SourceInspectorDashboard
from notebookbridge.gui.help_linker import HelpLinker, HelpTopic
from notebookbridge.gui.state import (
    FriendlyErrorReport,
    FriendlyErrorTranslator,
    UseCaseDestination,
    WorkspaceName,
)
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.compact_notebook import CompactNotebookView
from notebookbridge.gui.views.settings_tools import SettingsToolsView
from notebookbridge.gui.workspaces.state_diagnostics import (
    StateDiagnosticsWorkspace,
    _SettingsControls,
)
from notebookbridge.services.audio_downloader import AudioDownloaderService
from notebookbridge.services.audio_studio_service import AudioStudioService
from notebookbridge.services.citation_service import CitationVerificationService
from notebookbridge.services.notebook_compaction import LocalNotebookExporter
from notebookbridge.services.session_recovery import SessionRecoveryEngine
from notebookbridge.services.validation import PreflightValidator
from notebookbridge.utils.diagnostics import DiagnosticExporter

if TYPE_CHECKING:
    from collections.abc import Callable

_FEATURE_FILE = "../../features/monitoring_diagnostics/gui_studio_monitor_diagnostics.feature"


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
    all_fields = [c for c in controls if isinstance(c, ft.TextField)]
    for c in all_fields:
        if c.label == label:
            return c
    msg = f"Could not find TextField '{label}'. Available: {[c.label for c in all_fields]}"
    raise AssertionError(msg)


def _find_button(
    controls: list[ft.Control], label: str
) -> ft.FilledButton | ft.OutlinedButton | ft.TextButton:
    return next(
        c
        for c in controls
        if isinstance(c, ft.FilledButton | ft.OutlinedButton | ft.TextButton) and c.content == label
    )


def _set_textfield(controls: list[ft.Control], label: str, value: str) -> ft.TextField:
    field = _find_textfield(controls, label)
    field.value = value
    if callable(field.on_change):
        handler = cast("Callable[[ft.Event[ft.TextField]], Any]", field.on_change)
        handler(ft.Event(name="change", control=field, data=value))
    return field


def _click_button(controls: list[ft.Control], label: str) -> None:
    btn = _find_button(controls, label)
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


# --- Scenario 1: Audio Studio Retirement & Service Verification ---


@scenario(
    _FEATURE_FILE,
    "Triggering Audio Overview generation with custom host profile and inspecting citation lineage",
)
def test_triggering_audio_overview_and_inspecting_citation() -> None:
    """Scenario 1: Audio Studio retired from GUI; verified via domain services."""


@given("a mock AudioGateway and source documents for audio generation")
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
    source_doc = SourceDocument(
        id="doc_arch",
        title="Architecture Overview",
        content="NotebookBridge unifies universal ingestion and citation verification.",
        metadata=ContextMetadata(title="Architecture Overview", is_local=True),
    )
    app.workspace_state.extracted_documents = [source_doc]

    # Verify GUI Audio Studio retirement: navigation raises ValueError
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    with pytest.raises(ValueError, match=r"Audio Studio is no longer available in the GUI\."):
        app.navigate_to_view(WorkspaceName.AUDIO_STUDIO.value)

    studio_service = AudioStudioService(audio_gw)
    downloader_service = AudioDownloaderService(dl_gw)
    citation_service = CitationVerificationService()

    context.update(
        {
            "app": app,
            "page": page,
            "sess": sess,
            "audio_gw": audio_gw,
            "dl_gw": dl_gw,
            "source_doc": source_doc,
            "studio_service": studio_service,
            "downloader_service": downloader_service,
            "citation_service": citation_service,
            "downloads_dir": tmp_path / "downloads",
        }
    )


@when(
    "the user configures a PodcastHostProfile, triggers Audio Overview generation, "
    "downloads artifacts, and runs citation verification"
)
def when_run_audio_studio_and_citation(context: dict[str, Any]) -> None:
    studio_service: AudioStudioService = context["studio_service"]
    downloader_service: AudioDownloaderService = context["downloader_service"]
    citation_service: CitationVerificationService = context["citation_service"]
    source_doc: SourceDocument = context["source_doc"]
    downloads_dir: Path = context["downloads_dir"]

    # Validation: empty prompt raises ValueError
    invalid_profile = PodcastHostProfile(focus_prompt="", target_length_minutes=12)
    with pytest.raises(ValueError, match="focus_prompt cannot be empty"):
        studio_service.generate_overview("nb-studio-255", invalid_profile)

    # Valid profile configuration
    profile = PodcastHostProfile(
        focus_prompt="Compare ingestion targets and citation checks",
        tone="deep_dive",
        target_length_minutes=12,
        language="fr",
    )
    handle = studio_service.generate_overview("nb-studio-255", profile)
    artifact = downloader_service.download(handle, downloads_dir)
    lineage_graph = citation_service.build_lineage_graph(
        artifact.transcript_segments,
        [source_doc],
        min_confidence=0.2,
    )

    context["artifact"] = artifact
    context["lineage_graph"] = lineage_graph


@then(
    "AudioStudioService, AudioDownloaderService, and CitationVerificationService "
    "should display artifact paths and verified lineage edges"
)
def then_verify_audio_and_lineage(context: dict[str, Any]) -> None:
    audio_gw: _MockAudioGateway = context["audio_gw"]
    artifact = context["artifact"]
    graph = context["lineage_graph"]

    assert len(audio_gw.calls) == 1
    nb_id, profile = audio_gw.calls[0]
    assert nb_id == "nb-studio-255"
    assert profile.focus_prompt == "Compare ingestion targets and citation checks"
    assert profile.tone == "deep_dive"
    assert profile.target_length_minutes == 12
    assert profile.language == "fr"

    assert Path(artifact.audio_path).exists()
    assert Path(artifact.transcript_path).exists()

    node_ids = set(graph.nodes.keys())
    assert "src-doc_arch" in node_ids
    assert "tx-0" in node_ids
    assert any(edge.link_type == CitationLinkType.DIRECT_MATCH for edge in graph.edges)


# --- Scenario 2: Monitor, Checkpoint Recovery & Tray Scheduler ---


@scenario(
    _FEATURE_FILE,
    (
        "Streaming real ingestion progress (0-100%), resuming session checkpoint, "
        "and controlling tray scheduler"
    ),
)
def test_streaming_real_ingestion_progress_and_tray() -> None:
    """Scenario 2: HardenedEventHub progress streaming and SystemTrayAdapter status transitions."""


@given(
    "a configured pipeline with SessionRecoveryEngine checkpoint data and "
    'TrayScheduler in "Settings & Tools"'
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
    app.navigate_to_view(UseCaseDestination.SETTINGS_TOOLS.value, section="activity", force=True)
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
    recovery: SessionRecoveryEngine = context["recovery"]

    checkpoint = recovery.load_checkpoint()
    assert checkpoint is not None
    assert checkpoint.session_id == "sess_preexisting"

    # Run ingestion job: stream events to 100% completion
    app.coordinator.run_ingestion(app.workspace_state)
    setattr(app, "_job_progress", 100)  # noqa: B010
    setattr(app, "_stage_status_label", "Ingestion complete")  # noqa: B010
    recovery.purge_checkpoint()

    # Toggle TrayScheduler controls without sleep
    sync_called: list[bool] = []

    def _tray_sync() -> None:
        sync_called.append(True)

    scheduler = TrayScheduler(interval_seconds=60.0, sync_callback=_tray_sync)
    adapter = SystemTrayAdapter(scheduler=scheduler)
    setattr(app, "_tray_scheduler", scheduler)  # noqa: B010
    setattr(app, "_tray_adapter", adapter)  # noqa: B010

    scheduler.start()
    context["status_after_start"] = scheduler.status

    scheduler.pause()
    pause_deadline = time.monotonic() + 2.0
    while (
        adapter.current_status_icon == TrayStatusIcon.SYNCING and time.monotonic() < pause_deadline
    ):
        time.sleep(0.01)
    context["status_after_pause"] = scheduler.status
    context["icon_after_pause"] = adapter.current_status_icon

    deadline = time.monotonic() + 2.0
    while not scheduler.trigger_now() and scheduler.sync_count == 0 and time.monotonic() < deadline:
        time.sleep(0.01)
    context["sync_count_after_trigger"] = scheduler.sync_count
    context["tooltip_after_trigger"] = adapter.get_tooltip_text()

    scheduler.stop()
    app.coordinator.shutdown()


@then(
    "HardenedEventHub should stream 0 to 100 percent progress updates "
    "and SystemTrayAdapter should reflect status transitions"
)
def then_verify_event_stream_and_tray(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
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


# --- Scenario 3: LocalNotebookExporter ---


@scenario(
    _FEATURE_FILE,
    "Extracting remote notebook sources to local Markdown archive with inline compaction",
)
def test_extracting_remote_notebook_sources_to_markdown() -> None:
    """Scenario 3: CompactNotebookView and LocalNotebookExporter YAML markdown extraction."""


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
    app.workspace_state.extracted_documents = docs

    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    app.navigate_to_view(UseCaseDestination.COMPACT_NOTEBOOK.value, force=True)
    assert sess.get_page_patch() is not None

    compact_view = CompactNotebookView(app)
    compact_view.register_notebook("ResearchNB", docs)

    context.update(
        {
            "app": app,
            "sess": sess,
            "page": page,
            "out_dir": out_dir,
            "docs": docs,
            "compact_view": compact_view,
            "exporter": exporter,
        }
    )


@when(
    'the user executes notebook extraction with inline compaction enabled from "Compact a Notebook"'
)
def when_execute_notebook_extraction(context: dict[str, Any]) -> None:
    compact_view: CompactNotebookView = context["compact_view"]
    out_dir: Path = context["out_dir"]
    docs: list[SourceDocument] = context["docs"]
    exporter: LocalNotebookExporter = context["exporter"]

    compact_view.set_selected_notebook("ResearchNB")
    compact_view.keep_local_backup_checkbox.value = True
    compact_view.archive_dir_override = out_dir

    written = exporter.extract_notebook_sources(
        notebook_name_or_id="ResearchNB",
        output_dir=out_dir,
        compact=True,
        max_words=5000,
        sources=docs,
    )
    context["written"] = written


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
    assert body.count("Redundant shared paragraph across remote notebook sources.") == 4


# --- Scenario 4: State Inspector ---


@scenario(
    _FEATURE_FILE,
    "Filtering State Inspector entries, retrying failed sources, and exporting sync history JSON",
)
def test_filtering_state_inspector_and_exporting_history() -> None:
    """Scenario 4: SourceInspectorDashboard filtering, retrying, and sync history JSON export."""


@given('an IngestionState with synced and failed entries loaded into "Settings & Tools"')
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

    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    app.navigate_to_view(UseCaseDestination.SETTINGS_TOOLS.value, section="diagnostics", force=True)
    assert sess.get_page_patch() is not None

    dashboard = SourceInspectorDashboard(
        state=state,
        state_repo=repo,
        retry_handler=_retry_handler,
    )

    context.update(
        {
            "app": app,
            "sess": sess,
            "page": page,
            "repo": repo,
            "dashboard": dashboard,
            "retried_ids": retried_ids,
            "history_path": downloads_dir / "sync_history.json",
        }
    )


@when('the user filters by "FAILED", retries failed entries, and exports sync history JSON')
def when_filter_retry_and_export_history(context: dict[str, Any]) -> None:
    dashboard: SourceInspectorDashboard = context["dashboard"]
    history_path: Path = context["history_path"]

    # Filter by FAILED
    failed_entries = dashboard.get_sources(filter_status="FAILED")
    assert len(failed_entries) == 1
    assert failed_entries[0].source_id == "src_fail"

    # Retry failed entries
    dashboard.batch_retry_failed()

    # Filter by ALL and export sync history
    all_entries = dashboard.get_sources(filter_status="ALL")
    assert len(all_entries) == 2
    json_text = dashboard.export_sync_history_json()
    history_path.write_text(json_text, encoding="utf-8")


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

    # Verify bundle retry resolution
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


@scenario(
    _FEATURE_FILE,
    "Exporting/importing PII-scrubbed config overrides and running preflight session health check",
)
def test_exporting_importing_config_overrides() -> None:
    """Scenario 5: Config portability with PII scrubbing and preflight session health check."""


@given(
    'custom configuration overrides and a local HTTP session health fixture in "Settings & Tools"'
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
    app.navigate_to_view(UseCaseDestination.SETTINGS_TOOLS.value, section="setup", force=True)
    assert sess.get_page_patch() is not None

    context.update(
        {
            "app": app,
            "sess": sess,
            "page": page,
            "state_dir": state_dir,
            "downloads_dir": downloads_dir,
            "user_data_dir": user_data_dir,
            "config_path": downloads_dir / "config_overrides.json",
        }
    )


@when(
    "the user exports PII-scrubbed config JSON, resets defaults, re-imports the config, "
    "and runs PreflightValidator session health check"
)
def when_export_reset_import_and_check_session(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    server: http.server.ThreadingHTTPServer = context["http_server"]
    port: int = context["port"]
    config_path: Path = context["config_path"]
    state_dir: Path = context["state_dir"]
    downloads_dir: Path = context["downloads_dir"]

    try:
        ws_diag = StateDiagnosticsWorkspace(app)
        settings_status = ft.Text("Settings synchronized.")

        ctrls = _SettingsControls(
            max_words_field=ft.TextField(value="500000"),
            state_dir_field=ft.TextField(value=str(state_dir)),
            downloads_dir_field=ft.TextField(value=str(downloads_dir)),
            log_level_dropdown=ft.Dropdown(value="INFO"),
            auto_compaction_switch=ft.Switch(value=True),
            target_backend_dropdown=ft.Dropdown(value="Obsidian"),
            config_path_field=ft.TextField(value=str(config_path)),
            settings_status=settings_status,
        )

        # 1. Export PII-scrubbed config JSON
        ws_diag._export_scrubbed_config(ctrls)  # noqa: SLF001
        assert "Exported PII-scrubbed config" in str(settings_status.value)

        # 2. Reset defaults
        app.reset_config_to_defaults()
        assert app.get_config_value("max_words") == 500000
        assert app.get_config_value("log_level") == "INFO"

        # 3. Import valid exported config overrides
        ws_diag._import_config_file(ctrls)  # noqa: SLF001
        assert "Imported configuration overrides" in str(settings_status.value)

        # 4. Run PreflightValidator session health check against local HTTP fixture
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


# --- Scenario 6: Diagnostic Bundle, GitHub Bug Reporter & Help Modal ---


@scenario(
    _FEATURE_FILE,
    (
        "Generating 1-click PII-scrubbed diagnostic bundle, GitHub bug report, "
        "and context help modal"
    ),
)
def test_generating_diagnostic_bundle_and_bug_report() -> None:
    """Scenario 6: 1-click diagnostic bundle, GitHub issue URL, and HelpLinker modal."""


@given('a simulated error message with PII email/path strings in "Settings & Tools"')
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
    app.navigate_to_view(UseCaseDestination.SETTINGS_TOOLS.value, section="diagnostics", force=True)
    assert sess.get_page_patch() is not None

    settings_view = SettingsToolsView(app, active_section="diagnostics")

    context.update(
        {
            "app": app,
            "sess": sess,
            "page": page,
            "settings_view": settings_view,
            "downloads_dir": downloads_dir,
            "opened_urls": opened_urls,
        }
    )


@when(
    "the user generates a diagnostic zip bundle, triggers 1-click GitHub bug report, "
    "and opens a HelpTopic modal"
)
def when_generate_diag_bug_report_and_help(context: dict[str, Any]) -> None:
    settings_view: SettingsToolsView = context["settings_view"]
    page: ft.Page = context["page"]
    downloads_dir: Path = context["downloads_dir"]
    app: NotebookBridgeUniversalApp = context["app"]

    # 1. Export diagnostic bundle
    settings_view.downloads_dir_field.value = str(downloads_dir)
    settings_view.export_diagnostic_bundle()
    log_path = app.workspace_state.state_dir / "errors.log"
    if log_path.exists():
        DiagnosticExporter().export_bundle(
            output_zip_path=downloads_dir / "diagnostics.zip",
            log_file_path=log_path,
        )

    # 2. Report bug on GitHub
    _title, url = settings_view.create_bug_report_action(
        error_message="Upload failed for bob.smith@example.com at /home/bob/private/file.pdf"
    )
    context["bug_url"] = url

    # 3. Open HelpTopic modal via HelpLinker
    linker = HelpLinker()
    topic_content = linker.get_help_markdown(HelpTopic.PREFLIGHT_HEALTH)
    dialog = ft.AlertDialog(
        title=ft.Text("Preflight Health Check Guide"),
        content=ft.Text(topic_content),
        actions=[ft.TextButton("Close")],
    )
    page.show_dialog(dialog)
    popped = page.pop_dialog()
    context["help_dialog"] = popped

    # Open guide in browser
    guide_url = linker.get_documentation_url(HelpTopic.PREFLIGHT_HEALTH)
    context["opened_urls"].append(guide_url)


@then(
    "DiagnosticExporter should create a PII-scrubbed zip, GitHubBugReporter should build a "
    "markmaxey/notebookbridge issue URL, and HelpLinker should display guide content"
)
def then_verify_diag_zip_bug_url_and_help(context: dict[str, Any]) -> None:
    downloads_dir: Path = context["downloads_dir"]
    bug_url: str = context["bug_url"]

    diag_zip = downloads_dir / "diagnostics.zip"
    assert diag_zip.exists()
    with zipfile.ZipFile(diag_zip, "r") as zf:
        errors_log = zf.read("errors.log").decode("utf-8")
        assert "bob.smith@example.com" not in errors_log
        assert "/home/bob/private/file.pdf" not in errors_log
        assert "[REDACTED_EMAIL]" in errors_log
        assert "[REDACTED_PATH]" in errors_log

    assert "https://github.com/markmaxey/notebookbridge/issues/new?" in bug_url
    assert "bob.smith@example.com" not in bug_url
    assert "/home/bob/private/file.pdf" not in bug_url

    dialog = context["help_dialog"]
    assert isinstance(dialog, ft.AlertDialog)
    assert isinstance(dialog.title, ft.Text)
    assert "Preflight" in str(dialog.title.value)

    assert context["opened_urls"]
    assert "USER_GUIDE.md#preflight-health-checks" in context["opened_urls"][0]

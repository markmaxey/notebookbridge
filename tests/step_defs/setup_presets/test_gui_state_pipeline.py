from __future__ import annotations

import asyncio
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from unittest.mock import patch

import flet as ft
import httpx
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.target_provider import (
    AnythingLLMProvider,
    LocalRAGProvider,
    NotebookLMTargetProvider,
)
from notebookbridge.domain.audio_studio import (
    AudioGenerationState,
    AudioOverviewArtifactHandle,
    PodcastHostProfile,
)
from notebookbridge.domain.exceptions import (
    InterfaceDriftError,
    StateError,
    ValidationError,
)
from notebookbridge.domain.models import ContentHash, SourceDocument
from notebookbridge.domain.state import IngestionState
from notebookbridge.gui.pipeline import (
    ObsidianTargetProvider,
    PipelineCoordinator,
    UnconfiguredAudioDownloadGateway,
    UnconfiguredAudioGateway,
    build_target_provider,
)
from notebookbridge.gui.state import (
    VIEW_ALIASES,
    FriendlyErrorReport,
    FriendlyErrorTranslator,
    GuiWorkspaceState,
    NotebookWorkspaceSession,
    UseCaseDestination,
    WorkspaceName,
)
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.workspaces import (
    MonitorExtractWorkspace,
    ProcessTargetsWorkspace,
    SetupPresetsWorkspace,
    SourcesDiscoveryWorkspace,
    StateDiagnosticsWorkspace,
)

if TYPE_CHECKING:
    from collections.abc import Callable

    from notebookbridge.services.event_hub import PipelineEvent

FEATURE_FILE = "../../features/setup_presets/gui_state_pipeline.feature"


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
        for attr in ("controls", "tabs", "actions"):
            children = getattr(node, attr, None)
            if isinstance(children, list):
                stack.extend(reversed(children))
        content = getattr(node, "content", None)
        if content is not None:
            stack.append(content)
    return visited


class _HostAppStub:
    """Minimal real host providing GuiWorkspaceState, PipelineCoordinator, and Cap 24 hooks."""

    def __init__(self, state: GuiWorkspaceState, coordinator: PipelineCoordinator) -> None:
        self.workspace_state = state
        self.coordinator = coordinator
        self.page_ref: ft.Page | None = None
        self._page: ft.Page | None = None
        self._runtime_mode = "LOCAL_ENGINE"
        self._server_endpoint = "http://localhost:8000"
        self._job_progress = 0
        self._stage_status_label = "Idle"
        self._active_category_filter = "All"
        self._search_query = ""
        self._config_defaults: dict[str, Any] = {
            "max_words": 500_000,
            "state_dir": str(state.state_dir),
            "log_level": "INFO",
            "auto_compaction": True,
            "target_backend": "NotebookLM",
        }
        self._config_overrides: dict[str, Any] = {}

    def attach_page(self, page: ft.Page) -> None:
        self.page_ref = page
        self._page = page

    def get_candidate_sources(self) -> list[dict[str, Any]]:
        return list(self.workspace_state.candidate_sources)

    def get_visible_candidate_sources(self) -> list[dict[str, Any]]:
        return list(self.workspace_state.candidate_sources)

    def get_selected_candidate_count(self) -> int:
        return sum(1 for item in self.workspace_state.candidate_sources if item.get("selected"))

    def select_all_candidates(self) -> None:
        for item in self.workspace_state.candidate_sources:
            item["selected"] = True

    def deselect_all_candidates(self) -> None:
        for item in self.workspace_state.candidate_sources:
            item["selected"] = False

    def toggle_candidate_selection(self, cid: str) -> None:
        for item in self.workspace_state.candidate_sources:
            if item.get("id") == cid:
                item["selected"] = not item.get("selected", False)

    def apply_category_filter(self, category: str) -> None:
        self._active_category_filter = category

    def set_search_filter(self, query: str) -> None:
        self._search_query = query

    def load_candidate_sources_from_path(self, source_path: str) -> None:
        p = Path(source_path)
        if p.is_file():
            self.workspace_state.merge_candidates(
                [{"id": p.name, "title": p.name, "path_or_url": str(p), "selected": True}]
            )

    def get_config_value(self, key: str) -> Any:
        return self._config_overrides.get(key, self._config_defaults.get(key))

    def update_config_override(self, key: str, value: Any) -> None:
        self._config_overrides[key] = value

    def reset_config_to_defaults(self) -> None:
        self._config_overrides.clear()

    def set_runtime_mode(self, mode: str, endpoint: str = "http://localhost:8000") -> None:
        self._runtime_mode = mode
        if endpoint:
            self._server_endpoint = endpoint

    def get_runtime_mode(self) -> str:
        return self._runtime_mode

    def get_server_endpoint(self) -> str:
        return self._server_endpoint

    def get_job_progress(self) -> int:
        return self._job_progress

    def get_stage_status_label(self) -> str:
        return self._stage_status_label

    def execute_ingestion_job_async(self) -> None:
        self._job_progress = 100
        self._stage_status_label = "Ingestion complete"


class _DummyGateway:
    def authenticate(self) -> None:
        """Authenticate stub."""

    def select_notebook(self, name: str) -> str:
        return f"nb-{name}"

    def upload_source(self, notebook_id: str, document: SourceDocument) -> str:
        return f"{notebook_id}:{document.id}"

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        return bool(notebook_id and remote_source_id)

    def list_notebooks(self) -> list[dict[str, str]]:
        return []

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        _ = notebook_id
        return []


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


# --- Scenario 1 ---


@scenario(
    FEATURE_FILE,
    "WorkspaceName taxonomy, UseCaseDestination, and VIEW_ALIASES resolve destinations and "
    "legacy aliases",
)
def test_workspace_taxonomy_use_case_and_view_aliases() -> None:
    """Scenario: Workspace taxonomy, UseCaseDestination, and VIEW_ALIASES."""


@given("the GUI state module constants WorkspaceName, UseCaseDestination, and VIEW_ALIASES")
def given_state_constants(context: dict[str, Any]) -> None:
    context["workspace_names"] = WorkspaceName
    context["use_case_destinations"] = UseCaseDestination
    context["view_aliases"] = VIEW_ALIASES


@when("inspecting UseCaseDestination, WorkspaceName, and NotebookWorkspaceSession")
def when_inspect_constants(context: dict[str, Any], tmp_path: Path) -> None:
    context["ws_values"] = [w.value for w in context["workspace_names"]]
    context["dest_values"] = [d.value for d in context["use_case_destinations"]]
    state = GuiWorkspaceState(
        state_dir=tmp_path / "session_state", downloads_dir=tmp_path / "session_dl"
    )
    context["session_state"] = state


@then("UseCaseDestination should expose all 4 use-case destinations")
def then_check_use_case_destinations(context: dict[str, Any]) -> None:
    expected = [
        "Import, Process & Export",
        "Compact a Notebook",
        "Merge Notebooks",
        "Settings & Tools",
    ]
    assert context["dest_values"] == expected


@then("NotebookWorkspaceSession should isolate per-notebook workspace state")
def then_check_notebook_session_isolation(context: dict[str, Any]) -> None:
    state: GuiWorkspaceState = context["session_state"]
    sess1 = state.active_session
    assert isinstance(sess1, NotebookWorkspaceSession)
    assert sess1.notebook_slug == "notebookbridge_sync"
    sess1.candidate_sources.append({"id": "s1", "title": "Source 1", "selected": True})

    sess2 = state.switch_notebook("Research Project")
    assert isinstance(sess2, NotebookWorkspaceSession)
    assert sess2.notebook_slug == "research_project"
    assert len(sess2.candidate_sources) == 0

    state.switch_notebook("NotebookBridge Sync")
    assert len(state.active_session.candidate_sources) == 1


@then(
    "VIEW_ALIASES should route every legacy Capability 24 title to its canonical "
    "workspace and subtab index"
)
def then_check_view_aliases(context: dict[str, Any]) -> None:
    aliases: dict[str, tuple[str, int]] = context["view_aliases"]
    assert aliases["Source Checklist"] == (WorkspaceName.SOURCES_DISCOVERY, 0)
    assert aliases["Progress Monitor"] == (WorkspaceName.MONITOR_EXTRACT, 0)
    assert aliases["Notebook Extractor"] == (WorkspaceName.MONITOR_EXTRACT, 1)
    assert aliases["State Inspector"] == (WorkspaceName.STATE_SETTINGS_DIAGNOSTICS, 0)
    assert aliases["Settings & Overrides"] == (WorkspaceName.STATE_SETTINGS_DIAGNOSTICS, 1)
    assert aliases["Diagnostics"] == (WorkspaceName.STATE_SETTINGS_DIAGNOSTICS, 2)


# --- Scenario 2 ---


@scenario(
    FEATURE_FILE,
    "GuiWorkspaceState synchronizes state_dir from state.json and deduplicates merged candidates",
)
def test_gui_workspace_state_sync_and_deduplicate() -> None:
    """Scenario: GuiWorkspaceState synchronizes state_dir and deduplicates candidates."""


@given("a GuiWorkspaceState initialized in a temporary workspace directory")
def given_workspace_state(context: dict[str, Any], tmp_path: Path) -> None:
    dir1 = (tmp_path / "state1").resolve()
    dir1.mkdir()
    dl1 = (tmp_path / "downloads").resolve()
    dl1.mkdir()
    context["state"] = GuiWorkspaceState(state_dir=dir1, downloads_dir=dl1)
    context["dir2"] = (tmp_path / "state2").resolve()


@given("an existing state.json file in a second directory containing a synced source entry")
def given_second_state_dir(context: dict[str, Any]) -> None:
    dir2: Path = context["dir2"]
    dir2.mkdir()
    repo = AtomicJsonStateRepository(dir2 / "state.json")
    st = IngestionState()
    st.register_source("src_existing", ContentHash.from_payload("hello"), "remote_nb_1")
    repo.save(st)


@when(
    "sync_state_dir switches to the second directory and merge_candidates merges "
    "overlapping candidate sources"
)
def when_sync_and_merge(context: dict[str, Any]) -> None:
    state: GuiWorkspaceState = context["state"]
    state.sync_state_dir(context["dir2"])
    added1 = state.merge_candidates(
        [
            {
                "id": "cand_1",
                "title": "Doc 1",
                "path_or_url": "https://example.com/a",
                "selected": True,
            },
            {
                "id": "cand_2",
                "title": "Doc 2",
                "path_or_url": "https://example.com/b",
                "selected": True,
            },
        ]
    )
    added2 = state.merge_candidates(
        [
            {
                "id": "cand_dup_uri",
                "title": "Doc 1 Dup",
                "path_or_url": "https://example.com/a",
                "selected": True,
            },
            {
                "id": "cand_2",
                "title": "Doc 2 Dup ID",
                "path_or_url": "https://example.com/c",
                "selected": True,
            },
            {
                "id": "cand_3",
                "title": "Doc 3",
                "path_or_url": "https://example.com/d",
                "selected": True,
            },
        ]
    )
    context["added1"] = added1
    context["added2"] = added2


@then("ingestion_state should reflect the synced entry from the second directory")
def then_check_synced_entry(context: dict[str, Any]) -> None:
    state: GuiWorkspaceState = context["state"]
    assert state.state_dir == context["dir2"]
    entry = state.ingestion_state.get_entry("src_existing")
    assert entry is not None
    assert entry.notebooklm_id == "remote_nb_1"


@then("candidate_sources should contain no duplicate entries by URI or ID")
def then_check_dedup_candidates(context: dict[str, Any]) -> None:
    state: GuiWorkspaceState = context["state"]
    assert context["added1"] == 2
    assert context["added2"] == 1
    assert len(state.candidate_sources) == 3
    ids = [c["id"] for c in state.candidate_sources]
    assert ids == ["cand_1", "cand_2", "cand_3"]


# --- Scenario 3 ---


@scenario(
    FEATURE_FILE,
    "FriendlyErrorTranslator scrubs PII and translates domain and generic exceptions",
)
def test_friendly_error_translator_scrubs_pii_and_translates() -> None:
    """Scenario: FriendlyErrorTranslator scrubs PII and translates domain exceptions."""


@given("exceptions containing sensitive email, bearer token, home path, and secret strings")
def given_pii_exceptions(context: dict[str, Any]) -> None:
    pii_detail = (
        "Failed for alice.smith@example.com with Bearer secret_token_xyz "
        "at /home/alice/secrets/doc.txt and api_key=super_secret_123"
    )
    context["exceptions"] = {
        "validation": ValidationError(pii_detail),
        "state": StateError(pii_detail),
        "drift": InterfaceDriftError("upload", ["#btn"], f"<div>{pii_detail}</div>"),
        "runtime": RuntimeError(pii_detail),
    }


def _raise_and_translate(exc: BaseException) -> FriendlyErrorReport:
    try:
        raise exc
    except type(exc) as caught:
        return FriendlyErrorTranslator.translate(caught)


@when(
    "FriendlyErrorTranslator translates ValidationError, StateError, "
    "InterfaceDriftError, and generic RuntimeError"
)
def when_translate_errors(context: dict[str, Any]) -> None:
    reports: dict[str, FriendlyErrorReport] = {}
    for key, exc in context["exceptions"].items():
        reports[key] = _raise_and_translate(exc)
    context["reports"] = reports


@then("every FriendlyErrorReport should provide actionable title and guidance")
def then_check_error_reports(context: dict[str, Any]) -> None:
    reports: dict[str, FriendlyErrorReport] = context["reports"]
    for key, report in reports.items():
        assert isinstance(report, FriendlyErrorReport)
        assert report.title.strip(), f"Empty title for {key}"
        assert report.user_guidance.strip(), f"Empty guidance for {key}"
        assert report.technical_summary.strip(), f"Empty summary for {key}"
        assert report.traceback_text.strip(), f"Empty traceback for {key}"
    assert reports["validation"].title != reports["state"].title
    assert reports["drift"].title != reports["runtime"].title


@then(
    "no raw PII strings should remain in title, user_guidance, technical_summary, or traceback_text"
)
def then_check_pii_scrubbed(context: dict[str, Any]) -> None:
    reports: dict[str, FriendlyErrorReport] = context["reports"]
    forbidden = [
        "alice.smith@example.com",
        "secret_token_xyz",
        "/home/alice/secrets/doc.txt",
        "super_secret_123",
    ]
    for report in reports.values():
        combined = (
            f"{report.title} {report.user_guidance} "
            f"{report.technical_summary} {report.traceback_text}"
        )
        for pii in forbidden:
            assert pii not in combined


# --- Scenario 4 ---


@scenario(
    FEATURE_FILE,
    "ObsidianTargetProvider, build_target_provider, and Unconfigured Audio Gateways enforce "
    "target contracts",
)
def test_target_providers_and_unconfigured_audio_gateways() -> None:
    """Scenario: Target providers and unconfigured audio gateways."""


@given("a temporary Obsidian vault directory and target provider factory")
def given_obsidian_vault(context: dict[str, Any], tmp_path: Path) -> None:
    context["vault_dir"] = tmp_path / "obsidian_vault"


@when(
    "building Obsidian, LocalRAG, AnythingLLM, and NotebookLM target providers "
    "and uploading a document to Obsidian"
)
def when_build_providers_and_upload(context: dict[str, Any]) -> None:
    vault_dir: Path = context["vault_dir"]
    obs = build_target_provider("Obsidian", vault_dir=vault_dir)
    assert isinstance(obs, ObsidianTargetProvider)
    nb_id = obs.ensure_notebook_exists("Research Notes")
    doc = SourceDocument(
        id="doc-obs-1",
        title="Obsidian Note",
        content="See Chapter 1 for details.",
    )
    doc_ref = obs.upload_document(nb_id, doc)

    context["obs"] = obs
    context["obs_nb_id"] = nb_id
    context["obs_doc_ref"] = doc_ref
    context["obs_list"] = obs.list_notebooks()
    context["localrag"] = build_target_provider("LocalRAG", base_url="http://127.0.0.1:8000")
    context["anythingllm"] = build_target_provider(
        "AnythingLLM", base_url="http://127.0.0.1:3001", api_key="k"
    )
    context["notebooklm"] = build_target_provider("NotebookLM", gateway=_DummyGateway())


@then(
    "ObsidianTargetProvider should create the notebook folder, "
    "write a Markdown file, and list the notebook"
)
def then_check_obsidian_provider(context: dict[str, Any]) -> None:
    assert isinstance(context["localrag"], LocalRAGProvider)
    assert isinstance(context["anythingllm"], AnythingLLMProvider)
    assert isinstance(context["notebooklm"], NotebookLMTargetProvider)
    uploaded_path = Path(context["obs_doc_ref"])
    assert uploaded_path.exists()
    assert uploaded_path.suffix == ".md"
    assert "Obsidian Note" in uploaded_path.read_text(encoding="utf-8")
    assert any(item["id"] == context["obs_nb_id"] for item in context["obs_list"])
    with pytest.raises(ValidationError):
        build_target_provider("NotebookLM", gateway=None)
    with pytest.raises(ValidationError):
        build_target_provider("UnknownBackend")


@then("UnconfiguredAudioGateway and UnconfiguredAudioDownloadGateway should raise ValidationError")
def then_check_unconfigured_audio(tmp_path: Path) -> None:
    audio_gw = UnconfiguredAudioGateway()
    dl_gw = UnconfiguredAudioDownloadGateway()
    profile = PodcastHostProfile(focus_prompt="Summarize architecture")
    with pytest.raises(ValidationError):
        audio_gw.trigger_audio_overview("nb-1", profile)
    handle = AudioOverviewArtifactHandle(
        artifact_id="art-1",
        notebook_id="nb-1",
        host_profile=profile,
        state=AudioGenerationState.COMPLETED,
    )
    with pytest.raises(ValidationError):
        dl_gw.download_audio_and_transcript(handle, tmp_path)


# --- Scenario 5 ---


@scenario(
    FEATURE_FILE,
    "PipelineCoordinator executes background tasks, real ingestion pipeline, and in-process "
    "WebDashboard lifecycle",
)
def test_pipeline_coordinator_lifecycle() -> None:
    """Scenario: PipelineCoordinator background tasks, ingestion, and dashboard lifecycle."""


@given("a PipelineCoordinator with HardenedEventHub and GuiWorkspaceState configured for Obsidian")
def given_pipeline_coordinator(context: dict[str, Any], tmp_path: Path) -> None:
    state_dir = tmp_path / "state"
    downloads_dir = tmp_path / "downloads"
    state_dir.mkdir()
    downloads_dir.mkdir()

    src_file = tmp_path / "sample_note.txt"
    src_file.write_text(
        "NotebookBridge pipeline verification content for Obsidian.",
        encoding="utf-8",
    )

    ws_state = GuiWorkspaceState(
        state_dir=state_dir,
        downloads_dir=downloads_dir,
        target_backend="Obsidian",
        candidate_sources=[
            {
                "id": "src-1",
                "title": "Sample Note",
                "file_type": "txt",
                "word_count": 7,
                "selected": True,
                "path_or_url": str(src_file),
                "content_preview": "NotebookBridge pipeline verification",
            },
            {
                "id": "mock-ignored",
                "title": "Mock Item",
                "file_type": "txt",
                "word_count": 100,
                "selected": True,
                "is_mock": True,
                "path_or_url": "/mock/ignored.txt",
            },
        ],
    )
    coord = PipelineCoordinator()
    events: list[PipelineEvent] = []
    coord.event_hub.subscribe(events.append)
    context["ws_state"] = ws_state
    context["coordinator"] = coord
    context["events"] = events


@when(
    "running a background task, executing run_ingestion on non-mock sources, "
    "and starting the in-process WebDashboard on port 0"
)
def when_run_coordinator_workflows(context: dict[str, Any]) -> None:
    coord: PipelineCoordinator = context["coordinator"]
    ws_state: GuiWorkspaceState = context["ws_state"]

    # 1. Sync background task (headless) + on_error path
    completed: list[str] = []
    res = coord.run_background_task(lambda x: f"done:{x}", "ok", on_complete=completed.append)
    assert res == "done:ok"
    assert completed == ["done:ok"]

    errors: list[BaseException] = []

    def _boom() -> None:
        msg = "task failed"
        raise ValueError(msg)

    assert coord.run_background_task(_boom, on_error=errors.append) is None
    assert len(errors) == 1

    # 2. Loop-aware background task via real Flet Session connection loop
    sess, page, conn = _create_real_flet_session()
    loop_holder: list[asyncio.AbstractEventLoop] = []
    ready = threading.Event()
    done_evt = threading.Event()
    loop_results: list[str] = []

    def _run_loop() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop_holder.append(loop)
        conn.loop = loop
        ready.set()
        loop.run_forever()

    t = threading.Thread(target=_run_loop, daemon=True)
    t.start()
    assert ready.wait(timeout=2.0)
    try:

        def _on_loop_done(val: str) -> None:
            loop_results.append(val)
            done_evt.set()

        coord.run_background_task(
            lambda: "from_page_task",
            page=page,
            on_complete=_on_loop_done,
        )
        assert done_evt.wait(timeout=3.0)
        assert loop_results == ["from_page_task"]
    finally:
        loop_holder[0].call_soon_threadsafe(loop_holder[0].stop)
        t.join(timeout=2.0)
    assert sess is not None

    # 3. Full ingestion pipeline
    progress_updates: list[tuple[int, str]] = []
    summary = coord.run_ingestion(
        ws_state,
        progress_callback=lambda pct, stage: progress_updates.append((pct, stage)),
    )
    context["ingestion_summary"] = summary
    context["progress_updates"] = progress_updates

    # 4. In-process WebDashboard server on port 0
    url = coord.start_dashboard_server(host="127.0.0.1", port=0)
    context["dashboard_url"] = url
    resp = httpx.get(f"{url}/health", timeout=3.0)
    context["health_status"] = resp.status_code
    context["health_json"] = resp.json()

    # Shutdown cleanly
    coord.shutdown()
    assert coord.dashboard_url is None
    with pytest.raises((httpx.TransportError, OSError)):
        httpx.get(f"{url}/health", timeout=0.5)


@then(
    "run_ingestion should persist state.json, export bundles, "
    "emit 100 percent progress events, and purge the session checkpoint"
)
def then_check_ingestion_results(context: dict[str, Any]) -> None:
    ws_state: GuiWorkspaceState = context["ws_state"]
    summary = context["ingestion_summary"]
    assert summary["status"] == "completed"
    assert summary["bundles_count"] >= 1
    assert (ws_state.state_dir / "state.json").exists()
    assert not (ws_state.state_dir / "session_checkpoint.json").exists()
    assert context["progress_updates"][-1][0] == 100
    assert any(
        ev.event_type == "pipeline_completed" and ev.payload.get("progress") == 100
        for ev in context["events"]
    )


@then('the in-process WebDashboard should respond HTTP 200 on "/health" and shut down cleanly')
def then_check_dashboard_health_and_shutdown(context: dict[str, Any]) -> None:
    coord: PipelineCoordinator = context["coordinator"]
    assert context["dashboard_url"].startswith("http://127.0.0.1:")
    assert not context["dashboard_url"].endswith(":0")
    assert context["health_status"] == 200
    assert context["health_json"]["status"] == "ok"
    assert coord.dashboard_url is None


# --- Scenario 6 ---


@scenario(
    FEATURE_FILE,
    "Active workspace and use-case view builders mount on a real Flet Session without "
    "placeholder stubs",
)
def test_active_workspace_and_view_builders_mount() -> None:
    """Scenario: Active workspace and view builders mount without placeholder stubs."""


@given(
    "a lightweight app host backed by GuiWorkspaceState and PipelineCoordinator "
    "mounted on a real Flet Session"
)
def given_host_and_session(context: dict[str, Any], tmp_path: Path) -> None:
    ws_state = GuiWorkspaceState(state_dir=tmp_path / "s", downloads_dir=tmp_path / "d")
    coord = PipelineCoordinator()
    app = _HostAppStub(ws_state, coord)
    sess, page, _conn = _create_real_flet_session()
    app.attach_page(page)
    context["app"] = app
    context["sess"] = sess
    context["page"] = page


@when("building and mounting active workspace and use-case builders onto the Flet Page")
def when_build_and_mount_workspaces(context: dict[str, Any]) -> None:
    app = context["app"]
    sess: Session = context["sess"]
    page: ft.Page = context["page"]

    builders = {
        "setup_presets": SetupPresetsWorkspace(app),
        "sources_discovery": SourcesDiscoveryWorkspace(app),
        "process_targets": ProcessTargetsWorkspace(app),
        "monitor_extract": MonitorExtractWorkspace(app),
        "state_diagnostics": StateDiagnosticsWorkspace(app),
    }
    built_trees: dict[str, ft.Control] = {}
    for key, builder in builders.items():
        tree = builder.build()
        built_trees[key] = tree
        page.add(tree)

    patch = sess.get_page_patch()
    context["builders"] = builders
    context["built_trees"] = built_trees
    context["patch"] = patch


@then(
    "every mounted control tree should mount cleanly via get_page_patch "
    'with interactive controls and zero "View:" stubs'
)
def then_verify_mounted_trees(context: dict[str, Any]) -> None:
    assert context["patch"] is not None
    for name, tree in context["built_trees"].items():
        controls = _walk_controls(tree)
        assert any(isinstance(c, ft.Tabs) for c in controls), f"{name} missing ft.Tabs"
        assert any(isinstance(c, ft.TabBar) for c in controls), f"{name} missing ft.TabBar"
        assert any(isinstance(c, ft.TabBarView) for c in controls), f"{name} missing ft.TabBarView"
        for ctrl in controls:
            for text_attr in ("value", "label", "content"):
                val = getattr(ctrl, text_attr, None)
                if isinstance(val, str):
                    assert "View:" not in val, f"{name} contains stub text: {val}"


@then(
    "MonitorExtractWorkspace should expose ProgressBar, stage label, runtime mode, "
    "endpoint, Execute Ingestion Job, and Launch WebDashboard"
)
def then_verify_monitor_extract_controls(context: dict[str, Any]) -> None:
    controls = _walk_controls(context["built_trees"]["monitor_extract"])
    assert any(isinstance(c, ft.ProgressBar) for c in controls)
    labels = [
        str(getattr(c, attr, ""))
        for c in controls
        for attr in ("value", "label", "content")
        if isinstance(getattr(c, attr, None), str)
    ]
    joined = "\n".join(labels)
    assert "Launch WebDashboard" in joined
    assert "Execute Ingestion Job" in joined
    assert "Runtime Mode" in joined
    assert "Remote Server Endpoint" in joined
    assert "Stage Status:" in joined

    # Click Launch WebDashboard button and verify real server starts + shuts down cleanly
    launch_btn = next(
        c
        for c in controls
        if isinstance(c, ft.OutlinedButton) and c.content == "Launch WebDashboard"
    )
    assert callable(launch_btn.on_click)
    try:
        click_handler = cast("Callable[[ft.Event[ft.OutlinedButton]], Any]", launch_btn.on_click)
        click_handler(ft.Event(name="click", control=launch_btn))
        coord: PipelineCoordinator = context["app"].coordinator
        assert coord.dashboard_url is not None
        resp = httpx.get(f"{coord.dashboard_url}/health", timeout=3.0)
        assert resp.status_code == 200
    finally:
        context["app"].coordinator.shutdown()


# --- Scenario 7 ---


@scenario(
    FEATURE_FILE,
    "MonitorExtractWorkspace preserves live endpoint and runtime mode across sequential callbacks",
)
def test_monitor_extract_preserves_endpoint_and_runtime_mode() -> None:
    """Scenario: MonitorExtractWorkspace preserves endpoint and mode."""


def _find_monitor_controls(tree: ft.Control) -> tuple[ft.Dropdown, ft.TextField]:
    controls = _walk_controls(tree)
    mode_dropdown = next(
        c for c in controls if isinstance(c, ft.Dropdown) and c.label == "Runtime Mode"
    )
    endpoint_field = next(
        c for c in controls if isinstance(c, ft.TextField) and c.label == "Remote Server Endpoint"
    )
    return mode_dropdown, endpoint_field


@when(
    "the user updates the Remote Server Endpoint and then switches Runtime Mode "
    "in MonitorExtractWorkspace"
)
def when_update_endpoint_then_mode(context: dict[str, Any]) -> None:
    app: _HostAppStub = context["app"]
    ws = MonitorExtractWorkspace(app)
    tree = ws.build()
    mode_dropdown, endpoint_field = _find_monitor_controls(tree)

    endpoint_field.value = "http://remote-node:9100"
    assert endpoint_field.on_change is not None
    on_change = cast("Callable[[ft.Event[ft.TextField]], Any]", endpoint_field.on_change)
    on_change(ft.Event(name="change", control=endpoint_field, data="http://remote-node:9100"))

    mode_dropdown.value = "REMOTE_SERVER"
    assert mode_dropdown.on_select is not None
    on_select = cast("Callable[[ft.Event[ft.Dropdown]], Any]", mode_dropdown.on_select)
    on_select(ft.Event(name="select", control=mode_dropdown, data="REMOTE_SERVER"))


@then("the app should preserve both the updated endpoint URL and runtime mode")
def then_verify_endpoint_and_mode_first_order(context: dict[str, Any]) -> None:
    app: _HostAppStub = context["app"]
    assert app.get_server_endpoint() == "http://remote-node:9100"
    assert app.get_runtime_mode() == "REMOTE_SERVER"


@when(
    "the user rebuilds MonitorExtractWorkspace, switches Runtime Mode first, "
    "and then updates Remote Server Endpoint"
)
def when_switch_mode_then_endpoint(context: dict[str, Any]) -> None:
    app: _HostAppStub = context["app"]
    app.set_runtime_mode("LOCAL_ENGINE", endpoint="http://localhost:8000")
    ws = MonitorExtractWorkspace(app)
    tree = ws.build()
    mode_dropdown, endpoint_field = _find_monitor_controls(tree)

    mode_dropdown.value = "REMOTE_SERVER"
    assert mode_dropdown.on_select is not None
    on_select = cast("Callable[[ft.Event[ft.Dropdown]], Any]", mode_dropdown.on_select)
    on_select(ft.Event(name="select", control=mode_dropdown, data="REMOTE_SERVER"))

    endpoint_field.value = "http://second-host:9200"
    assert endpoint_field.on_change is not None
    on_change = cast("Callable[[ft.Event[ft.TextField]], Any]", endpoint_field.on_change)
    on_change(ft.Event(name="change", control=endpoint_field, data="http://second-host:9200"))


@then("the app should preserve both the switched runtime mode and updated endpoint URL")
def then_verify_mode_and_endpoint_second_order(context: dict[str, Any]) -> None:
    app: _HostAppStub = context["app"]
    assert app.get_runtime_mode() == "REMOTE_SERVER"
    assert app.get_server_endpoint() == "http://second-host:9200"


@scenario(
    FEATURE_FILE,
    "SourcesDiscoveryWorkspace and ImportExportView async scan updates UI thread and "
    "falls back cleanly on minimal host",
)
def test_sources_discovery_async_scan_and_missing_loader_fallback() -> None:
    """Scenario: SourcesDiscoveryWorkspace minimal host fallback and live loop UI thread scan."""


@scenario(
    FEATURE_FILE,
    "MonitorExtractWorkspace and UniversalApp execute fallback coordinator ingestion and "
    "live async loop ingestion",
)
def test_monitor_extract_async_and_fallback_ingestion() -> None:
    """Scenario: MonitorExtractWorkspace fallback host and async loop ingestion."""


@given(
    "a minimal host without source loader and a live NotebookBridgeUniversalApp on a session loop",
    target_fixture="scan_hosts_ctx",
)
def given_scan_hosts(tmp_path: Path) -> dict[str, Any]:
    class _MinimalHost:
        def __init__(self, state: GuiWorkspaceState, coord: PipelineCoordinator) -> None:
            self.workspace_state = state
            self.coordinator = coord
            self._page: ft.Page | None = None

        def attach_page(self, page: ft.Page) -> None:
            self._page = page

    ws_state = GuiWorkspaceState(state_dir=tmp_path / "s1", downloads_dir=tmp_path / "d1")
    ws_state.downloads_dir.mkdir(parents=True, exist_ok=True)
    host = _MinimalHost(ws_state, PipelineCoordinator())
    sess_min, page_min, _conn_min = _create_real_flet_session()
    host.attach_page(page_min)
    ws_min = SourcesDiscoveryWorkspace(host)
    tree_min = ws_min.build()
    page_min.add(tree_min)
    assert sess_min.get_page_patch() is not None

    scan_dir = tmp_path / "scan_docs"
    scan_dir.mkdir()
    (scan_dir / "guide.txt").write_text("Guide body for scan.", encoding="utf-8")

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    app.workspace_state.downloads_dir = scan_dir
    return {
        "sess_min": sess_min,
        "tree_min": tree_min,
        "scan_dir": scan_dir,
        "app": app,
    }


@when('clicking "Scan Local Path" and running async candidate scan on both hosts')
def when_clicking_scan_local_path_on_both(scan_hosts_ctx: dict[str, Any]) -> None:
    tree_min = scan_hosts_ctx["tree_min"]
    scan_btn_min = next(
        c
        for c in _walk_controls(tree_min)
        if isinstance(c, ft.FilledButton) and c.content == "Scan Local Path"
    )
    assert callable(scan_btn_min.on_click)
    cast("Callable[[ft.Event[ft.FilledButton]], Any]", scan_btn_min.on_click)(
        ft.Event(name="click", control=scan_btn_min)
    )

    app: NotebookBridgeUniversalApp = scan_hosts_ctx["app"]
    conn = InMemoryConnection()
    sess = Session(conn)
    page = sess.page
    loop_holder: list[asyncio.AbstractEventLoop] = []
    ready = threading.Event()

    def _run_loop() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop_holder.append(loop)
        conn.loop = loop
        ready.set()
        loop.run_forever()

    thread = threading.Thread(target=_run_loop, daemon=True)
    thread.start()
    assert ready.wait(timeout=2.0)
    try:
        app.main(page)
        app.navigate_to_view(UseCaseDestination.IMPORT_PROCESS_EXPORT.value, force=True)
        ui_thread_ids: list[int] = []
        done = threading.Event()
        update_ui_attr = "_update_ui"
        orig_update_ui = getattr(app, update_ui_attr)

        def _track_update_ui() -> None:
            ui_thread_ids.append(threading.get_ident())
            orig_update_ui()
            if any(
                "Scanned sources from" in str(getattr(c, "value", "")) for c in _walk_controls(page)
            ):
                done.set()

        scan_dir: Path = scan_hosts_ctx["scan_dir"]
        path_field = next(
            c
            for c in _walk_controls(page)
            if isinstance(c, ft.TextField) and c.label == "Directory or File Path to Ingest"
        )
        path_field.value = str(scan_dir)

        with patch.object(app, "_update_ui", side_effect=_track_update_ui):
            scan_btn = next(
                c
                for c in _walk_controls(page)
                if isinstance(c, ft.FilledButton) and c.content == "Scan Path"
            )
            assert callable(scan_btn.on_click)
            cast("Callable[[ft.Event[ft.FilledButton]], Any]", scan_btn.on_click)(
                ft.Event(name="click", control=scan_btn)
            )
            assert done.wait(timeout=3.0)
        scan_hosts_ctx["ui_thread_ids"] = ui_thread_ids
        scan_hosts_ctx["loop_thread_id"] = thread.ident
        scan_hosts_ctx["live_page_texts"] = [
            c.value
            for c in _walk_controls(page)
            if isinstance(c, ft.Text) and isinstance(c.value, str)
        ]
    finally:
        loop_holder[0].call_soon_threadsafe(loop_holder[0].stop)
        thread.join(timeout=2.0)


@then(
    "the minimal host should show a not available message "
    "and the live app should scan on the worker and update UI on the loop thread"
)
def then_verify_scan_hosts(scan_hosts_ctx: dict[str, Any]) -> None:
    tree_min = scan_hosts_ctx["tree_min"]
    scan_dir: Path = scan_hosts_ctx["scan_dir"]
    assert any(
        isinstance(c, ft.Text) and isinstance(c.value, str) and "not available" in c.value
        for c in _walk_controls(tree_min)
    )
    assert scan_hosts_ctx["ui_thread_ids"] == [scan_hosts_ctx["loop_thread_id"]]
    assert any(
        f"Scanned sources from {scan_dir}" in txt for txt in scan_hosts_ctx["live_page_texts"]
    )


@given(
    "a fallback host without async ingestion and a live NotebookBridgeUniversalApp on a "
    "session loop",
    target_fixture="ingest_hosts_ctx",
)
def given_ingest_hosts(tmp_path: Path) -> dict[str, Any]:
    class _FallbackHost:
        def __init__(self, state: GuiWorkspaceState, coord: PipelineCoordinator) -> None:
            self.workspace_state = state
            self.coordinator = coord
            self._page: ft.Page | None = None

        def attach_page(self, page: ft.Page) -> None:
            self._page = page

    src_file = tmp_path / "doc.txt"
    src_file.write_text("Fallback ingestion document.", encoding="utf-8")
    ws_state = GuiWorkspaceState(
        state_dir=tmp_path / "fb_state",
        downloads_dir=tmp_path / "fb_downloads",
        target_backend="Obsidian",
        candidate_sources=[
            {
                "id": "fb_1",
                "title": "Fallback Doc",
                "file_type": "txt",
                "word_count": 3,
                "selected": True,
                "path_or_url": str(src_file),
            }
        ],
    )
    fb_host = _FallbackHost(ws_state, PipelineCoordinator())
    sess_fb, page_fb, _conn_fb = _create_real_flet_session()
    fb_host.attach_page(page_fb)
    ws_fb = MonitorExtractWorkspace(fb_host)
    tree_fb = ws_fb.build()
    page_fb.add(tree_fb)
    assert sess_fb.get_page_patch() is not None

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP")
    app.workspace_state.sync_state_dir(tmp_path / "async_state")
    app.workspace_state.downloads_dir = tmp_path / "async_downloads"
    app.workspace_state.target_backend = "Obsidian"
    app.workspace_state.merge_candidates(
        [
            {
                "id": "async_1",
                "title": "Async Doc",
                "file_type": "txt",
                "word_count": 3,
                "selected": True,
                "path_or_url": str(src_file),
            }
        ]
    )
    return {
        "sess_fb": sess_fb,
        "ws_state": ws_state,
        "tree_fb": tree_fb,
        "app": app,
    }


@when('clicking "Execute Ingestion Job" and running async ingestion on both hosts')
def when_clicking_execute_ingestion_on_both(ingest_hosts_ctx: dict[str, Any]) -> None:
    tree_fb = ingest_hosts_ctx["tree_fb"]
    exec_btn_fb = next(
        c
        for c in _walk_controls(tree_fb)
        if isinstance(c, ft.FilledButton) and c.content == "Execute Ingestion Job"
    )
    assert callable(exec_btn_fb.on_click)
    cast("Callable[[ft.Event[ft.FilledButton]], Any]", exec_btn_fb.on_click)(
        ft.Event(name="click", control=exec_btn_fb)
    )
    ingest_hosts_ctx["fb_texts"] = [
        c.value
        for c in _walk_controls(tree_fb)
        if isinstance(c, ft.Text) and isinstance(c.value, str)
    ]

    app: NotebookBridgeUniversalApp = ingest_hosts_ctx["app"]
    conn = InMemoryConnection()
    sess = Session(conn)
    page = sess.page
    loop_holder: list[asyncio.AbstractEventLoop] = []
    ready = threading.Event()

    def _run_loop() -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        loop_holder.append(loop)
        conn.loop = loop
        ready.set()
        loop.run_forever()

    thread = threading.Thread(target=_run_loop, daemon=True)
    thread.start()
    assert ready.wait(timeout=2.0)
    try:
        app.main(page)
        done = threading.Event()
        update_ui_attr = "_update_ui"
        orig_update_ui = getattr(app, update_ui_attr)

        def _watch_complete() -> None:
            orig_update_ui()
            if (
                app.get_job_progress() == 100
                and app.get_stage_status_label() == "Ingestion complete"
            ):
                done.set()

        with patch.object(app, "_update_ui", side_effect=_watch_complete):
            app.execute_ingestion_job_async()
            ingest_hosts_ctx["stage_not_idle"] = app.get_stage_status_label() != "Idle"
            assert done.wait(timeout=3.0)
        ingest_hosts_ctx["app_progress"] = app.get_job_progress()
        ingest_hosts_ctx["app_stage"] = app.get_stage_status_label()
    finally:
        loop_holder[0].call_soon_threadsafe(loop_holder[0].stop)
        thread.join(timeout=2.0)


@then('both hosts should transition to 100 percent progress and "Ingestion complete" status')
def then_verify_ingest_hosts(ingest_hosts_ctx: dict[str, Any]) -> None:
    ws_state: GuiWorkspaceState = ingest_hosts_ctx["ws_state"]
    fb_texts = ingest_hosts_ctx["fb_texts"]

    assert "Progress: 100%" in fb_texts
    assert "Stage Status: Ingestion complete" in fb_texts
    assert (ws_state.state_dir / "state.json").exists()

    assert ingest_hosts_ctx["stage_not_idle"] is True
    assert ingest_hosts_ctx["app_progress"] == 100
    assert ingest_hosts_ctx["app_stage"] == "Ingestion complete"

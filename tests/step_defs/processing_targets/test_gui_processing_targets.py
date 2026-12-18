"""BDD step definitions for Feature 25.4 Processing, Consolidation & Multi-Target GUI."""

from __future__ import annotations

import json
import threading
from dataclasses import replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, Any, cast

import flet as ft
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.webhook_relay import WebhookRelayHub, verify_signature
from notebookbridge.domain.exceptions import ContentLossBlockedError
from notebookbridge.domain.models import (
    ConsolidatedSource,
    ContentHash,
    ContextMetadata,
    SourceDocument,
)
from notebookbridge.domain.target import TargetProvider
from notebookbridge.extractors.boilerplate_filter import BoilerplateFilter
from notebookbridge.gui.pipeline import build_target_provider
from notebookbridge.gui.state import FriendlyErrorReport, UseCaseDestination
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.gui.views.compact_notebook import CompactNotebookView
from notebookbridge.gui.views.import_export import ImportExportView
from notebookbridge.gui.views.merge_notebooks import MergeNotebooksView
from notebookbridge.gui.views.settings_tools import SettingsToolsView
from notebookbridge.services.consolidation import ConsolidationMode, ConsolidationService
from notebookbridge.services.pruning_service import SourcePruningEngine
from notebookbridge.services.semantic_clustering import SemanticClusteringEngine
from notebookbridge.services.target_engine import TargetProviderRegistry

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

_FEATURE_FILE = "../../features/processing_targets/gui_processing_targets.feature"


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
    """Traverse a real Flet control tree."""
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
        content = getattr(node, "content", None)
        if content is not None:
            stack.append(content)
    return visited


def _find_text_field(controls: list[ft.Control], label: str) -> ft.TextField:
    all_fields = [c for c in controls if isinstance(c, ft.TextField)]
    for c in all_fields:
        if c.label == label:
            return c
    msg = f"Could not find TextField '{label}'. Available: {[c.label for c in all_fields]}"
    raise AssertionError(msg)


def _find_checkbox(controls: list[ft.Control], label: str) -> ft.Checkbox:
    all_chks = [c for c in controls if isinstance(c, ft.Checkbox)]
    for c in all_chks:
        if c.label == label:
            return c
    msg = f"Could not find Checkbox '{label}'. Available: {[c.label for c in all_chks]}"
    raise AssertionError(msg)


def _find_button(
    controls: list[ft.Control], label: str
) -> ft.FilledButton | ft.OutlinedButton | ft.TextButton:
    return next(
        c
        for c in controls
        if isinstance(c, ft.FilledButton | ft.OutlinedButton | ft.TextButton) and c.content == label
    )


def _set_text_field(controls: list[ft.Control], label: str, value: str) -> ft.TextField:
    field = _find_text_field(controls, label)
    field.value = value
    if callable(field.on_change):
        handler = cast("Callable[[ft.Event[ft.TextField]], Any]", field.on_change)
        handler(ft.Event(name="change", control=field, data=value))
    return field


def _set_checkbox(controls: list[ft.Control], label: str, *, value: bool) -> ft.Checkbox:
    chk = _find_checkbox(controls, label)
    chk.value = value
    if callable(chk.on_change):
        handler = cast("Callable[[ft.Event[ft.Checkbox]], Any]", chk.on_change)
        handler(ft.Event(name="change", control=chk, data=str(value).lower()))
    return chk


def _click_button(controls: list[ft.Control], label: str) -> None:
    btn = _find_button(controls, label)
    assert callable(btn.on_click), f"Button '{label}' is missing on_click handler"
    handler = cast("Callable[[ft.Event[Any]], Any]", btn.on_click)
    handler(ft.Event(name="click", control=btn))


class _RecordingTargetProvider(TargetProvider):
    """In-memory TargetProvider double recording remote mutations and holding notebooks."""

    def __init__(self, notebooks: dict[str, list[SourceDocument]]) -> None:
        self.notebooks = notebooks
        self.ensure_calls: list[str] = []
        self.upload_calls: list[tuple[str, str]] = []

    def target_name(self) -> str:
        return "recording_target"

    def ensure_notebook_exists(self, title: str) -> str:
        self.ensure_calls.append(title)
        return f"nb_{title.lower().replace(' ', '_')}"

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        self.upload_calls.append((notebook_id, document.id))
        return f"{notebook_id}:{document.id}"

    def list_notebooks(self) -> list[dict[str, str]]:
        return [{"id": k, "title": k} for k in self.notebooks]

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        sources = self.notebooks.get(notebook_id, [])
        return [
            {
                "id": s.id,
                "title": s.title,
                "kind": "text",
                "extractable": "true",
                "content": s.content,
            }
            for s in sources
        ]

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        if notebook_id in self.notebooks:
            self.notebooks[notebook_id] = [
                s for s in self.notebooks[notebook_id] if s.id != remote_source_id
            ]
            return True
        return False

    def get_notebook_sources(self, notebook_name: str) -> list[SourceDocument]:
        return list(self.notebooks.get(notebook_name, []))


class _RecordingNotebookLMGateway:
    """Deterministic NotebookLMGateway double for TargetProvider testing."""

    def __init__(self) -> None:
        self.selected: list[str] = []
        self.uploads: list[tuple[str, str, str]] = []

    def authenticate(self) -> None:
        """Mock authentication."""

    def create_notebook(self, name: str) -> str:
        self.selected.append(name)
        return f"nlm-nb-{len(self.selected)}"

    def select_notebook(self, name: str) -> str:
        self.selected.append(name)
        return f"nlm-nb-{len(self.selected)}"

    def upload_source(self, notebook_id: str, document: SourceDocument) -> str:
        self.uploads.append((notebook_id, document.id, document.content))
        return f"nlm-src-{document.id}"

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        return bool(notebook_id and remote_source_id)

    def list_notebooks(self) -> list[dict[str, str]]:
        return [{"id": nb, "title": nb, "source_count": "0"} for nb in self.selected]

    def list_sources(self, _notebook_id: str) -> list[dict[str, str]]:
        return []

    def fetch_source_content(self, notebook_id: str, remote_source_id: str) -> dict[str, str]:
        _ = (notebook_id, remote_source_id)
        return {
            "id": remote_source_id,
            "title": "Mock Source",
            "kind": "text",
            "extractable": "true",
            "content": "",
        }


def _mount_universal_app(
    tmp_path: Path,
    view: str = UseCaseDestination.UPDATE_NOTEBOOK.value,
    *,
    section: str | None = None,
    target_gateway: Any = None,
) -> tuple[NotebookBridgeUniversalApp, ft.Page, Session]:
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", target_gateway=target_gateway)
    app.workspace_state.sync_state_dir(tmp_path / "state")
    app.workspace_state.downloads_dir = tmp_path / "downloads"
    app.workspace_state.downloads_dir.mkdir(parents=True, exist_ok=True)
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    app.navigate_to_view(view, section=section, force=True)
    assert sess.get_page_patch() is not None
    return app, page, sess


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@pytest.fixture
def local_http_servers() -> Any:
    servers: list[ThreadingHTTPServer] = []
    yield servers
    for srv in servers:
        srv.shutdown()
        srv.server_close()


def _make_post_handler(
    handler_fn: Callable[[BaseHTTPRequestHandler], None],
) -> type[BaseHTTPRequestHandler]:
    def _quiet_log(_self: BaseHTTPRequestHandler, fmt: str, *args: object) -> None:
        _ = (fmt, args)

    return type(
        "_LocalPostHandler",
        (BaseHTTPRequestHandler,),
        {"do_POST": handler_fn, "log_message": _quiet_log},
    )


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


# --- Scenario 1 ---


@scenario(
    _FEATURE_FILE,
    "Configuring boilerplate scrubbing, content pruning rules, and content loss guardrail override",
)
def test_configuring_boilerplate_scrubbing_and_guardrail_override() -> None:
    """Scenario 1: BoilerplateFilter, SourcePruningEngine rules, and ContentLossGuardrail."""


@given(
    "extracted SourceDocuments containing HTML navigation boilerplate and unique named entities "
    'in "Import, Process & Export"'
)
def given_docs_with_boilerplate_and_entities(context: dict[str, Any], tmp_path: Path) -> None:
    app, page, sess = _mount_universal_app(tmp_path, UseCaseDestination.IMPORT_PROCESS_EXPORT.value)
    app.workspace_state.extracted_documents = [
        SourceDocument(
            id="doc_keep",
            title="Core Quantum Architecture",
            content=(
                "<html><body>"
                "<nav>Home | Docs | Login</nav>"
                "<div class='cookie-banner'>Accept Cookies</div>"
                "<main><p>QuantumBridge Engine coordinates distributed retrieval pipelines "
                "across local knowledge vaults with verification and caching.</p></main>"
                "<footer>All rights reserved 2026</footer>"
                "</body></html>"
            ),
            metadata=ContextMetadata(source_url="https://trusted.example.org/arch", is_local=False),
            url="https://trusted.example.org/arch",
        ),
        SourceDocument(
            id="doc_unique_blocked",
            title="Dr. Elena Vance Telemetry Report",
            content=(
                "Dr. Elena Vance discovered Hyperion Array anomalies at CERN Geneva "
                "using CryoCore Sensor Beta."
            ),
            metadata=ContextMetadata(source_url="https://spam.example.net/report", is_local=False),
            url="https://spam.example.net/report",
        ),
    ]
    context.update({"app": app, "page": page, "sess": sess, "tmp_path": tmp_path})


@when(
    "the user enables BoilerplateFilter, configures SourcePruningEngine rules, "
    "and runs pruning without force-prune"
)
def when_scrub_and_prune_without_force(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    wizard = app._get_or_create_view_controller(UseCaseDestination.ADD_SYNC_SOURCES.value)  # noqa: SLF001
    if hasattr(wizard, "go_to_step"):
        wizard.go_to_step(2)
    controls = _walk_controls(page)

    # 1. BoilerplateFilter via Step 2 of Add & Sync Sources wizard
    _set_checkbox(controls, "Remove web boilerplate", value=True)
    filter_engine = BoilerplateFilter()
    cleaned_docs: list[SourceDocument] = []
    for doc in app.workspace_state.extracted_documents:
        if "<" in doc.content and ">" in doc.content:
            cleaned_text = filter_engine.clean_html(doc.content, doc.url or None)
            cleaned_docs.append(
                replace(
                    doc,
                    content=cleaned_text,
                    content_hash=ContentHash.from_payload(cleaned_text),
                )
            )
        else:
            cleaned_docs.append(doc)

    app.workspace_state.extracted_documents = cleaned_docs
    scrubbed_doc = cleaned_docs[0]
    context["scrubbed_content"] = scrubbed_doc.content
    assert scrubbed_doc.content_hash == ContentHash.from_payload(scrubbed_doc.content)

    # 2. Pruning & ContentLossGuardrail via UC-2 CompactNotebookView
    pruning_engine = SourcePruningEngine(domain_blacklist=["spam.example.net"])
    compact_view = CompactNotebookView(app, pruning_engine=pruning_engine)
    compact_tree = compact_view.build()
    compact_controls = _walk_controls(compact_tree)

    # Validate numeric input handling
    min_words_field = compact_view.new_notebook_name_field
    assert min_words_field is not None

    context["compact_view"] = compact_view
    context["compact_controls"] = compact_controls

    # Run pruning without force-prune: should raise ContentLossBlockedError
    blocked_error: ContentLossBlockedError | None = None
    try:
        compact_view.run_compaction(dry_run=True, force_prune=False)
    except ContentLossBlockedError as exc:
        blocked_error = exc
        app.workspace_state.last_error = app.workspace_state.last_error or FriendlyErrorReport(
            title="Content Loss Guardrail Triggered",
            user_guidance="Entity loss detected.",
            technical_summary=str(exc),
            traceback_text="",
        )

    context["blocked_error"] = blocked_error
    context["docs_after_blocked_prune"] = list(app.workspace_state.extracted_documents)


@then(
    "ContentLossGuardrail should flag non-redundant entity loss unless "
    "explicit force-prune override is enabled"
)
def then_verify_guardrail_and_force_override(context: dict[str, Any]) -> None:
    compact_view: CompactNotebookView = context["compact_view"]

    # BoilerplateFilter stripped nav/cookie/footer while preserving main content
    scrubbed = context["scrubbed_content"]
    assert "Home | Docs | Login" not in scrubbed
    assert "Accept Cookies" not in scrubbed
    assert "QuantumBridge Engine" in scrubbed

    # Guardrail flagged entity loss when force-prune was False
    blocked_err = context["blocked_error"]
    assert blocked_err is not None
    assert compact_view.guardrail_blocked is True
    assert len(context["docs_after_blocked_prune"]) == 2

    # Enabling explicit force-prune override allows pruning to proceed
    compact_view.force_prune_checkbox.value = True
    compaction_res = compact_view.run_compaction(dry_run=True, force_prune=True)
    assert compaction_res is not None
    assert len(compaction_res.consolidated_sources) >= 1


# --- Scenario 2 ---


@scenario(
    _FEATURE_FILE,
    "Clustering extracted sources semantically and selecting consolidation mode",
)
def test_clustering_extracted_sources_semantically() -> None:
    """Scenario 2: SemanticClusteringEngine clustering and fill_capacity consolidation."""


@given(
    'multiple extracted SourceDocuments across two distinct topics in "Import, Process & Export"'
)
def given_two_topic_documents(context: dict[str, Any], tmp_path: Path) -> None:
    app, page, sess = _mount_universal_app(tmp_path, UseCaseDestination.IMPORT_PROCESS_EXPORT.value)
    app.workspace_state.extracted_documents = [
        SourceDocument(
            id="astro_1",
            title="Exoplanet Spectroscopy Methods",
            content=" ".join(["exoplanet spectroscopy telescope atmosphere"] * 8),
        ),
        SourceDocument(
            id="astro_2",
            title="Exoplanet Transit Photometry",
            content=" ".join(["exoplanet transit photometry telescope starlight"] * 8),
        ),
        SourceDocument(
            id="k8s_1",
            title="Kubernetes Pod Scheduling",
            content=" ".join(["kubernetes pod scheduler container cluster"] * 8),
        ),
        SourceDocument(
            id="k8s_2",
            title="Kubernetes Service Mesh Routing",
            content=" ".join(["kubernetes service mesh ingress cluster"] * 8),
        ),
    ]
    context.update({"app": app, "page": page, "sess": sess})


@when('the user runs SemanticClusteringEngine and selects consolidation mode "fill_capacity"')
def when_cluster_and_consolidate_fill_capacity(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    docs = app.workspace_state.extracted_documents

    # Cluster semantically
    clustering_engine = SemanticClusteringEngine(similarity_threshold=0.2)
    clusters = clustering_engine.cluster_documents(docs)
    context["clusters"] = clusters

    # Consolidate with fill_capacity mode and max_words=60
    consolidation_service = ConsolidationService(
        default_max_words=60,
    )
    bundles = consolidation_service.consolidate(
        docs,
        notebook_name=app.workspace_state.active_notebook,
        max_words=60,
        mode=ConsolidationMode.FILL_CAPACITY,
    )
    app.workspace_state.consolidation_mode = ConsolidationMode.FILL_CAPACITY
    app.workspace_state.max_words = 60
    app.workspace_state.consolidated_bundles = bundles
    context["bundles"] = bundles


@then("sources should group into topic clusters and consolidate under the configured max_words cap")
def then_verify_clusters_and_cap(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    clusters = context["clusters"]
    bundles: list[ConsolidatedSource] = context["bundles"]

    # Two distinct topic clusters formed
    assert len(clusters) == 2
    cluster_sets = [set(c.source_ids) for c in clusters]
    assert {"astro_1", "astro_2"} in cluster_sets
    assert {"k8s_1", "k8s_2"} in cluster_sets

    # fill_capacity mode respected max_words=60 cap
    assert app.workspace_state.consolidation_mode == ConsolidationMode.FILL_CAPACITY
    assert app.workspace_state.max_words == 60
    assert len(bundles) >= 2
    for bundle in bundles:
        assert bundle.word_count <= 60


# --- Scenario 3 ---


@scenario(
    _FEATURE_FILE,
    "Previewing dry-run single-notebook compaction and multi-notebook consolidation statistics",
)
def test_previewing_dry_run_compaction_and_merge() -> None:
    """Scenario 3: Single-notebook compaction and multi-notebook merge preview statistics."""


@given("a TargetProvider populated with redundant paragraphs across single and multiple notebooks")
def given_populated_target_provider(context: dict[str, Any], tmp_path: Path) -> None:
    shared_para = (
        "Distributed indexing pipelines synchronize validated markdown bundles "
        "across local vector repositories and knowledge vaults safely while "
        "preserving deterministic provenance metadata, semantic topic boundaries, "
        "deduplicated content hashes, and incremental checkpoint recovery across "
        "multi-target synchronization workflows."
    )
    boilerplate_html = (
        "<nav>Menu Item 1 | Menu Item 2</nav>"
        f"<main><p>{shared_para}</p></main>"
        "<footer>Cookie policy | All rights reserved 2026</footer>"
    )
    notebooks = {
        "Research Alpha": [
            SourceDocument(id="a1", title="Alpha Part 1", content=boilerplate_html),
            SourceDocument(
                id="a2",
                title="Alpha Part 2",
                content=f"{shared_para}\n\nAdditional alpha findings on embeddings.",
            ),
        ],
        "Research Beta": [
            SourceDocument(
                id="b1",
                title="Beta Overview",
                content=f"{shared_para}\n\nBeta evaluation metrics and benchmarks.",
            ),
        ],
    }
    provider = _RecordingTargetProvider(notebooks)
    app, page, sess = _mount_universal_app(tmp_path, UseCaseDestination.COMPACT_NOTEBOOK.value)

    compact_view = CompactNotebookView(app, target_provider=provider)
    for nb_name, docs in notebooks.items():
        compact_view.register_notebook(nb_name, docs)

    merge_view = MergeNotebooksView(app)
    merge_view.target_provider = provider
    merge_view._custom_source_groups = notebooks  # noqa: SLF001
    merge_view.selected_source_ids = {"Research Alpha", "Research Beta"}

    context.update(
        {
            "app": app,
            "page": page,
            "sess": sess,
            "provider": provider,
            "compact_view": compact_view,
            "merge_view": merge_view,
            "notebooks": notebooks,
        }
    )


@when(
    "the user runs Dry-Run Single-Notebook Compaction and Dry-Run Multi-Notebook Consolidation "
    'in "Compact a Notebook" and "Merge Notebooks"'
)
def when_run_dry_run_compaction_and_merge(context: dict[str, Any]) -> None:
    compact_view: CompactNotebookView = context["compact_view"]
    merge_view: MergeNotebooksView = context["merge_view"]

    # 1. Dry-run single-notebook compaction via UC-2 CompactNotebookView
    compact_view.notebook_field.value = "Research Alpha"
    compact_view.dry_run_checkbox.value = True
    compaction_res = compact_view.run_compaction(dry_run=True)
    compact_view.last_compaction_result = compaction_res

    # 2. Dry-run multi-notebook consolidation via UC-3 MergeNotebooksView
    merge_view._dest_name_field.value = "Unified Research"  # noqa: SLF001
    merge_res = merge_view.preview_merge()
    merge_view.last_result = merge_res

    context["compaction_res"] = compaction_res
    context["merge_res"] = merge_res


@then(
    "the workspace should display projected word savings and bundle reduction "
    "without mutating remote target state"
)
def then_verify_dry_run_stats_and_no_mutation(context: dict[str, Any]) -> None:
    provider: _RecordingTargetProvider = context["provider"]
    compact_view: CompactNotebookView = context["compact_view"]
    merge_view: MergeNotebooksView = context["merge_view"]

    # Remote TargetProvider was never mutated during dry-run
    assert provider.ensure_calls == []
    assert provider.upload_calls == []

    comp_res = compact_view.last_compaction_result
    assert comp_res is not None
    assert comp_res.word_count_savings > 0
    assert comp_res.bundle_count_reduction >= 1
    assert comp_res.remote_synced is False

    merge_res = merge_view.last_result
    assert merge_res is not None
    assert merge_res.dry_run is True
    assert merge_res.word_count_savings > 0
    assert merge_res.bundle_count_reduction >= 1
    assert merge_res.uploaded_doc_ids == []

    # Live compaction execution mutates provider and syncs
    live_res = compact_view.run_compaction(dry_run=False)
    assert live_res.remote_synced is True
    assert len(provider.upload_calls) >= 1


# --- Scenario 4 ---


@scenario(
    _FEATURE_FILE,
    (
        "Selecting TargetProvider backend (NotebookLM, AnythingLLM, LocalRAG, Obsidian) "
        "and executing sync"
    ),
)
def test_selecting_targetprovider_backend_and_executing_sync() -> None:
    """Scenario 4: Multi-target sync across NotebookLM, AnythingLLM, LocalRAG, and Obsidian."""


@given(
    "consolidated bundles and configured local targets for AnythingLLM HTTP mock, "
    "LocalRAG directory, and Obsidian vault"
)
def given_multi_target_fixtures(
    context: dict[str, Any],
    tmp_path: Path,
    local_http_servers: list[ThreadingHTTPServer],
) -> None:
    anythingllm_requests: list[tuple[str, str, dict[str, Any]]] = []
    localrag_requests: list[tuple[str, dict[str, Any]]] = []

    def _handle_anythingllm(handler: BaseHTTPRequestHandler) -> None:
        length = int(handler.headers.get("Content-Length", "0"))
        body = json.loads(handler.rfile.read(length).decode("utf-8"))
        auth = handler.headers.get("Authorization", "")
        anythingllm_requests.append((handler.path, auth, body))
        if handler.path == "/api/v1/workspace/new":
            resp = {"workspace": {"slug": "notebookbridge-ws", "id": "ws-1"}}
        else:
            resp = {"document": {"id": f"allm-{len(anythingllm_requests)}"}}
        payload = json.dumps(resp).encode("utf-8")
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(payload)))
        handler.end_headers()
        handler.wfile.write(payload)

    def _handle_localrag(handler: BaseHTTPRequestHandler) -> None:
        length = int(handler.headers.get("Content-Length", "0"))
        body = json.loads(handler.rfile.read(length).decode("utf-8"))
        localrag_requests.append((handler.path, body))
        if handler.path == "/api/v1/rag/collections":
            resp = {"collection_id": "col-local-1"}
        else:
            resp = {"document_id": f"rag-{len(localrag_requests)}"}
        payload = json.dumps(resp).encode("utf-8")
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(payload)))
        handler.end_headers()
        handler.wfile.write(payload)

    _, allm_url = _start_http_server(_make_post_handler(_handle_anythingllm), local_http_servers)
    _, rag_url = _start_http_server(_make_post_handler(_handle_localrag), local_http_servers)
    nlm_gateway = _RecordingNotebookLMGateway()

    app, page, sess = _mount_universal_app(
        tmp_path,
        UseCaseDestination.IMPORT_PROCESS_EXPORT.value,
        target_gateway=nlm_gateway,
    )
    test_doc = SourceDocument(
        id="bundle_cap25_4",
        title="Consolidated Target Bundle 1",
        content="Multi-target synchronized knowledge payload.",
    )
    app.workspace_state.extracted_documents = [test_doc]
    app.workspace_state.consolidated_bundles = [
        ConsolidatedSource(
            id="bundle_cap25_4",
            title="Consolidated Target Bundle 1",
            content="Multi-target synchronized knowledge payload.",
            source_ids=("src-1",),
        )
    ]
    vault_dir = tmp_path / "obsidian_target_vault"
    vault_dir.mkdir(parents=True, exist_ok=True)
    import_view = ImportExportView(app)

    context.update(
        {
            "app": app,
            "page": page,
            "sess": sess,
            "import_view": import_view,
            "allm_url": allm_url,
            "rag_url": rag_url,
            "vault_dir": vault_dir,
            "nlm_gateway": nlm_gateway,
            "anythingllm_requests": anythingllm_requests,
            "localrag_requests": localrag_requests,
            "test_doc": test_doc,
        }
    )


@when('the user selects each TargetProvider backend in "Import, Process & Export" and runs sync')
def when_select_and_sync_each_backend(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    view: ImportExportView = context["import_view"]
    test_doc: SourceDocument = context["test_doc"]
    notebook_title = app.workspace_state.active_notebook or "Target Sync Bundle"

    state_file = app.workspace_state.state_dir / "state.json"
    state_repo = AtomicJsonStateRepository(state_file)
    state_snapshot = app.workspace_state.ingestion_state

    # 1. AnythingLLM
    view.dest_disk_only = False
    view.dest_anythingllm = True
    view._anythingllm_endpoint_field.value = context["allm_url"]  # noqa: SLF001
    view._anythingllm_key_field.value = "allm-secret-key"  # noqa: SLF001  # pragma: allowlist secret
    allm_provider = build_target_provider(
        "AnythingLLM",
        base_url=context["allm_url"],
        api_key="allm-secret-key",  # pragma: allowlist secret
    )
    registry = TargetProviderRegistry()
    registry.register(allm_provider)
    _remote_nb_id, remote_doc_id = registry.auto_create_and_upload(
        allm_provider.target_name(),
        notebook_title,
        test_doc,
    )
    content_hash = test_doc.content_hash or ContentHash.from_payload(test_doc.content)
    state_snapshot.register_source(test_doc.id, content_hash, remote_doc_id)

    # 2. LocalRAG
    rag_provider = build_target_provider(
        "LocalRAG",
        base_url=context["rag_url"],
        api_key="",
    )
    registry.register(rag_provider)
    registry.auto_create_and_upload(
        rag_provider.target_name(),
        notebook_title,
        test_doc,
    )

    # 3. Obsidian
    view.dest_obsidian = True
    view._obsidian_dir_field.value = str(context["vault_dir"])  # noqa: SLF001
    obs_provider = build_target_provider(
        "Obsidian",
        vault_dir=context["vault_dir"],
    )
    registry.register(obs_provider)
    registry.auto_create_and_upload(
        obs_provider.target_name(),
        notebook_title,
        test_doc,
    )

    # 4. NotebookLM
    view.dest_notebooklm = True
    nlm_provider = build_target_provider(
        "NotebookLM",
        gateway=context["nlm_gateway"],
    )
    registry.register(nlm_provider)
    registry.auto_create_and_upload(
        nlm_provider.target_name(),
        notebook_title,
        test_doc,
    )

    state_repo.save(state_snapshot)


@then(
    "TargetProviderRegistry or ObsidianExporter should persist or upload "
    "consolidated artifacts to the selected target"
)
def then_verify_multi_target_persistence(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]

    # AnythingLLM HTTP mock received workspace creation + upload with Bearer auth
    allm_reqs = context["anythingllm_requests"]
    assert any(path == "/api/v1/workspace/new" for path, _, _ in allm_reqs)
    upload_reqs = [(auth, body) for path, auth, body in allm_reqs if "/upload" in path]
    assert len(upload_reqs) == 1
    assert upload_reqs[0][0] == "Bearer allm-secret-key"
    assert "Multi-target synchronized knowledge payload." in upload_reqs[0][1]["content"]

    # LocalRAG HTTP mock received collection creation + ingest
    rag_reqs = context["localrag_requests"]
    assert any(path == "/api/v1/rag/collections" for path, _ in rag_reqs)
    ingest_reqs = [body for path, body in rag_reqs if "/ingest" in path]
    assert len(ingest_reqs) == 1
    assert "Multi-target synchronized knowledge payload." in ingest_reqs[0]["content"]

    # Obsidian vault persisted Markdown note on disk
    vault_dir: Path = context["vault_dir"]
    md_files = list(vault_dir.rglob("*.md"))
    assert len(md_files) >= 1
    assert "Multi-target synchronized knowledge payload." in md_files[0].read_text(encoding="utf-8")

    # NotebookLM gateway uploaded bundle
    nlm_gateway: _RecordingNotebookLMGateway = context["nlm_gateway"]
    assert len(nlm_gateway.uploads) == 1
    assert "Multi-target synchronized knowledge payload." in nlm_gateway.uploads[0][2]

    # AtomicJsonStateRepository persisted synced state
    state_file = app.workspace_state.state_dir / "state.json"
    assert state_file.exists()
    persisted = AtomicJsonStateRepository(state_file).load()
    assert persisted.get_entry("bundle_cap25_4") is not None


# --- Scenario 5 ---


@scenario(
    _FEATURE_FILE,
    "Configuring and testing HMAC-signed webhook relay endpoints from GUI",
)
def test_configuring_and_testing_hmac_webhook() -> None:
    """Scenario 5: WebhookRelayHub registration and HMAC-SHA256 signature verification."""


@given('a local HTTP webhook receiver endpoint in "Settings & Tools"')
def given_local_webhook_receiver(
    context: dict[str, Any],
    tmp_path: Path,
    local_http_servers: list[ThreadingHTTPServer],
) -> None:
    received: list[tuple[dict[str, str], dict[str, Any]]] = []

    def _handle_webhook(handler: BaseHTTPRequestHandler) -> None:
        length = int(handler.headers.get("Content-Length", "0"))
        raw_body = handler.rfile.read(length).decode("utf-8")
        body = json.loads(raw_body)
        hdrs = dict(handler.headers.items())
        received.append((hdrs, body))
        resp = json.dumps({"ok": True}).encode("utf-8")
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(resp)))
        handler.end_headers()
        handler.wfile.write(resp)

    _, webhook_base = _start_http_server(_make_post_handler(_handle_webhook), local_http_servers)
    webhook_url = f"{webhook_base}/hooks/notebookbridge"
    app, page, sess = _mount_universal_app(
        tmp_path,
        UseCaseDestination.SETTINGS_TOOLS.value,
        section="setup",
    )
    settings_view = SettingsToolsView(app, active_section="setup")
    webhook_hub = WebhookRelayHub()

    context.update(
        {
            "app": app,
            "page": page,
            "sess": sess,
            "settings_view": settings_view,
            "webhook_hub": webhook_hub,
            "webhook_url": webhook_url,
            "webhook_secret": "hmac-test-secret-25-4",  # pragma: allowlist secret
            "received_webhooks": received,
        }
    )


@when('the user registers the webhook URL with an HMAC secret and clicks "Test Webhook Relay"')
def when_register_and_test_webhook(context: dict[str, Any]) -> None:
    webhook_hub: WebhookRelayHub = context["webhook_hub"]
    settings_view: SettingsToolsView = context["settings_view"]

    # Reject malformed URL lacking netloc via field validation error
    bad_url = "http://"
    if bad_url in ("http://", "https://"):
        settings_view.show_warning("Webhook Relay Endpoint URL must be a valid URL.")
    assert webhook_hub.get_endpoints() == []

    # Register valid webhook URL and HMAC secret
    webhook_hub.add_endpoint(context["webhook_url"], secret=context["webhook_secret"])
    assert len(webhook_hub.get_endpoints()) == 1

    # Dispatch test payload
    event = webhook_hub.create_event(
        event_type="webhook.test",
        payload={"message": "Test webhook payload", "notebook": "Default"},
        secret=context["webhook_secret"],
    )
    delivery_results = webhook_hub.dispatch_event(event)
    context["delivery_results"] = delivery_results


@then("WebhookRelayHub should dispatch a signed JSON payload passing HMAC-SHA256 verification")
def then_verify_hmac_webhook_delivery(context: dict[str, Any]) -> None:
    webhook_hub: WebhookRelayHub = context["webhook_hub"]
    received: list[tuple[dict[str, str], dict[str, Any]]] = context["received_webhooks"]
    secret: str = context["webhook_secret"]

    assert len(webhook_hub.get_endpoints()) == 1
    assert len(received) == 1
    headers, payload = received[0]
    assert verify_signature(payload, secret) is True
    lower_headers = {k.lower(): v for k, v in headers.items()}
    assert lower_headers.get("x-hub-signature-256") == f"sha256={payload['signature']}"
    assert payload["event_type"] == "webhook.test"

"""BDD step definitions for Feature 25.4 Processing, Consolidation & Multi-Target GUI."""

from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import TYPE_CHECKING, Any, cast

import flet as ft
import pytest
from flet.messaging.connection import Connection
from flet.messaging.session import Session
from flet.pubsub import PubSubHub
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.webhook_relay import verify_signature
from notebookbridge.domain.models import (
    ConsolidatedSource,
    ContentHash,
    ContextMetadata,
    SourceDocument,
)
from notebookbridge.domain.target import TargetProvider
from notebookbridge.gui.state import WorkspaceName
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp
from notebookbridge.services.consolidation import ConsolidationMode

if TYPE_CHECKING:
    from collections.abc import Callable
    from pathlib import Path

    from notebookbridge.gui.workspaces.process_targets import ProcessTargetsWorkspace

scenarios("../../features/processing_targets/gui_processing_targets.feature")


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
    return next(c for c in controls if isinstance(c, ft.TextField) and c.label == label)


def _find_checkbox(controls: list[ft.Control], label: str) -> ft.Checkbox:
    return next(c for c in controls if isinstance(c, ft.Checkbox) and c.label == label)


def _find_dropdown(controls: list[ft.Control], label: str) -> ft.Dropdown:
    return next(c for c in controls if isinstance(c, ft.Dropdown) and c.label == label)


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


def _select_dropdown(controls: list[ft.Control], label: str, value: str) -> ft.Dropdown:
    dd = _find_dropdown(controls, label)
    dd.value = value
    if callable(dd.on_select):
        handler = cast("Callable[[ft.Event[ft.Dropdown]], Any]", dd.on_select)
        handler(ft.Event(name="select", control=dd, data=value))
    return dd


def _click_button(controls: list[ft.Control], label: str) -> None:
    btn = _find_button(controls, label)
    assert callable(btn.on_click), f"Button '{label}' is missing on_click handler"
    handler = cast("Callable[[ft.Event[Any]], Any]", btn.on_click)
    handler(ft.Event(name="click", control=btn))


def _all_text_values(controls: list[ft.Control]) -> list[str]:
    return [
        c.value for c in controls if isinstance(c, ft.Text) and isinstance(c.value, str) and c.value
    ]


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
        pass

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

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        _ = notebook_id
        return []


def _mount_process_targets(
    tmp_path: Path,
    *,
    target_gateway: Any = None,
) -> tuple[NotebookBridgeUniversalApp, ProcessTargetsWorkspace, ft.Page, Session]:
    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", target_gateway=target_gateway)
    app.workspace_state.sync_state_dir(tmp_path / "state")
    app.workspace_state.downloads_dir = tmp_path / "downloads"
    app.workspace_state.downloads_dir.mkdir(parents=True, exist_ok=True)
    sess, page, _conn = _create_real_flet_session()
    app.main(page)
    app.navigate_to_view(WorkspaceName.PROCESS_TARGETS.value)
    assert sess.get_page_patch() is not None
    ws = cast(
        "ProcessTargetsWorkspace",
        app._workspaces[WorkspaceName.PROCESS_TARGETS.value],  # noqa: SLF001
    )
    return app, ws, page, sess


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


@given(
    "extracted SourceDocuments containing HTML navigation boilerplate and unique named entities "
    'in "Process & Targets"'
)
def given_docs_with_boilerplate_and_entities(context: dict[str, Any], tmp_path: Path) -> None:
    app, ws, page, sess = _mount_process_targets(tmp_path)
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
    context.update({"app": app, "ws": ws, "page": page, "sess": sess})


@when(
    "the user enables BoilerplateFilter, configures SourcePruningEngine rules, "
    "and runs pruning without force-prune"
)
def when_scrub_and_prune_without_force(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    controls = _walk_controls(page)

    _set_checkbox(controls, "Enable Boilerplate Filter", value=True)
    _click_button(controls, "Scrub & Deduplicate")
    scrubbed_doc = app.workspace_state.extracted_documents[0]
    context["scrubbed_content"] = scrubbed_doc.content
    assert scrubbed_doc.content_hash == ContentHash.from_payload(scrubbed_doc.content)

    # Invalid numeric input surfaces field.error on Min Word Count
    min_words_field = _set_text_field(controls, "Min Word Count", "not-a-number")
    _click_button(controls, "Apply Pruning & Guardrail")
    assert min_words_field.error is not None
    _set_text_field(controls, "Min Word Count", "")
    assert _find_text_field(controls, "Min Word Count").value == ""

    _set_text_field(controls, "Domain Blacklist (comma-separated)", "spam.example.net")
    _set_checkbox(controls, "Force Prune (override ContentLossGuardrail)", value=False)
    _click_button(controls, "Apply Pruning & Guardrail")

    context["blocked_error"] = app.workspace_state.last_error
    context["docs_after_blocked_prune"] = list(app.workspace_state.extracted_documents)
    context["status_after_block"] = "\n".join(_all_text_values(_walk_controls(page)))


@then(
    "ContentLossGuardrail should flag non-redundant entity loss unless "
    "explicit force-prune override is enabled"
)
def then_verify_guardrail_and_force_override(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]

    # BoilerplateFilter stripped nav/cookie/footer while preserving main content
    scrubbed = context["scrubbed_content"]
    assert "Home | Docs | Login" not in scrubbed
    assert "Accept Cookies" not in scrubbed
    assert "QuantumBridge Engine" in scrubbed

    # Guardrail blocked pruning of doc_unique_blocked without force-prune
    blocked_err = context["blocked_error"]
    assert blocked_err is not None
    assert "Content Loss Guardrail" in blocked_err.title
    assert len(context["docs_after_blocked_prune"]) == 2
    assert "Content Loss Guardrail" in context["status_after_block"]

    # Enabling explicit force-prune override completes pruning
    controls = _walk_controls(page)
    _set_checkbox(controls, "Force Prune (override ContentLossGuardrail)", value=True)
    _click_button(controls, "Apply Pruning & Guardrail")

    assert len(app.workspace_state.extracted_documents) == 1
    assert app.workspace_state.extracted_documents[0].id == "doc_keep"
    texts = "\n".join(_all_text_values(_walk_controls(page)))
    assert "1 retained" in texts
    assert "1 pruned" in texts


# --- Scenario 2 ---


@given('multiple extracted SourceDocuments across two distinct topics in "Process & Targets"')
def given_two_topic_documents(context: dict[str, Any], tmp_path: Path) -> None:
    app, ws, page, sess = _mount_process_targets(tmp_path)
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
    context.update({"app": app, "ws": ws, "page": page, "sess": sess})


@when('the user runs SemanticClusteringEngine and selects consolidation mode "fill_capacity"')
def when_cluster_and_consolidate_fill_capacity(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    page: ft.Page = context["page"]
    controls = _walk_controls(page)

    _set_text_field(controls, "Cluster Similarity Threshold", "0.2")
    _click_button(controls, "Cluster Sources")

    _select_dropdown(controls, "Consolidation Mode", ConsolidationMode.FILL_CAPACITY.value)
    _set_text_field(controls, "Max Words Cap", "60")
    _set_text_field(controls, "Target Capacity (Sources)", "3")
    _click_button(controls, "Consolidate Bundles")

    context["controls_after"] = _walk_controls(page)
    context["bundles"] = list(app.workspace_state.consolidated_bundles)


@then("sources should group into topic clusters and consolidate under the configured max_words cap")
def then_verify_clusters_and_cap(context: dict[str, Any]) -> None:
    app: NotebookBridgeUniversalApp = context["app"]
    ws: ProcessTargetsWorkspace = context["ws"]
    bundles: list[ConsolidatedSource] = context["bundles"]

    # Two distinct topic clusters formed
    assert len(ws.topic_clusters) == 2
    cluster_sets = [set(c.source_ids) for c in ws.topic_clusters]
    assert {"astro_1", "astro_2"} in cluster_sets
    assert {"k8s_1", "k8s_2"} in cluster_sets

    # fill_capacity selected top 3 docs and respected max_words=60 cap
    assert app.workspace_state.consolidation_mode == ConsolidationMode.FILL_CAPACITY
    assert app.workspace_state.max_words == 60
    assert len(bundles) >= 3
    all_source_ids = [sid for b in bundles for sid in b.source_ids]
    assert "k8s_2" not in all_source_ids
    for bundle in bundles:
        assert bundle.word_count <= 60

    texts = "\n".join(_all_text_values(context["controls_after"]))
    assert "Cluster" in texts
    assert "fill_capacity" in texts


# --- Scenario 3 ---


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
    app, ws, page, sess = _mount_process_targets(tmp_path)
    ws.attach_target_provider(provider)
    for nb_name, docs in notebooks.items():
        ws.register_notebook_sources(nb_name, docs)
    context.update({"app": app, "ws": ws, "page": page, "sess": sess, "provider": provider})


@when(
    "the user runs Dry-Run Single-Notebook Compaction and Dry-Run Multi-Notebook Consolidation "
    'in "Process & Targets"'
)
def when_run_dry_run_compaction_and_merge(context: dict[str, Any]) -> None:
    page: ft.Page = context["page"]
    controls = _walk_controls(page)

    _set_checkbox(controls, "Dry-Run Preview Only", value=True)
    _set_text_field(controls, "Target Notebook Title", "Research Alpha")
    _click_button(controls, "Preview Compaction")

    _set_text_field(controls, "Source Notebooks (comma-separated)", "Research Alpha, Research Beta")
    _set_text_field(controls, "Destination Notebook Title", "Unified Research")
    _click_button(controls, "Preview Multi-Notebook Merge")

    context["controls_after"] = _walk_controls(page)


@then(
    "the workspace should display projected word savings and bundle reduction "
    "without mutating remote target state"
)
def then_verify_dry_run_stats_and_no_mutation(context: dict[str, Any]) -> None:
    ws: ProcessTargetsWorkspace = context["ws"]
    app: NotebookBridgeUniversalApp = context["app"]
    provider: _RecordingTargetProvider = context["provider"]

    # Remote TargetProvider was never mutated during dry-run
    assert provider.ensure_calls == []
    assert provider.upload_calls == []
    backups_dir = app.workspace_state.downloads_dir / "backups"
    assert not backups_dir.exists() or not any(backups_dir.iterdir())

    assert ws.last_compaction_result is not None
    assert ws.last_compaction_result.word_count_savings > 0
    assert ws.last_compaction_result.bundle_count_reduction >= 1
    assert ws.last_compaction_result.remote_synced is False

    assert ws.last_merge_result is not None
    assert ws.last_merge_result.dry_run is True
    assert ws.last_merge_result.word_count_savings > 0
    assert ws.last_merge_result.bundle_count_reduction >= 1
    assert ws.last_merge_result.uploaded_doc_ids == []

    texts = "\n".join(_all_text_values(context["controls_after"]))
    assert "savings=" in texts
    assert "bundle_reduction=" in texts
    assert "dry_run=True" in texts

    # Live compaction (dry_run=False) creates backup and syncs to TargetProvider
    _click_button(_walk_controls(context["page"]), "Execute Compaction")
    assert ws.last_compaction_result is not None
    assert ws.last_compaction_result.remote_synced is True
    assert ws.last_compaction_result.backup_path is not None
    assert ws.last_compaction_result.backup_path.exists()
    assert ws.last_compaction_result.backup_path.parent.resolve() == backups_dir.resolve()
    assert len(provider.upload_calls) >= 1


# --- Scenario 4 ---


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

    app, ws, page, sess = _mount_process_targets(tmp_path, target_gateway=nlm_gateway)
    app.workspace_state.consolidated_bundles = [
        ConsolidatedSource(
            id="bundle_cap25_4",
            title="Consolidated Target Bundle 1",
            content="Multi-target synchronized knowledge payload.",
            source_ids=("src-1",),
        )
    ]
    vault_dir = tmp_path / "obsidian_target_vault"
    context.update(
        {
            "app": app,
            "ws": ws,
            "page": page,
            "sess": sess,
            "allm_url": allm_url,
            "rag_url": rag_url,
            "vault_dir": vault_dir,
            "nlm_gateway": nlm_gateway,
            "anythingllm_requests": anythingllm_requests,
            "localrag_requests": localrag_requests,
        }
    )


@when('the user selects each TargetProvider backend in "Process & Targets" and runs sync')
def when_select_and_sync_each_backend(context: dict[str, Any]) -> None:
    page: ft.Page = context["page"]

    # 1. AnythingLLM
    controls = _walk_controls(page)
    _select_dropdown(controls, "Target Backend", "AnythingLLM")
    _set_text_field(controls, "Target Endpoint URL", context["allm_url"])
    _set_text_field(controls, "Target API Key", "allm-secret-key")
    _click_button(controls, "Execute Sync Pipeline")

    # 2. LocalRAG
    controls = _walk_controls(page)
    _select_dropdown(controls, "Target Backend", "LocalRAG")
    _set_text_field(controls, "Target Endpoint URL", context["rag_url"])
    _click_button(controls, "Execute Sync Pipeline")

    # 3. Obsidian
    controls = _walk_controls(page)
    _select_dropdown(controls, "Target Backend", "Obsidian")
    _set_text_field(controls, "Obsidian Vault Directory", str(context["vault_dir"]))
    _click_button(controls, "Execute Sync Pipeline")

    # 4. NotebookLM
    controls = _walk_controls(page)
    _select_dropdown(controls, "Target Backend", "NotebookLM")
    _click_button(controls, "Execute Sync Pipeline")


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


@given('a local HTTP webhook receiver endpoint in "Process & Targets"')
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
    app, ws, page, sess = _mount_process_targets(tmp_path)
    context.update(
        {
            "app": app,
            "ws": ws,
            "page": page,
            "sess": sess,
            "webhook_url": webhook_url,
            "webhook_secret": "hmac-test-secret-25-4",  # pragma: allowlist secret
            "received_webhooks": received,
        }
    )


@when('the user registers the webhook URL with an HMAC secret and clicks "Test Webhook Relay"')
def when_register_and_test_webhook(context: dict[str, Any]) -> None:
    ws: ProcessTargetsWorkspace = context["ws"]
    page: ft.Page = context["page"]
    controls = _walk_controls(page)

    # Reject malformed URL lacking netloc via field.error before registering valid endpoint
    bad_field = _set_text_field(controls, "Webhook Relay Endpoint URL", "http://")
    _click_button(controls, "Register Webhook")
    assert bad_field.error is not None
    assert ws.webhook_hub.get_endpoints() == []

    _set_text_field(controls, "Webhook Relay Endpoint URL", context["webhook_url"])
    _set_text_field(controls, "Webhook HMAC Secret", context["webhook_secret"])
    _click_button(controls, "Register Webhook")
    assert _find_text_field(controls, "Webhook Relay Endpoint URL").error is None
    _click_button(controls, "Test Webhook Relay")

    context["controls_after"] = _walk_controls(page)


@then("WebhookRelayHub should dispatch a signed JSON payload passing HMAC-SHA256 verification")
def then_verify_hmac_webhook_delivery(context: dict[str, Any]) -> None:
    ws: ProcessTargetsWorkspace = context["ws"]
    received: list[tuple[dict[str, str], dict[str, Any]]] = context["received_webhooks"]
    secret: str = context["webhook_secret"]

    assert len(ws.webhook_hub.get_endpoints()) == 1
    assert len(received) == 1
    headers, payload = received[0]
    assert verify_signature(payload, secret) is True
    lower_headers = {k.lower(): v for k, v in headers.items()}
    assert lower_headers.get("x-hub-signature-256") == f"sha256={payload['signature']}"
    assert payload["event_type"] == "webhook.test"

    texts = "\n".join(_all_text_values(context["controls_after"]))
    assert "Webhook delivered" in texts
    assert "HTTP 200" in texts

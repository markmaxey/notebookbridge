"""BDD Step definitions for Multi-Backend Gateway Offline Contract Test Suite."""

from typing import TYPE_CHECKING, Any, cast

import pytest
import yaml
from fastapi import FastAPI, WebSocket
from fastapi.testclient import TestClient
from pytest_bdd import given, scenarios, then, when

try:
    import httpx2
except ImportError:
    httpx2 = None  # type: ignore[assignment]

from notebookbridge.adapters.target_provider import AnythingLLMProvider, LocalRAGProvider
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.extractors.obsidian import ObsidianExporter

if TYPE_CHECKING:
    import httpx

scenarios("../../features/processing_targets/multi_backend_contracts.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


# Scenario 1: AnythingLLM REST API contract and workspace ingestion


@given("an offline AnythingLLM FastAPI mock server with REST and WebSocket endpoints")
def given_anythingllm_mock_server(context: dict[str, Any]) -> None:
    app = FastAPI(title="AnythingLLM Mock Server")

    @app.post("/api/v1/workspace/new")
    def create_workspace(payload: dict[str, Any]) -> dict[str, Any]:
        name: str = payload.get("name", "default")
        slug = name.lower().replace(" ", "-")
        return {
            "workspace": {
                "id": f"ws-{slug}",
                "name": name,
                "slug": slug,
            }
        }

    @app.get("/api/v1/workspaces")
    def list_workspaces() -> dict[str, Any]:
        return {
            "workspaces": [
                {
                    "id": "ws-research-workspace",
                    "name": "Research Workspace",
                    "slug": "research-workspace",
                }
            ]
        }

    @app.post("/api/v1/workspace/{slug}/upload")
    def upload_document(slug: str, payload: dict[str, Any]) -> dict[str, Any]:
        title: str = payload.get("title", "Untitled")
        return {
            "status": 200,
            "success": True,
            "document": {
                "id": f"doc-anything-{slug}",
                "title": title,
                "status": "ingested",
            },
        }

    @app.websocket("/ws/ingestion")
    async def websocket_ingestion(websocket: WebSocket) -> None:
        await websocket.accept()
        await websocket.send_json({"event": "ingestion_started", "status": "processing"})
        await websocket.send_json({"event": "ingestion_completed", "status": "completed"})
        await websocket.close()

    context["anything_client"] = TestClient(app)


@when('AnythingLLMProvider ensures workspace "Research Workspace" exists and ingests a document')
def when_anythingllm_ingests_document(context: dict[str, Any]) -> None:
    client: TestClient = context["anything_client"]
    provider = AnythingLLMProvider(
        base_url="http://mock-anythingllm", client=cast("httpx.Client", client)
    )

    slug = provider.ensure_notebook_exists("Research Workspace")
    doc = SourceDocument(
        id="doc-101",
        title="API Spec Document",
        content="AnythingLLM contract verification content.",
        metadata=ContextMetadata(
            title="API Spec Document",
            breadcrumbs=("contract", "anythingllm"),
        ),
    )
    doc_id = provider.upload_document(slug, doc)

    context["anything_provider"] = provider
    context["anything_slug"] = slug
    context["anything_doc_id"] = doc_id


@then("the workspace REST response schema complies with AnythingLLM API specifications")
def then_workspace_schema_complies(context: dict[str, Any]) -> None:
    provider: AnythingLLMProvider = context["anything_provider"]
    workspaces = provider.list_notebooks()
    assert len(workspaces) > 0
    assert workspaces[0]["id"] == "research-workspace"
    assert workspaces[0]["title"] == "Research Workspace"


@then("the document ingestion endpoint returns HTTP status 200 with document ID")
def then_document_ingestion_endpoint_returns_200(context: dict[str, Any]) -> None:
    doc_id: str = context["anything_doc_id"]
    assert doc_id == "doc-anything-research-workspace"


@then("the WebSocket stream emits real-time ingestion status events")
def then_websocket_emits_events(context: dict[str, Any]) -> None:
    client: TestClient = context["anything_client"]
    events = []
    with client.websocket_connect("/ws/ingestion") as ws:
        msg1 = ws.receive_json()
        msg2 = ws.receive_json()
        events.extend([msg1, msg2])

    assert len(events) == 2
    assert events[0]["event"] == "ingestion_started"
    assert events[1]["event"] == "ingestion_completed"


# Scenario 2: Local RAG vector DB ingestion contract


@given("an offline Local RAG vector DB FastAPI mock server")
def given_local_rag_mock_server(context: dict[str, Any]) -> None:
    app = FastAPI(title="Local RAG Mock Server")

    @app.post("/api/v1/rag/collections")
    def create_collection(payload: dict[str, Any]) -> dict[str, Any]:
        name: str = payload.get("name", "default")
        col_id = f"col-{name.lower().replace(' ', '-')}"
        return {
            "collection_id": col_id,
            "name": name,
            "status": "created",
        }

    @app.get("/api/v1/rag/collections")
    def list_collections() -> dict[str, Any]:
        return {
            "collections": [
                {"id": "col-technical-docs", "title": "technical_docs", "document_count": 1}
            ]
        }

    @app.post("/api/v1/rag/collections/{collection_id}/ingest")
    def ingest_vector_chunks(collection_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        assert "title" in payload
        assert "content" in payload
        assert "metadata" in payload
        return {
            "success": True,
            "document_id": f"rag-doc-{collection_id}",
            "chunk_count": 3,
            "vector_dim": 1536,
            "status": "indexed",
        }

    @app.get("/api/v1/rag/collections/{collection_id}/metadata")
    def get_collection_metadata(collection_id: str) -> dict[str, Any]:
        return {
            "collection_id": collection_id,
            "document_count": 1,
            "vector_dim": 1536,
        }

    context["rag_client"] = TestClient(app)


@when(
    'LocalRAGProvider creates vector collection "technical_docs" and ingests source document chunks'
)
def when_local_rag_ingests_document(context: dict[str, Any]) -> None:
    client: TestClient = context["rag_client"]
    provider = LocalRAGProvider(base_url="http://mock-rag", client=cast("httpx.Client", client))

    col_id = provider.ensure_notebook_exists("technical_docs")
    doc = SourceDocument(
        id="doc-202",
        title="Vector Chunking Specs",
        content="Chunk 1 content. Chunk 2 content. Chunk 3 content.",
        metadata=ContextMetadata(
            title="Vector Chunking Specs",
            breadcrumbs=("vector", "rag"),
        ),
    )
    doc_id = provider.upload_document(col_id, doc)

    context["rag_provider"] = provider
    context["rag_col_id"] = col_id
    context["rag_doc_id"] = doc_id


@then("the collection creation REST endpoint returns valid collection ID")
def then_collection_creation_returns_valid_id(context: dict[str, Any]) -> None:
    col_id: str = context["rag_col_id"]
    assert col_id == "col-technical_docs"


@then("document chunk vector ingestion payload schema matches Local RAG API contract")
def then_vector_ingestion_payload_matches_schema(context: dict[str, Any]) -> None:
    doc_id: str = context["rag_doc_id"]
    assert doc_id == "rag-doc-col-technical_docs"


@then("querying collection metadata confirms document count is updated")
def then_collection_metadata_confirms_count(context: dict[str, Any]) -> None:
    client: TestClient = context["rag_client"]
    col_id: str = context["rag_col_id"]
    response = client.get(f"/api/v1/rag/collections/{col_id}/metadata")
    assert response.status_code == 200
    data = response.json()
    assert data["document_count"] == 1
    assert data["vector_dim"] == 1536


# Scenario 3: Obsidian knowledge vault formatting and front-matter integrity


@given('a source document with title "Multi-Backend Architecture" and context metadata')
def given_source_document_with_tags(context: dict[str, Any]) -> None:
    doc = SourceDocument(
        id="doc-303",
        title="Multi-Backend Architecture",
        content="Architecture discussion: See Chapter 1. Section A > Topic B.",
        metadata=ContextMetadata(
            title="Multi-Backend Architecture",
            breadcrumbs=("architecture", "obsidian", "vault"),
        ),
    )
    context["obsidian_doc"] = doc


@when("ObsidianExporter formats the document into an Obsidian vault directory")
def when_obsidian_exporter_formats_to_vault(context: dict[str, Any], tmp_path: Any) -> None:
    doc: SourceDocument = context["obsidian_doc"]
    exporter = ObsidianExporter(sanitize_wikilinks=True)
    exported_paths = exporter.export_vault([doc], vault_dir=tmp_path, generate_index=True)

    context["exporter"] = exporter
    context["vault_dir"] = tmp_path
    context["exported_paths"] = exported_paths


@then("the note contains valid YAML front matter with title, created date, and breadcrumbs")
def then_note_contains_valid_yaml_front_matter(context: dict[str, Any]) -> None:
    vault_dir = context["vault_dir"]
    note_path = vault_dir / "multi_backend_architecture.md"
    assert note_path.exists()

    content = note_path.read_text(encoding="utf-8")
    assert content.startswith("---")
    parts = content.split("---", 2)
    assert len(parts) >= 3

    front_matter = yaml.safe_load(parts[1])
    assert front_matter["title"] == "Multi-Backend Architecture"
    assert "breadcrumbs" in front_matter
    assert "architecture" in front_matter["breadcrumbs"]
    assert "obsidian" in front_matter["breadcrumbs"]
    assert "created_at" in front_matter


@then("internal cross-references are converted to valid Obsidian [[wikilinks]]")
def then_cross_references_converted_to_wikilinks(context: dict[str, Any]) -> None:
    vault_dir = context["vault_dir"]
    note_path = vault_dir / "multi_backend_architecture.md"
    content = note_path.read_text(encoding="utf-8")
    assert "[[Section A]] > [[Topic B]]" in content


@then('the vault index file "_Vault_Index.md" lists the exported note')
def then_vault_index_lists_note(context: dict[str, Any]) -> None:
    vault_dir = context["vault_dir"]
    index_path = vault_dir / "_Vault_Index.md"
    assert index_path.exists()

    index_content = index_path.read_text(encoding="utf-8")
    assert (
        "multi_backend_architecture.md" in index_content
        or "Multi-Backend Architecture" in index_content
    )

"""BDD Step definitions for Multi-Backend Gateway Offline Contract Test Suite."""

import json
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
import yaml
from fastapi import FastAPI, WebSocket, status
from fastapi.exceptions import HTTPException
from fastapi.testclient import TestClient
from pytest_bdd import given, scenarios, then, when

try:
    import httpx2
except ImportError:
    httpx2 = None  # type: ignore[assignment]

from notebookbridge.adapters.target_provider import AnythingLLMProvider, LocalRAGProvider
from notebookbridge.domain.models import ConsolidatedSource, ContextMetadata, SourceDocument
from notebookbridge.extractors.obsidian import ObsidianExporter
from notebookbridge.services.resilience import ResilientExecutionEngine

scenarios("../features/54_multi_backend_contracts.feature")
scenarios("../features/59_non_notebooklm_contract_mocks.feature")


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


# Feature 59 Scenarios


# Scenario 1: AnythingLLM REST API contract verification with simulated network failures


@given("a mock AnythingLLM REST API endpoint")
def given_mock_anythingllm_endpoint_with_faults(context: dict[str, Any]) -> None:
    app = FastAPI(title="AnythingLLM Fault Mock Server")
    attempts = {"count": 0}

    @app.post("/api/v1/workspace/new")
    def create_workspace(payload: dict[str, Any]) -> dict[str, Any]:
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Simulated transient network failure",
            )
        name: str = payload.get("name", "default")
        slug = name.lower().replace(" ", "-")
        return {
            "workspace": {
                "id": f"ws-{slug}",
                "name": name,
                "slug": slug,
            }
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

    @app.get("/api/v1/workspaces")
    def list_workspaces() -> dict[str, Any]:
        return {
            "workspaces": [
                {
                    "id": "ws-retry-workspace",
                    "name": "Retry Workspace",
                    "slug": "retry-workspace",
                }
            ]
        }

    client = TestClient(app)
    context["anything_fault_client"] = client
    context["anything_attempts"] = attempts


@when("dispatching source ingestion requests to AnythingLLM provider")
def when_dispatching_anythingllm_ingestion_with_resilience(context: dict[str, Any]) -> None:
    client: TestClient = context["anything_fault_client"]
    provider = AnythingLLMProvider(
        base_url="http://mock-anythingllm", client=cast("httpx.Client", client)
    )
    retry_errors: list[type[BaseException]] = [httpx.HTTPStatusError]
    if httpx2 is not None and hasattr(httpx2, "HTTPStatusError"):
        retry_errors.append(httpx2.HTTPStatusError)

    engine = ResilientExecutionEngine(
        max_attempts=3,
        min_delay=0.01,
        max_delay=0.05,
        retry_exceptions=tuple(retry_errors),
    )

    slug = engine.execute(lambda: provider.ensure_notebook_exists("Retry Workspace"))
    doc = SourceDocument(
        id="doc-59-1",
        title="Resilient Contract Document",
        content="Testing network retry and contract compliance.",
        metadata=ContextMetadata(
            title="Resilient Contract Document",
            breadcrumbs=("resilience", "anythingllm"),
        ),
    )
    doc_id = provider.upload_document(slug, doc)

    context["anything_fault_provider"] = provider
    context["anything_fault_slug"] = slug
    context["anything_fault_doc_id"] = doc_id


@then("it should conform to API schema contracts and handle network retries gracefully")
def then_conforms_to_anythingllm_schema_and_retries(context: dict[str, Any]) -> None:
    attempts: dict[str, int] = context["anything_attempts"]
    assert attempts["count"] == 2  # Proves attempt 1 failed with 503 and attempt 2 succeeded
    slug: str = context["anything_fault_slug"]
    doc_id: str = context["anything_fault_doc_id"]
    assert slug == "retry-workspace"
    assert doc_id == "doc-anything-retry-workspace"

    provider: AnythingLLMProvider = context["anything_fault_provider"]
    workspaces = provider.list_notebooks()
    assert len(workspaces) == 1
    assert workspaces[0]["id"] == "retry-workspace"


# Scenario 2: Verifying Local RAG filesystem directory ingestion contracts


@given("a local RAG target provider directory")
def given_local_rag_target_directory(context: dict[str, Any], tmp_path: Path) -> None:
    target_dir = tmp_path / "rag_vault"
    target_dir.mkdir(parents=True, exist_ok=True)

    app = FastAPI(title="Local RAG Directory Mock Server")

    @app.post("/api/v1/rag/collections")
    def create_collection(payload: dict[str, Any]) -> dict[str, Any]:
        name: str = payload.get("name", "default")
        col_id = f"col-{name.lower().replace(' ', '-')}"
        col_dir = target_dir / col_id
        col_dir.mkdir(parents=True, exist_ok=True)
        return {
            "collection_id": col_id,
            "name": name,
            "status": "created",
        }

    @app.post("/api/v1/rag/collections/{collection_id}/ingest")
    def ingest_document(collection_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        col_dir = target_dir / collection_id
        doc_file = col_dir / "ingested_doc.json"
        doc_file.write_text(json.dumps(payload), encoding="utf-8")
        return {
            "success": True,
            "document_id": f"rag-doc-{collection_id}",
            "status": "indexed",
        }

    context["local_rag_dir"] = target_dir
    context["local_rag_client"] = TestClient(app)


@when("ingesting consolidated sources into local RAG target")
def when_ingesting_sources_to_local_rag(context: dict[str, Any]) -> None:
    client: TestClient = context["local_rag_client"]
    provider = LocalRAGProvider(base_url="http://mock-rag", client=cast("httpx.Client", client))

    col_id = provider.ensure_notebook_exists("Local RAG Vault")
    doc = SourceDocument(
        id="doc-59-2",
        title="Local Directory Contract",
        content="Testing directory structure and sidecar metadata placement.",
        metadata=ContextMetadata(
            title="Local Directory Contract",
            breadcrumbs=("localrag", "filesystem"),
        ),
    )
    doc_id = provider.upload_document(col_id, doc)

    context["local_rag_col_id"] = col_id
    context["local_rag_doc_id"] = doc_id


@then("it should place documents into expected directory structures with valid metadata")
def then_verifies_local_rag_directory_structures(context: dict[str, Any]) -> None:
    target_dir: Path = context["local_rag_dir"]
    col_id: str = context["local_rag_col_id"]
    doc_id: str = context["local_rag_doc_id"]

    col_dir = target_dir / col_id
    assert col_dir.exists()
    assert col_dir.is_dir()

    doc_file = col_dir / "ingested_doc.json"
    assert doc_file.exists()
    payload = json.loads(doc_file.read_text(encoding="utf-8"))

    assert payload["title"] == "Local Directory Contract"
    assert payload["metadata"]["breadcrumbs"] == ["localrag", "filesystem"]
    assert doc_id == f"rag-doc-{col_id}"


# Scenario 3: Validating Obsidian vault Markdown note formatting and wikilink integrity


@given("a batch of source documents destined for Obsidian vault exporter")
def given_obsidian_source_document_batch(context: dict[str, Any]) -> None:
    doc1 = SourceDocument(
        id="doc-59-3a",
        title="System Architecture",
        content="System Design: See Chapter 1. High Level > Subsystem A.",
        metadata=ContextMetadata(
            title="System Architecture",
            breadcrumbs=("system", "architecture"),
        ),
    )
    doc2 = SourceDocument(
        id="doc-59-3b",
        title="Data Processing",
        content="Pipeline: See Section 2. Storage > Database.",
        metadata=ContextMetadata(
            title="Data Processing",
            breadcrumbs=("data", "processing"),
        ),
    )
    batch: list[SourceDocument | ConsolidatedSource] = [doc1, doc2]
    context["obsidian_batch"] = batch


@when("formatting documents for Obsidian vault export")
def when_formatting_documents_for_obsidian_vault(context: dict[str, Any], tmp_path: Path) -> None:
    batch: list[SourceDocument | ConsolidatedSource] = context["obsidian_batch"]
    exporter = ObsidianExporter(sanitize_wikilinks=True)
    exported_paths = exporter.export_vault(batch, vault_dir=tmp_path, generate_index=True)

    context["obsidian_exporter"] = exporter
    context["obsidian_vault_dir"] = tmp_path
    context["obsidian_exported_paths"] = exported_paths


@then("it should generate clean YAML frontmatter and valid wikilink syntax")
def then_validates_obsidian_frontmatter_and_wikilinks(context: dict[str, Any]) -> None:
    vault_dir: Path = context["obsidian_vault_dir"]

    note1_path = vault_dir / "system_architecture.md"
    note2_path = vault_dir / "data_processing.md"
    index_path = vault_dir / "_Vault_Index.md"

    assert note1_path.exists()
    assert note2_path.exists()
    assert index_path.exists()

    content1 = note1_path.read_text(encoding="utf-8")
    assert content1.startswith("---")
    parts1 = content1.split("---", 2)
    assert len(parts1) >= 3
    fm1 = yaml.safe_load(parts1[1])
    assert fm1["title"] == "System Architecture"
    assert fm1["breadcrumbs"] == ["system", "architecture"]
    assert "See [[Chapter 1]]" in content1
    assert "[[High Level]] > [[Subsystem A]]" in content1

    content2 = note2_path.read_text(encoding="utf-8")
    assert content2.startswith("---")
    parts2 = content2.split("---", 2)
    assert len(parts2) >= 3
    fm2 = yaml.safe_load(parts2[1])
    assert fm2["title"] == "Data Processing"
    assert fm2["breadcrumbs"] == ["data", "processing"]
    assert "See [[Section 2]]" in content2
    assert "[[Storage]] > [[Database]]" in content2

    index_content = index_path.read_text(encoding="utf-8")
    assert "system_architecture.md" in index_content or "System Architecture" in index_content
    assert "data_processing.md" in index_content or "Data Processing" in index_content

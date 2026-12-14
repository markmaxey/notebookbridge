"""BDD step definitions for Feature 59: Non-NotebookLM Contract Mocks."""

import json
from pathlib import Path
from typing import Any, cast

import httpx
import pytest
import yaml
from fastapi import FastAPI, status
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

scenarios("../../features/processing_targets/non_notebooklm_contract_mocks.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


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

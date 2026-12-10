"""pytest-bdd step definitions for 36_web_dashboard_rag.feature."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, parsers, scenarios, then, when

from notebooklm.gui.web_dashboard import WebDashboard
from notebooklm.services.rag_service import RAGPipelineService
from notebooklm.services.vector_search import VectorSearchEngine

scenarios("../features/36_web_dashboard_rag.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared test context dictionary."""
    return {}


@given("a WebDashboard application with indexed sample documents")
def given_dashboard_with_indexed_docs(context: dict[str, Any]) -> None:
    """Instantiate WebDashboard with populated VectorSearchEngine and RAGPipelineService."""
    vector_engine = VectorSearchEngine()
    vector_engine.index_document(
        source_id="doc_101",
        content="NotebookLM architecture uses FastAPI web dashboard and vector search pipeline.",
    )
    rag_service = RAGPipelineService(vector_engine=vector_engine)
    dashboard = WebDashboard(vector_engine=vector_engine, rag_service=rag_service)
    client = TestClient(dashboard.app)

    context["vector_engine"] = vector_engine
    context["rag_service"] = rag_service
    context["dashboard"] = dashboard
    context["client"] = client


@given("a WebDashboard application")
def given_plain_web_dashboard(context: dict[str, Any]) -> None:
    """Instantiate plain WebDashboard and TestClient."""
    dashboard = WebDashboard()
    client = TestClient(dashboard.app)
    context["dashboard"] = dashboard
    context["client"] = client


@when(parsers.parse('a RAG query POST request is sent to "{path}" with query "{query_text}"'))
def when_rag_query_posted(context: dict[str, Any], path: str, query_text: str) -> None:
    """Send POST request to RAG query endpoint."""
    client: TestClient = context["client"]
    response = client.post(path, json={"query": query_text, "top_k": 5})
    context["response"] = response


@when(parsers.parse('a search POST request is sent to "{path}" with query "{query_text}"'))
def when_search_posted(context: dict[str, Any], path: str, query_text: str) -> None:
    """Send POST request to vector search endpoint."""
    client: TestClient = context["client"]
    response = client.post(path, json={"query": query_text, "top_k": 5})
    context["response"] = response


@when(parsers.parse('requesting GET "{path}"'))
def when_requesting_get(context: dict[str, Any], path: str) -> None:
    """Send GET request to given path."""
    client: TestClient = context["client"]
    response = client.get(path)
    context["response"] = response


@then(parsers.parse("the REST response status code should be {status_code:d}"))
def then_response_status_code(context: dict[str, Any], status_code: int) -> None:
    """Verify HTTP response status code."""
    response = context["response"]
    assert response.status_code == status_code


@then(
    parsers.parse(
        'the response payload should contain "query", "synthesis_text", '
        '"citations", and "context_chunks"'
    )
)
def then_rag_response_payload(context: dict[str, Any]) -> None:
    """Verify RAG query response dictionary structure."""
    response = context["response"]
    data = response.json()
    assert "query" in data
    assert "synthesis_text" in data
    assert "citations" in data
    assert "context_chunks" in data


@then(parsers.parse('the response payload should contain "hits" and "total_hits"'))
def then_search_response_payload(context: dict[str, Any]) -> None:
    """Verify vector search response dictionary structure."""
    response = context["response"]
    data = response.json()
    assert "hits" in data
    assert "total_hits" in data


@then("the response payload should contain index statistics")
def then_stats_response_payload(context: dict[str, Any]) -> None:
    """Verify vector statistics response dictionary structure."""
    response = context["response"]
    data = response.json()
    assert isinstance(data, dict)
    assert "total_chunks" in data


@then(parsers.parse('the response body should contain "{expected_text}"'))
def then_response_body_contains(context: dict[str, Any], expected_text: str) -> None:
    """Verify text snippet in HTML response body."""
    response = context["response"]
    assert expected_text in response.text

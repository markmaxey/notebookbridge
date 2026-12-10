"""pytest-bdd step definitions and tests for Local RAG Pipeline Service."""

from typing import Any

from pytest_bdd import given, parsers, scenarios, then, when

from notebooklm.domain.vector import RAGResponse, SearchResult
from notebooklm.services.rag_service import (
    CitationTracker,
    PromptBuilder,
    RAGPipelineService,
)
from notebooklm.services.vector_search import VectorSearchEngine

scenarios("../features/35_rag_pipeline.feature")


# --- Scenario 1: Assembling RAG prompt context and citations for local query ---


@given(
    'indexed vector documents about "NotebookLM Ingestion Policy"',
    target_fixture="context",
)
def step_given_indexed_documents() -> dict[str, Any]:
    service = RAGPipelineService()
    service.vector_engine.index_document(
        source_id="policy_doc",
        content=(
            "NotebookLM Ingestion Policy specifies respecting robots.txt files and "
            "ethical web site crawling rules for vector retrieval."
        ),
        metadata={"topic": "NotebookLM Ingestion Policy"},
    )
    return {"service": service, "response": None, "prompt": ""}


@when(parsers.parse('a RAG query "{query}" is submitted to RAGPipelineService'))
def step_when_query_submitted(context: dict[str, Any], query: str) -> None:
    service: RAGPipelineService = context["service"]
    response = service.query(query)
    prompt = service.build_prompt(query, response.context_chunks)
    context["response"] = response
    context["prompt"] = prompt


@then("the pipeline should retrieve top matching document chunks")
def step_then_retrieve_chunks(context: dict[str, Any]) -> None:
    response: RAGResponse = context["response"]
    assert len(response.context_chunks) > 0
    assert isinstance(response.context_chunks[0], SearchResult)


@then("assemble a structured RAG prompt containing source citations")
def step_then_check_rag_prompt(context: dict[str, Any]) -> None:
    prompt: str = context["prompt"]
    assert "Context:" in prompt
    assert "Source: policy_doc" in prompt
    assert "robots.txt" in prompt
    assert "Query:" in prompt


@then("produce a RAGResponse with valid citations and context chunks")
def step_then_check_rag_response(context: dict[str, Any]) -> None:
    response: RAGResponse = context["response"]
    assert isinstance(response, RAGResponse)
    assert len(response.citations) == len(response.context_chunks)
    for cit in response.citations:
        assert "source_id" in cit
        assert "chunk_id" in cit
        assert "score" in cit
        assert "start_char" in cit
        assert "end_char" in cit
        assert cit["source_id"] == "policy_doc"
    assert len(response.synthesis_text) > 0


# --- Scenario 2: RAG query with metadata filter and custom top_k ---


@given(
    'a RAG pipeline service with documents indexed under categories "science" and "cooking"',
    target_fixture="context",
)
def step_given_service_with_categories() -> dict[str, Any]:
    service = RAGPipelineService()
    service.vector_engine.index_document(
        source_id="sci_1",
        content="Quantum physics and relativity in modern science.",
        metadata={"category": "science"},
    )
    service.vector_engine.index_document(
        source_id="cook_1",
        content="Baking bread and cooking recipe with flour and yeast.",
        metadata={"category": "cooking"},
    )
    service.vector_engine.index_document(
        source_id="cook_2",
        content="Secret soup cooking recipe with vegetables and herbs.",
        metadata={"category": "cooking"},
    )
    service.vector_engine.index_document(
        source_id="cook_3",
        content="Grilling steak cooking recipe with garlic butter.",
        metadata={"category": "cooking"},
    )
    return {"service": service, "response": None}


@when(
    parsers.parse(
        'executing a RAG query "{query}" with top_k {top_k:d} '
        'and metadata filter category "{category}"'
    )
)
def step_when_query_with_filter(
    context: dict[str, Any], query: str, top_k: int, category: str
) -> None:
    service: RAGPipelineService = context["service"]
    response = service.query(
        query=query,
        top_k=top_k,
        metadata_filter={"category": category},
    )
    context["response"] = response


@then(parsers.parse("the RAGResponse context chunks should contain at most {max_count:d} items"))
def step_then_check_max_items(context: dict[str, Any], max_count: int) -> None:
    response: RAGResponse = context["response"]
    assert len(response.context_chunks) <= max_count


@then(parsers.parse('all context chunks in the RAGResponse should match category "{category}"'))
def step_then_check_category_match(context: dict[str, Any], category: str) -> None:
    response: RAGResponse = context["response"]
    assert len(response.context_chunks) > 0
    for res in response.context_chunks:
        assert res.chunk.metadata.get("category") == category


# --- Scenario 3: RAG query when vector store is empty or has no matches ---


@given("an empty RAG pipeline service", target_fixture="context")
def step_given_empty_service() -> dict[str, Any]:
    return {"service": RAGPipelineService(), "response": None}


@when(parsers.parse('executing a RAG query "{query}"'))
def step_when_query_empty(context: dict[str, Any], query: str) -> None:
    service: RAGPipelineService = context["service"]
    response = service.query(query)
    context["response"] = response


@then("the RAGResponse context chunks and citations should be empty")
def step_then_check_empty_response(context: dict[str, Any]) -> None:
    response: RAGResponse = context["response"]
    assert response.context_chunks == []
    assert response.citations == []


@then("the synthesis text should indicate no relevant context was found")
def step_then_check_synthesis_empty(context: dict[str, Any]) -> None:
    response: RAGResponse = context["response"]
    assert "No relevant context found" in response.synthesis_text


# --- Unit Tests for Helper Classes and Edge Cases ---


def test_prompt_builder_empty() -> None:
    prompt = PromptBuilder.build_prompt("test query", [])
    assert "No relevant context found" in prompt
    assert "Query: test query" in prompt


def test_citation_tracker_empty() -> None:
    citations = CitationTracker.extract_citations([])
    assert citations == []


def test_rag_pipeline_service_custom_engine() -> None:
    engine = VectorSearchEngine()
    engine.index_document("doc1", "Custom vector engine test content.")
    service = RAGPipelineService(vector_engine=engine)
    assert service.vector_engine is engine
    res = service.query("Custom vector engine")
    assert len(res.context_chunks) == 1
    assert res.citations[0]["source_id"] == "doc1"

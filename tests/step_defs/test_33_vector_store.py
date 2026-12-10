"""pytest-bdd step definitions and tests for vector store and search engine."""

from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebooklm.adapters.vector_store import InMemoryVectorStore, calculate_cosine_similarity
from notebooklm.domain.vector import (
    DocumentChunk,
    SearchResult,
    VectorStoreProtocol,
)
from notebooklm.services.vector_search import VectorSearchEngine

scenarios("../features/33_vector_store.feature")


# --- Scenario 1: Document chunking and indexing ---


@given("a vector search engine instance", target_fixture="context")
def step_given_engine_instance() -> dict[str, Any]:
    return {
        "engine": VectorSearchEngine(),
        "chunks": [],
        "results": [],
        "stats": {},
    }


INDEXING_STEP_TEXT = (
    'indexing a document with source_id "doc_101" and long text content using '
    "chunk size 50 and overlap 10"
)


@when(INDEXING_STEP_TEXT)
def step_index_doc(context: dict[str, Any]) -> None:
    text = "The quick brown fox jumps over the lazy dog. " * 5
    chunks = context["engine"].index_document(
        source_id="doc_101",
        content=text,
        metadata={"author": "Alice"},
        chunk_size=50,
        overlap=10,
    )
    context["chunks"] = chunks
    context["text"] = text


CHUNK_SPANS_STEP_TEXT = (
    "the document should be split into multiple chunks with correct character "
    "spans and token counts"
)


@then(CHUNK_SPANS_STEP_TEXT)
def step_check_chunk_spans(context: dict[str, Any]) -> None:
    chunks: list[DocumentChunk] = context["chunks"]
    assert len(chunks) > 1
    for i, c in enumerate(chunks):
        assert c.chunk_id == f"doc_101_chunk_{i}"
        assert c.source_id == "doc_101"
        assert c.chunk_index == i
        assert c.end_char - c.start_char <= 50
        assert c.token_count == len(c.text.split())
        assert c.metadata == {"author": "Alice"}


@then("all generated chunks and embeddings should be stored in the vector store")
def step_check_store_populated(context: dict[str, Any]) -> None:
    stats = context["engine"].get_index_stats()
    assert stats["total_chunks"] == len(context["chunks"])
    assert stats["total_embeddings"] == len(context["chunks"])


# --- Scenario 2: Semantic similarity search returning ranked hits ---


@given(
    "a vector search engine with indexed documents about Python and baking",
    target_fixture="context",
)
def step_given_engine_python_baking() -> dict[str, Any]:
    engine = VectorSearchEngine()
    engine.index_document(
        source_id="python_doc",
        content="Python data science machine learning programming algorithms",
        metadata={"category": "science"},
    )
    engine.index_document(
        source_id="baking_doc",
        content="Baking chocolate chip cookies in an oven flour sugar butter recipe",
        metadata={"category": "cooking"},
    )
    return {"engine": engine, "results": [], "stats": {}}


@when('searching for query "Python machine learning" with top_k 2')
def step_search_python(context: dict[str, Any]) -> None:
    context["results"] = context["engine"].search(
        query="Python machine learning",
        top_k=2,
    )


@then("the search results should return top ranked hits sorted by similarity score descending")
def step_check_ranked_results(context: dict[str, Any]) -> None:
    results: list[SearchResult] = context["results"]
    assert len(results) == 2
    assert results[0].score >= results[1].score


@then("the top hit should correspond to the Python data science document")
def step_check_top_hit_python(context: dict[str, Any]) -> None:
    results: list[SearchResult] = context["results"]
    assert results[0].chunk.source_id == "python_doc"


# --- Scenario 3: Metadata filtering on search results ---


@given(
    "a vector search engine with documents indexed under different categories",
    target_fixture="context",
)
def step_given_engine_categories() -> dict[str, Any]:
    engine = VectorSearchEngine()
    engine.index_document(
        source_id="sci_1",
        content="Data structures and computer science programming",
        metadata={"category": "science", "dept": "engineering"},
    )
    engine.index_document(
        source_id="art_1",
        content="Data visualization in fine art and design",
        metadata={"category": "art", "dept": "design"},
    )
    return {"engine": engine, "results": []}


@when('searching for query "data" with metadata filter category "science"')
def step_search_with_filter(context: dict[str, Any]) -> None:
    context["results"] = context["engine"].search(
        query="data",
        top_k=5,
        metadata_filter={"category": "science"},
    )


@then("search results should only include document chunks matching the metadata filter")
def step_check_filtered_results(context: dict[str, Any]) -> None:
    results: list[SearchResult] = context["results"]
    assert len(results) > 0
    for res in results:
        assert res.chunk.metadata.get("category") == "science"
        assert res.chunk.source_id == "sci_1"


# --- Scenario 4: Index statistics ---


@given("a vector search engine with 2 indexed documents", target_fixture="context")
def step_given_engine_two_docs() -> dict[str, Any]:
    engine = VectorSearchEngine()
    engine.index_document("doc_a", "First document content for testing stats.")
    engine.index_document("doc_b", "Second document content for testing stats.")
    return {"engine": engine, "stats": {}}


@when("requesting index statistics")
def step_get_stats(context: dict[str, Any]) -> None:
    context["stats"] = context["engine"].get_index_stats()


@then("the index stats should accurately report total_chunks and total_embeddings")
def step_check_stats(context: dict[str, Any]) -> None:
    stats = context["stats"]
    assert stats["total_chunks"] == 2
    assert stats["total_embeddings"] == 2


# --- Unit Tests for Protocol, Cosine Similarity, and Edge Cases ---


def test_vector_store_protocol_conformance() -> None:
    store = InMemoryVectorStore()
    assert isinstance(store, VectorStoreProtocol)


def test_cosine_similarity_edge_cases() -> None:
    # Zero vector
    sim, dist = calculate_cosine_similarity([0.0, 0.0], [1.0, 1.0])
    assert sim == 0.0
    assert dist == 1.0

    # Identical vectors
    sim, dist = calculate_cosine_similarity([1.0, 2.0, 3.0], [1.0, 2.0, 3.0])
    assert pytest.approx(sim, 1e-6) == 1.0
    assert pytest.approx(dist, 1e-6) == 0.0

    # Orthogonal vectors
    sim, dist = calculate_cosine_similarity([1.0, 0.0], [0.0, 1.0])
    assert pytest.approx(sim, 1e-6) == 0.0
    assert pytest.approx(dist, 1e-6) == 1.0


def test_vector_search_engine_validation() -> None:
    engine = VectorSearchEngine()
    with pytest.raises(ValueError, match="chunk_size must be greater than 0"):
        engine.index_document("doc1", "text", chunk_size=0)

    with pytest.raises(ValueError, match="overlap must be non-negative and less than chunk_size"):
        engine.index_document("doc1", "text", chunk_size=50, overlap=50)


def test_empty_content_indexing() -> None:
    engine = VectorSearchEngine()
    chunks = engine.index_document("doc_empty", "")
    assert chunks == []
    assert engine.get_index_stats() == {"total_chunks": 0, "total_embeddings": 0}

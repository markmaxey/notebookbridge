"""pytest-bdd step definitions and tests for disk-backed SQLite vector store."""

from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebooklm.adapters.sqlite_vector_store import SQLiteVecStore, SQLiteVectorStore
from notebooklm.domain.vector import (
    DocumentChunk,
    VectorEmbedding,
    VectorStoreProtocol,
)

scenarios("../features/39_sqlite_vector_store.feature")


# --- Scenario 1: Persistent vector indexing and cross-session retrieval ---


@given("a temporary SQLite database vector store", target_fixture="context")
def step_given_temp_sqlite_store(tmp_path: Path) -> dict[str, Any]:
    db_file = tmp_path / "vectors.db"
    store = SQLiteVecStore(db_file)
    return {
        "db_path": db_file,
        "store": store,
        "indexed_chunks": [],
        "indexed_embeddings": [],
        "results": [],
    }


@when("5 document chunks with embeddings are indexed into the SQLite store")
def step_index_5_chunks(context: dict[str, Any]) -> None:
    store: SQLiteVecStore = context["store"]
    chunks: list[DocumentChunk] = []
    embeddings: list[VectorEmbedding] = []

    for i in range(5):
        chunk_id = f"chunk_{i}"
        chunks.append(
            DocumentChunk(
                chunk_id=chunk_id,
                source_id="doc_test",
                text=f"Sample chunk text number {i}",
                chunk_index=i,
                start_char=i * 20,
                end_char=(i + 1) * 20,
                token_count=5,
                metadata={"index": i, "category": "even" if i % 2 == 0 else "odd"},
            )
        )
        # Vector embeddings with distinct component values
        vec = [0.0] * 5
        vec[i] = 1.0
        embeddings.append(
            VectorEmbedding(
                chunk_id=chunk_id,
                embedding=vec,
                model_name="test-model",
            )
        )

    store.add_chunks(chunks, embeddings)
    context["indexed_chunks"] = chunks
    context["indexed_embeddings"] = embeddings


@when("the vector store instance is closed and re-opened from disk")
def step_close_and_reopen_store(context: dict[str, Any]) -> None:
    store: SQLiteVecStore = context["store"]
    store.close()
    context["store"] = SQLiteVecStore(context["db_path"])


@then("querying the store with a vector should return the top matching chunk")
def step_query_top_matching_chunk(context: dict[str, Any]) -> None:
    store: SQLiteVecStore = context["store"]
    query = [0.0, 0.0, 1.0, 0.0, 0.0]  # Matches chunk_2
    results = store.search(query_embedding=query, top_k=1)
    assert len(results) == 1
    assert results[0].chunk.chunk_id == "chunk_2"
    assert results[0].chunk.metadata["index"] == 2
    assert results[0].score > 0.99


@then("the total indexed chunk count should equal 5")
def step_check_total_indexed_count(context: dict[str, Any]) -> None:
    store: SQLiteVecStore = context["store"]
    stats = store.get_stats()
    assert stats["total_chunks"] == 5
    assert stats["total_embeddings"] == 5
    store.close()


# --- Unit Tests & Protocol Conformance ---


def test_sqlite_vector_store_protocol_conformance() -> None:
    store = SQLiteVecStore()
    assert isinstance(store, VectorStoreProtocol)
    store.close()


def test_sqlite_vector_store_alias() -> None:
    assert SQLiteVectorStore is SQLiteVecStore


def test_sqlite_vector_store_context_manager(tmp_path: Path) -> None:
    db_file = tmp_path / "ctx_test.db"
    with SQLiteVecStore(db_file) as store:
        chunk = DocumentChunk(
            chunk_id="c1",
            source_id="s1",
            text="hello context manager",
            chunk_index=0,
            start_char=0,
            end_char=21,
            token_count=3,
            metadata={"key": "val"},
        )
        emb = VectorEmbedding(chunk_id="c1", embedding=[1.0, 0.0])
        store.add_chunks([chunk], [emb])
        stats = store.get_stats()
        assert stats["total_chunks"] == 1

    # Store closed automatically
    with pytest.raises(RuntimeError, match="Database connection is closed"):
        store.get_stats()


def test_sqlite_vector_store_metadata_filtering(tmp_path: Path) -> None:
    db_file = tmp_path / "meta_test.db"
    with SQLiteVecStore(db_file) as store:
        c1 = DocumentChunk("c1", "s1", "cat doc", 0, 0, 7, 2, {"animal": "cat", "group": "A"})
        c2 = DocumentChunk("c2", "s1", "dog doc", 1, 8, 15, 2, {"animal": "dog", "group": "A"})
        c3 = DocumentChunk("c3", "s1", "bird doc", 2, 16, 24, 2, {"animal": "bird", "group": "B"})

        e1 = VectorEmbedding("c1", [1.0, 0.0])
        e2 = VectorEmbedding("c2", [0.9, 0.1])
        e3 = VectorEmbedding("c3", [0.8, 0.2])

        store.add_chunks([c1, c2, c3], [e1, e2, e3])

        # Filter group A
        res_a = store.search([1.0, 0.0], top_k=5, metadata_filter={"group": "A"})
        assert len(res_a) == 2
        chunk_ids = {r.chunk.chunk_id for r in res_a}
        assert chunk_ids == {"c1", "c2"}

        # Filter animal cat
        res_cat = store.search([1.0, 0.0], top_k=5, metadata_filter={"animal": "cat"})
        assert len(res_cat) == 1
        assert res_cat[0].chunk.chunk_id == "c1"


def test_sqlite_vector_store_upsert(tmp_path: Path) -> None:
    db_file = tmp_path / "upsert_test.db"
    with SQLiteVecStore(db_file) as store:
        c1 = DocumentChunk("c1", "s1", "initial text", 0, 0, 12, 2)
        e1 = VectorEmbedding("c1", [1.0, 0.0])
        store.add_chunks([c1], [e1])

        # Update c1 with new text and embedding
        c1_updated = DocumentChunk("c1", "s1", "updated text", 0, 0, 12, 2, {"updated": True})
        e1_updated = VectorEmbedding("c1", [0.0, 1.0])
        store.add_chunks([c1_updated], [e1_updated])

        stats = store.get_stats()
        assert stats["total_chunks"] == 1
        assert stats["total_embeddings"] == 1

        results = store.search([0.0, 1.0], top_k=1)
        assert len(results) == 1
        assert results[0].chunk.text == "updated text"
        assert results[0].chunk.metadata == {"updated": True}


def test_closed_store_raises_runtime_error() -> None:
    store = SQLiteVecStore(":memory:")
    store.close()
    with pytest.raises(RuntimeError, match="Database connection is closed"):
        store.add_chunks([], [])

    with pytest.raises(RuntimeError, match="Database connection is closed"):
        store.search([1.0, 0.0])

    with pytest.raises(RuntimeError, match="Database connection is closed"):
        store.get_stats()

"""SQLite-backed persistent vector store adapter with cosine similarity search."""

import json
import sqlite3
from pathlib import Path
from types import TracebackType
from typing import Any, Self

from notebooklm.adapters.vector_store import calculate_cosine_similarity
from notebooklm.domain.vector import (
    DocumentChunk,
    SearchResult,
    VectorEmbedding,
)

ERR_CLOSED_DB = "Database connection is closed."


class SQLiteVecStore:
    """Disk-backed SQLite vector store implementing VectorStoreProtocol."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._db_path = str(db_path)
        self._closed = False
        self._conn = sqlite3.connect(self._db_path)
        self._init_db()

    def _init_db(self) -> None:
        """Initialize database schema for document chunks and vector embeddings."""
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS document_chunks (
                    chunk_id TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL,
                    text TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    start_char INTEGER NOT NULL,
                    end_char INTEGER NOT NULL,
                    token_count INTEGER NOT NULL,
                    metadata TEXT NOT NULL
                );
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS vector_embeddings (
                    chunk_id TEXT PRIMARY KEY,
                    embedding TEXT NOT NULL,
                    model_name TEXT NOT NULL,
                    FOREIGN KEY (chunk_id) REFERENCES document_chunks(chunk_id) ON DELETE CASCADE
                );
                """
            )

    def _ensure_open(self) -> None:
        """Raise RuntimeError if database connection is closed."""
        if self._closed:
            raise RuntimeError(ERR_CLOSED_DB)

    def add_chunks(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[VectorEmbedding],
    ) -> None:
        """Add or update document chunks and embeddings in SQLite transactions."""
        self._ensure_open()

        with self._conn:
            for chunk in chunks:
                self._conn.execute(
                    """
                    INSERT INTO document_chunks (
                        chunk_id, source_id, text, chunk_index,
                        start_char, end_char, token_count, metadata
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(chunk_id) DO UPDATE SET
                        source_id=excluded.source_id,
                        text=excluded.text,
                        chunk_index=excluded.chunk_index,
                        start_char=excluded.start_char,
                        end_char=excluded.end_char,
                        token_count=excluded.token_count,
                        metadata=excluded.metadata
                    ;
                    """,
                    (
                        chunk.chunk_id,
                        chunk.source_id,
                        chunk.text,
                        chunk.chunk_index,
                        chunk.start_char,
                        chunk.end_char,
                        chunk.token_count,
                        json.dumps(chunk.metadata),
                    ),
                )

            for emb in embeddings:
                self._conn.execute(
                    """
                    INSERT INTO vector_embeddings (
                        chunk_id, embedding, model_name
                    ) VALUES (?, ?, ?)
                    ON CONFLICT(chunk_id) DO UPDATE SET
                        embedding=excluded.embedding,
                        model_name=excluded.model_name
                    ;
                    """,
                    (
                        emb.chunk_id,
                        json.dumps(emb.embedding),
                        emb.model_name,
                    ),
                )

    def search(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[SearchResult]:
        """Search top_k matching document chunks using cosine similarity and filtering."""
        self._ensure_open()
        if top_k <= 0:
            return []

        cursor = self._conn.cursor()
        cursor.execute(
            """
            SELECT c.chunk_id, c.source_id, c.text, c.chunk_index,
                   c.start_char, c.end_char, c.token_count, c.metadata, e.embedding
            FROM document_chunks c
            JOIN vector_embeddings e ON c.chunk_id = e.chunk_id
            """
        )
        rows = cursor.fetchall()

        results: list[SearchResult] = []
        for row in rows:
            (
                chunk_id,
                source_id,
                text,
                chunk_index,
                start_char,
                end_char,
                token_count,
                meta_str,
                emb_str,
            ) = row
            metadata: dict[str, Any] = json.loads(meta_str)

            if metadata_filter:
                match = all(k in metadata and metadata[k] == v for k, v in metadata_filter.items())
                if not match:
                    continue

            chunk = DocumentChunk(
                chunk_id=chunk_id,
                source_id=source_id,
                text=text,
                chunk_index=chunk_index,
                start_char=start_char,
                end_char=end_char,
                token_count=token_count,
                metadata=metadata,
            )
            emb_vector: list[float] = json.loads(emb_str)
            score, distance = calculate_cosine_similarity(query_embedding, emb_vector)
            results.append(SearchResult(chunk=chunk, score=score, distance=distance))

        results.sort(key=lambda r: r.score, reverse=True)
        return results[:top_k]

    def get_stats(self) -> dict[str, Any]:
        """Return total chunk and embedding count stored in SQLite database."""
        self._ensure_open()
        cursor = self._conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM document_chunks")
        total_chunks = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM vector_embeddings")
        total_embeddings = cursor.fetchone()[0]
        return {
            "total_chunks": total_chunks,
            "total_embeddings": total_embeddings,
        }

    def close(self) -> None:
        """Close SQLite database connection."""
        if not self._closed:
            self._conn.close()
            self._closed = True

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()


SQLiteVectorStore = SQLiteVecStore

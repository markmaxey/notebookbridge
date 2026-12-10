"""In-memory vector store adapter with cosine similarity search and metadata filtering."""

import math
from typing import Any

from notebooklm.domain.vector import (
    DocumentChunk,
    SearchResult,
    VectorEmbedding,
)


def calculate_cosine_similarity(v1: list[float], v2: list[float]) -> tuple[float, float]:
    """Calculate dot product divided by vector norms.

    Returns:
        Tuple of (similarity_score, distance).
    """
    if not v1 or not v2 or len(v1) != len(v2):
        return 0.0, 1.0

    dot_product = sum(x * y for x, y in zip(v1, v2, strict=False))
    norm_v1 = math.sqrt(sum(x * x for x in v1))
    norm_v2 = math.sqrt(sum(y * y for y in v2))

    if norm_v1 == 0.0 or norm_v2 == 0.0:
        return 0.0, 1.0

    similarity = dot_product / (norm_v1 * norm_v2)
    similarity = max(-1.0, min(1.0, similarity))
    distance = 1.0 - similarity
    return similarity, distance


class InMemoryVectorStore:
    """In-memory vector store implementation with similarity search and metadata filtering."""

    def __init__(self) -> None:
        self._chunks: dict[str, DocumentChunk] = {}
        self._embeddings: dict[str, VectorEmbedding] = {}

    def add_chunks(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[VectorEmbedding],
    ) -> None:
        """Add document chunks and their corresponding embeddings to memory."""
        for chunk in chunks:
            self._chunks[chunk.chunk_id] = chunk
        for emb in embeddings:
            self._embeddings[emb.chunk_id] = emb

    def search(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[SearchResult]:
        """Search for top_k most similar document chunks matching optional metadata filter."""
        results: list[SearchResult] = []

        for chunk_id, chunk in self._chunks.items():
            if metadata_filter:
                match = all(
                    k in chunk.metadata and chunk.metadata[k] == v
                    for k, v in metadata_filter.items()
                )
                if not match:
                    continue

            emb = self._embeddings.get(chunk_id)
            if emb is None:
                continue

            score, distance = calculate_cosine_similarity(query_embedding, emb.embedding)
            results.append(SearchResult(chunk=chunk, score=score, distance=distance))

        results.sort(key=lambda r: r.score, reverse=True)
        return results[:top_k]

    def get_stats(self) -> dict[str, Any]:
        """Return total chunks and embeddings stored in memory."""
        return {
            "total_chunks": len(self._chunks),
            "total_embeddings": len(self._embeddings),
        }

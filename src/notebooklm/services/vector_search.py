"""Vector search engine service orchestrating document chunking, indexing, and semantic search."""

import hashlib
import math
from collections.abc import Callable
from typing import Any

from notebooklm.adapters.vector_store import InMemoryVectorStore
from notebooklm.domain.vector import (
    DocumentChunk,
    SearchResult,
    VectorEmbedding,
    VectorStoreProtocol,
)


def default_embedding_generator(text: str, dim: int = 384) -> list[float]:
    """Generate a deterministic 384-float vector embedding based on word hashing."""
    if not text:
        return [0.0] * dim

    words = text.lower().split()
    if not words:
        return [0.0] * dim

    vec = [0.0] * dim
    for word in words:
        h = hashlib.sha256(word.encode("utf-8")).digest()
        for i in range(8):
            idx = (
                h[i * 4] | (h[i * 4 + 1] << 8) | (h[i * 4 + 2] << 16) | (h[i * 4 + 3] << 24)
            ) % dim
            vec[idx] += 1.0

    norm = math.sqrt(sum(x * x for x in vec))
    if norm > 0:
        vec = [x / norm for x in vec]

    return vec


class VectorSearchEngine:
    """Service orchestrating document chunking, vector embedding, and semantic search."""

    def __init__(
        self,
        vector_store: VectorStoreProtocol | None = None,
        embedding_fn: Callable[[str], list[float]] | None = None,
        model_name: str = "all-MiniLM-L6-v2",
    ) -> None:
        """Initialize the VectorSearchEngine with vector store and embedding generator function."""
        self._vector_store: VectorStoreProtocol = (
            vector_store if vector_store is not None else InMemoryVectorStore()
        )
        self._embedding_fn: Callable[[str], list[float]] = (
            embedding_fn if embedding_fn is not None else default_embedding_generator
        )
        self._model_name = model_name

    def index_document(
        self,
        source_id: str,
        content: str,
        metadata: dict[str, Any] | None = None,
        chunk_size: int = 500,
        overlap: int = 50,
    ) -> list[DocumentChunk]:
        """Split content into overlapping chunks, compute embeddings, and store them."""
        if chunk_size <= 0:
            msg = "chunk_size must be greater than 0"
            raise ValueError(msg)
        if overlap < 0 or overlap >= chunk_size:
            msg = "overlap must be non-negative and less than chunk_size"
            raise ValueError(msg)

        if not content:
            return []

        chunks: list[DocumentChunk] = []
        embeddings: list[VectorEmbedding] = []

        step = chunk_size - overlap
        start = 0
        chunk_index = 0
        meta = dict(metadata) if metadata else {}

        while start < len(content):
            end = min(start + chunk_size, len(content))
            chunk_text = content[start:end]
            chunk_id = f"{source_id}_chunk_{chunk_index}"
            token_count = len(chunk_text.split())

            chunk = DocumentChunk(
                chunk_id=chunk_id,
                source_id=source_id,
                text=chunk_text,
                chunk_index=chunk_index,
                start_char=start,
                end_char=end,
                token_count=token_count,
                metadata=meta,
            )

            emb_vector = self._embedding_fn(chunk_text)
            embedding = VectorEmbedding(
                chunk_id=chunk_id,
                embedding=emb_vector,
                model_name=self._model_name,
            )

            chunks.append(chunk)
            embeddings.append(embedding)

            if end == len(content):
                break

            start += step
            chunk_index += 1

        self._vector_store.add_chunks(chunks, embeddings)
        return chunks

    def search(
        self,
        query: str,
        top_k: int = 5,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[SearchResult]:
        """Compute query embedding vector and invoke vector store search."""
        query_embedding = self._embedding_fn(query)
        return self._vector_store.search(
            query_embedding=query_embedding,
            top_k=top_k,
            metadata_filter=metadata_filter,
        )

    def get_index_stats(self) -> dict[str, Any]:
        """Return operational statistics from the underlying vector store."""
        return self._vector_store.get_stats()

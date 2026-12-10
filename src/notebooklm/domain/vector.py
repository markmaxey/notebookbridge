"""Domain models and protocol interfaces for vector chunks, embeddings, and search."""

from dataclasses import dataclass, field
from typing import Any, Protocol, runtime_checkable


@dataclass(frozen=True)
class DocumentChunk:
    """Immutable representation of a document chunk."""

    chunk_id: str
    source_id: str
    text: str
    chunk_index: int
    start_char: int
    end_char: int
    token_count: int
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class VectorEmbedding:
    """Immutable vector embedding associated with a document chunk."""

    chunk_id: str
    embedding: list[float]
    model_name: str = "all-MiniLM-L6-v2"


@dataclass(frozen=True)
class SearchResult:
    """SearchResult containing a document chunk, similarity score, and distance metric."""

    chunk: DocumentChunk
    score: float
    distance: float


@dataclass(frozen=True)
class RAGResponse:
    """RAGResponse containing query, context chunks, synthesis text, and citations."""

    query: str
    context_chunks: list[SearchResult]
    synthesis_text: str
    citations: list[dict[str, Any]]


@runtime_checkable
class VectorStoreProtocol(Protocol):
    """Abstract protocol defining vector storage operations."""

    def add_chunks(
        self,
        chunks: list[DocumentChunk],
        embeddings: list[VectorEmbedding],
    ) -> None:
        """Add document chunks and corresponding embeddings to the vector store."""
        ...

    def search(
        self,
        query_embedding: list[float],
        top_k: int = 5,
        metadata_filter: dict[str, Any] | None = None,
    ) -> list[SearchResult]:
        """Search for top_k most similar document chunks matching metadata filter."""
        ...

    def get_stats(self) -> dict[str, Any]:
        """Return operational statistics about stored chunks and embeddings."""
        ...

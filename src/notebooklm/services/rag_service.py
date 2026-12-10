"""RAG Pipeline service for query retrieval, prompt building, and response synthesis."""

from __future__ import annotations

from typing import Any

from notebooklm.domain.vector import RAGResponse, SearchResult
from notebooklm.services.vector_search import VectorSearchEngine


class PromptBuilder:
    """Helper to build structured prompt context from search results."""

    def build_prompt(self, query: str, context_chunks: list[SearchResult]) -> str:
        """Assemble structured RAG prompt containing source citations and query context."""
        context_str = "\n---\n".join(
            f"Source [{res.chunk.source_id}]: {res.chunk.text}" for res in context_chunks
        )
        return (
            f"Context:\n{context_str}\n\nQuestion: {query}\n\nAnswer based on the provided context."
        )


class CitationTracker:
    """Helper to extract citation metadata from search results."""

    def extract_citations(self, context_chunks: list[SearchResult]) -> list[dict[str, Any]]:
        """Extract citations list from retrieved context chunks."""
        citations: list[dict[str, Any]] = []
        for res in context_chunks:
            chunk = res.chunk
            citations.append(
                {
                    "source_id": chunk.source_id,
                    "chunk_id": chunk.chunk_id,
                    "chunk_index": chunk.chunk_index,
                    "start_char": chunk.start_char,
                    "end_char": chunk.end_char,
                    "token_count": chunk.token_count,
                    "metadata": chunk.metadata,
                }
            )
        return citations


class RAGPipelineService:
    """Retrieval-Augmented Generation (RAG) orchestrator service."""

    def __init__(
        self,
        vector_engine: VectorSearchEngine | None = None,
        prompt_builder: PromptBuilder | None = None,
        citation_tracker: CitationTracker | None = None,
    ) -> None:
        """Initialize RAG pipeline service with vector search engine and helpers."""
        self.vector_engine: VectorSearchEngine = (
            vector_engine if vector_engine is not None else VectorSearchEngine()
        )
        self.prompt_builder: PromptBuilder = (
            prompt_builder if prompt_builder is not None else PromptBuilder()
        )
        self.citation_tracker: CitationTracker = (
            citation_tracker if citation_tracker is not None else CitationTracker()
        )

    def query(
        self,
        query: str,
        top_k: int = 5,
        metadata_filter: dict[str, Any] | None = None,
    ) -> RAGResponse:
        """Execute RAG query retrieval, citation extraction, and synthesis."""
        context_chunks = self.vector_engine.search(
            query=query, top_k=top_k, metadata_filter=metadata_filter
        )
        citations = self.citation_tracker.extract_citations(context_chunks)
        _prompt = self.prompt_builder.build_prompt(query, context_chunks)

        if context_chunks:
            synthesis_parts = [chunk.chunk.text for chunk in context_chunks]
            synthesis_text = f"Synthesized answer for '{query}': " + " ".join(synthesis_parts)
        else:
            synthesis_text = f"No relevant context found for query '{query}'."

        return RAGResponse(
            query=query,
            context_chunks=context_chunks,
            synthesis_text=synthesis_text,
            citations=citations,
        )

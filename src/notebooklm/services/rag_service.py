"""Local RAG Pipeline Service for context retrieval, prompt construction, and answer synthesis."""

from __future__ import annotations

from typing import Any

from notebooklm.domain.vector import (
    DocumentChunk,
    RAGResponse,
    SearchResult,
)
from notebooklm.services.vector_search import VectorSearchEngine


class PromptBuilder:
    """Helper class to construct structured context prompts from retrieved search result chunks."""

    @staticmethod
    def build_prompt(query: str, context_chunks: list[SearchResult]) -> str:
        """Build a structured prompt incorporating context chunks and query with citations."""
        if not context_chunks:
            return (
                "Context:\n"
                "No relevant context found.\n\n"
                f"Query: {query}\n\n"
                "Answer based on the context above:"
            )

        context_blocks: list[str] = []
        for idx, res in enumerate(context_chunks, start=1):
            chunk: DocumentChunk = res.chunk
            header = (
                f"[{idx}] Source: {chunk.source_id} "
                f"(Chunk ID: {chunk.chunk_id}, Score: {res.score:.4f})"
            )
            context_blocks.append(f"{header}\n{chunk.text}")

        context_text = "\n\n".join(context_blocks)
        return f"Context:\n{context_text}\n\nQuery: {query}\n\nAnswer based on the context above:"


class CitationTracker:
    """Helper class to generate structured citation dictionaries from context chunks."""

    @staticmethod
    def extract_citations(context_chunks: list[SearchResult]) -> list[dict[str, Any]]:
        """Extract structured citation dictionaries containing chunk metadata and scores."""
        citations: list[dict[str, Any]] = []
        for res in context_chunks:
            chunk: DocumentChunk = res.chunk
            citations.append(
                {
                    "source_id": chunk.source_id,
                    "chunk_id": chunk.chunk_id,
                    "score": res.score,
                    "chunk_index": chunk.chunk_index,
                    "start_char": chunk.start_char,
                    "end_char": chunk.end_char,
                    "token_count": chunk.token_count,
                    "metadata": chunk.metadata,
                }
            )
        return citations


class RAGPipelineService:
    """Orchestrates vector retrieval, prompt building, citation tracking, and answer synthesis."""

    def __init__(
        self,
        vector_engine: VectorSearchEngine | None = None,
        prompt_builder: PromptBuilder | None = None,
        citation_tracker: CitationTracker | None = None,
    ) -> None:
        """Initialize RAGPipelineService with optional VectorSearchEngine and helpers."""
        self.vector_engine: VectorSearchEngine = (
            vector_engine if vector_engine is not None else VectorSearchEngine()
        )
        self.prompt_builder: PromptBuilder = (
            prompt_builder if prompt_builder is not None else PromptBuilder()
        )
        self.citation_tracker: CitationTracker = (
            citation_tracker if citation_tracker is not None else CitationTracker()
        )

    def build_prompt(self, query: str, context_chunks: list[SearchResult]) -> str:
        """Delegate prompt construction to PromptBuilder."""
        return self.prompt_builder.build_prompt(query, context_chunks)

    def synthesize_answer(self, query: str, context_chunks: list[SearchResult]) -> str:
        """Synthesize answer text based on query and retrieved context chunks."""
        if not context_chunks:
            return f"No relevant context found for query '{query}'."

        summaries: list[str] = [
            f"[{res.chunk.source_id}] {res.chunk.text}" for res in context_chunks
        ]
        context_summary = " ".join(summaries)
        return f"Based on retrieved context for query '{query}': {context_summary}"

    def query(
        self,
        query: str,
        top_k: int = 5,
        metadata_filter: dict[str, Any] | None = None,
    ) -> RAGResponse:
        """Perform vector search, assemble prompt, format citations, and return RAGResponse."""
        context_chunks = self.vector_engine.search(
            query=query,
            top_k=top_k,
            metadata_filter=metadata_filter,
        )
        citations = self.citation_tracker.extract_citations(context_chunks)
        synthesis_text = self.synthesize_answer(query, context_chunks)

        return RAGResponse(
            query=query,
            context_chunks=context_chunks,
            synthesis_text=synthesis_text,
            citations=citations,
        )

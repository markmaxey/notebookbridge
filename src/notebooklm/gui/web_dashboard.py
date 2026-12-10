"""FastAPI Web Dashboard application factory and management class."""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from notebooklm.adapters.web.routers.metrics import router as metrics_router
from notebooklm.adapters.web.routers.ws import router as ws_router
from notebooklm.services.event_hub import EventHub
from notebooklm.services.metrics_service import SystemMetricsCollector
from notebooklm.services.rag_service import RAGPipelineService
from notebooklm.services.vector_search import VectorSearchEngine


class EventEmitRequest(BaseModel):
    """Payload schema for POST /api/v1/events/emit."""

    event_type: str
    payload: dict[str, Any] = Field(default_factory=dict)


class RAGQueryRequest(BaseModel):
    """Payload schema for POST /api/v1/rag/query."""

    query: str
    top_k: int = 5
    metadata_filter: dict[str, Any] | None = None


class SearchQueryRequest(BaseModel):
    """Payload schema for POST /api/v1/search."""

    query: str
    top_k: int = 5
    metadata_filter: dict[str, Any] | None = None


class WebDashboard:
    """Manager class for FastAPI Web Dashboard."""

    def __init__(
        self,
        event_hub: EventHub | None = None,
        rag_service: RAGPipelineService | None = None,
        vector_engine: VectorSearchEngine | None = None,
        metrics_collector: SystemMetricsCollector | None = None,
    ) -> None:
        """Initialize WebDashboard with dependencies and FastAPI app instance."""
        self.event_hub: EventHub = event_hub or EventHub()
        self.rag_service: RAGPipelineService | None = rag_service
        self.vector_engine: VectorSearchEngine | None = vector_engine
        self.metrics_collector: SystemMetricsCollector | None = metrics_collector
        self.app: FastAPI = create_app(
            event_hub=self.event_hub,
            rag_service=self.rag_service,
            vector_engine=self.vector_engine,
            metrics_collector=self.metrics_collector,
        )


def create_app(
    event_hub: EventHub | None = None,
    rag_service: RAGPipelineService | None = None,
    vector_engine: VectorSearchEngine | None = None,
    metrics_collector: SystemMetricsCollector | None = None,
) -> FastAPI:
    """Create and configure FastAPI application for NotebookLM Web Dashboard."""
    hub = event_hub if event_hub is not None else EventHub()
    vec_engine = vector_engine if vector_engine is not None else VectorSearchEngine()
    rag_svc = (
        rag_service if rag_service is not None else RAGPipelineService(vector_engine=vec_engine)
    )
    metrics_coll = (
        metrics_collector
        if metrics_collector is not None
        else SystemMetricsCollector(vector_engine=vec_engine)
    )

    app = FastAPI(title="NotebookLM Web Dashboard", version="1.1.0")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.event_hub = hub
    app.state.vector_engine = vec_engine
    app.state.rag_service = rag_svc
    app.state.metrics_collector = metrics_coll

    app.include_router(ws_router)
    app.include_router(metrics_router)

    @app.get("/health")
    async def health_check() -> dict[str, str]:
        """Health check endpoint returning system status and version."""
        return {"status": "ok", "version": "1.1.0"}

    @app.get("/api/v1/status")
    async def get_status() -> dict[str, Any]:
        """Pipeline status and statistics endpoint."""
        recent_events = hub.get_recent_events(limit=100)
        return {
            "status": "ok",
            "version": "1.1.0",
            "pipeline_status": "active",
            "event_count": len(recent_events),
            "subscriber_count": hub.subscriber_count,
        }

    @app.get("/api/v1/events")
    async def get_events(limit: int = 50) -> list[dict[str, Any]]:
        """Retrieve recent pipeline events from EventHub."""
        events = hub.get_recent_events(limit=limit)
        return [e.to_dict() for e in events]

    @app.post("/api/v1/events/emit")
    async def emit_event(request: EventEmitRequest) -> dict[str, Any]:
        """Publish a new event to EventHub."""
        event = await hub.publish_event(request.event_type, request.payload)
        return {
            "status": "published",
            "event": event.to_dict(),
            "event_type": event.event_type,
            "payload": event.payload,
            "timestamp": event.timestamp,
        }

    @app.post("/api/v1/rag/query")
    async def rag_query(request: RAGQueryRequest) -> dict[str, Any]:
        """Execute RAG query and return synthesis text, citations, and context chunks."""
        rag_svc_inst: RAGPipelineService = app.state.rag_service
        res = rag_svc_inst.query(
            query=request.query,
            top_k=request.top_k,
            metadata_filter=request.metadata_filter,
        )
        context_chunks = [
            {
                "chunk_id": item.chunk.chunk_id,
                "source_id": item.chunk.source_id,
                "text": item.chunk.text,
                "chunk_index": item.chunk.chunk_index,
                "start_char": item.chunk.start_char,
                "end_char": item.chunk.end_char,
                "token_count": item.chunk.token_count,
                "metadata": item.chunk.metadata,
                "score": item.score,
                "distance": item.distance,
            }
            for item in res.context_chunks
        ]
        return {
            "query": res.query,
            "synthesis_text": res.synthesis_text,
            "citations": res.citations,
            "context_chunks": context_chunks,
        }

    @app.post("/api/v1/search")
    async def search_vectors(request: SearchQueryRequest) -> dict[str, Any]:
        """Execute semantic search over indexed vector documents."""
        engine_inst: VectorSearchEngine = app.state.vector_engine
        results = engine_inst.search(
            query=request.query,
            top_k=request.top_k,
            metadata_filter=request.metadata_filter,
        )
        hits = [
            {
                "chunk_id": item.chunk.chunk_id,
                "source_id": item.chunk.source_id,
                "text": item.chunk.text,
                "chunk_index": item.chunk.chunk_index,
                "start_char": item.chunk.start_char,
                "end_char": item.chunk.end_char,
                "token_count": item.chunk.token_count,
                "metadata": item.chunk.metadata,
                "score": item.score,
                "distance": item.distance,
            }
            for item in results
        ]
        return {
            "hits": hits,
            "total_hits": len(hits),
        }

    @app.get("/api/v1/vectors/stats")
    async def get_vector_stats() -> dict[str, Any]:
        """Retrieve operational statistics from the vector search engine."""
        engine_inst: VectorSearchEngine = app.state.vector_engine
        return engine_inst.get_index_stats()

    @app.get("/", response_class=HTMLResponse)
    async def get_dashboard_html() -> str:
        """Serve single-page HTML dashboard UI."""
        return """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <title>NotebookLM Web Dashboard</title>
    <style>
        body { font-family: sans-serif; margin: 2rem; background: #f4f6f8; color: #333; }
        h1 { color: #1a73e8; }
        .card { background: white; padding: 1rem; border-radius: 8px; margin-bottom: 1rem; }
        .form-group { margin-bottom: 1rem; }
        input[type="text"], select { width: 100%; padding: 0.5rem; margin-top: 0.25rem; }
        button { background: #1a73e8; color: white; border: none; padding: 0.5rem; }
    </style>
</head>
<body>
    <h1>NotebookLM Web Dashboard</h1>
    <div class="card">
        <h2>Pipeline Status</h2>
        <p>Status: <span id="status">Active</span></p>
        <p>Version: 1.1.0</p>
    </div>
    <div class="card">
        <h2>RAG Search Playground</h2>
        <form id="rag-playground-form" onsubmit="return false;">
            <div class="form-group">
                <label for="query-input">Search Query:</label>
                <input type="text" id="query-input" name="query" placeholder="Enter query..." />
            </div>
            <div class="form-group">
                <label for="search-mode">Search Mode:</label>
                <select id="search-mode" name="search_mode">
                    <option value="rag">RAG Pipeline Synthesis</option>
                    <option value="semantic">Semantic Search Hits</option>
                </select>
            </div>
            <button type="button" id="submit-search-btn">Run Query</button>
        </form>
        <div id="results-display" style="margin-top: 1rem;">
            <h3>Query Results</h3>
            <pre id="results-content">No query executed yet.</pre>
        </div>
    </div>
    <div class="card">
        <h2>Real-Time Event Feed</h2>
        <ul id="events"></ul>
    </div>
</body>
</html>"""

    return app

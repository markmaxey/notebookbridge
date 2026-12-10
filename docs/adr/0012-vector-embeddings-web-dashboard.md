# ADR 12: Vector Embeddings Engine & FastAPI Web Dashboard Architecture

## Context and Problem Statement

The NotebookLM ingestion pipeline currently processes, parses, cleans, and consolidates heterogeneous documents (PDFs, Office docs, transcripts, web scraping, email archives) for upload to Google NotebookLM via Playwright browser automation. While this enables document upload and cloud-based querying inside NotebookLM, power users require local semantic search, local Retrieval-Augmented Generation (RAG) capabilities across local archives without uploading sensitive files to cloud LLMs, and a real-time web interface to monitor indexing, inspect document chunk vectors, and interactively query the local vector store alongside Playwright automation jobs.

## Decision Drivers

- **Zero-Cost & Privacy-Preserving Local Vector Store**: Support local vector generation (e.g., `sentence-transformers` / `all-MiniLM-L6-v2` or ONNX runtime) and persistent vector indexing (`chromadb` / `sqlite-vec` / `faiss`) ensuring zero token costs and complete offline privacy.
- **FastAPI Asynchronous Web Dashboard**: Provide a high-performance REST API and real-time WebSockets/Server-Sent Events (SSE) web interface using FastAPI, Uvicorn, and HTML5/Tailwind/HTMX for monitoring pipeline health, indexing status, and executing RAG queries.
- **Hybrid Semantic Retrieval & Local RAG**: Enable semantic similarity search (cosine distance / HNSW indexing) coupled with context chunk extraction and local LLM/NotebookLM prompt synthesis.
- **Domain-Driven Design (DDD) Modular Architecture**: Decouple domain models (`src/notebooklm/domain/vector.py`) from embedding generation services (`src/notebooklm/services/embedding_service.py`), RAG orchestrators (`src/notebooklm/services/rag_service.py`), and web API adapters (`src/notebooklm/adapters/web/`).
- **Python Toolchain & Quality Standard**: Adhere strictly to Python 3.11+ async patterns, `pytest-bdd` (100% Gherkin test coverage), `ty check` static type verification, and `ruff` linting/formatting.

## Considered Options

1. **Monolithic Flask UI with Cloud Embedding APIs (OpenAI / Cohere)**:
   - High operational cost per embedding call, requires third-party API keys, blocking WSGI request handling.
2. **FastAPI Web Dashboard with Local Embeddings & Native Vector Store (Selected)**:
   - Zero token cost, asynchronous IO, native WebSockets for live status updates, offline local vector search, and full integration with DDD services.
3. **Standalone Desktop Webview (PyWebView / Electron wrapper)**:
   - Heavier binary payload and complex cross-platform build dependencies compared to standard FastAPI web application usable locally or remotely.

## Decision Outcome

Chosen Option: **FastAPI Web Dashboard with Local Embeddings & Native Vector Store**.

### Architecture Specifications

1. **Domain Layer (`src/notebooklm/domain/vector.py`)**:
   - `DocumentChunk`: Text payload, metadata (source_id, chunk_index, token_count, start_char, end_char), content hash.
   - `VectorEmbedding`: Vector float array (e.g. 384 dimensions), chunk ID, model name.
   - `SearchResult`: Chunk reference, similarity score, distance metric.
   - `RAGResponse`: Query string, context chunks, generated synthesis, citations.
   - `VectorStoreProtocol`: Abstract interface for indexing, persistence, and k-NN query retrieval.

2. **Embedding & RAG Services (`src/notebooklm/services/`)**:
   - `ChunkingService`: Recursive character splitter with configurable overlap (default 512 chars with 64 char overlap).
   - `EmbeddingService`: Abstract embedding generator with local `sentence-transformers` implementation and fallback lightweight ONNX / hash vectorizer.
   - `VectorRepository`: Persistent vector database (ChromaDB / SQLite-Vec) managing chunk storage and similarity indexing.
   - `RAGPipelineService`: Retrieval-Augmented Generation orchestrator assembling top-k contexts and formatting structured prompt contexts.

3. **FastAPI Web Adapter (`src/notebooklm/adapters/web/`)**:
   - `app.py`: FastAPI application factory with Middleware, Static Files router, and Jinja2/Tailwind templates.
   - `routers/vectors.py`: Endpoints for chunking status, vector stats, re-indexing triggers.
   - `routers/search.py`: Endpoint `/api/v1/search` for semantic similarity queries.
   - `routers/rag.py`: Endpoint `/api/v1/rag` for interactive Q&A retrieval.
   - `routers/ws.py`: WebSocket endpoint `/ws/status` streaming live ingestion, indexing, and Playwright gateway progress events.

## Status

Accepted.

## Consequences

- **Positive**:
  - Provides instant local semantic search and RAG synthesis without external API costs or cloud privacy concerns.
  - Adds modern web interface (FastAPI + WebSockets) for real-time observability of long-running ingestion and vector indexing jobs.
  - Extends existing DDD layer cleanly without modifying foundational Layer 0–3 core domain contracts.
  - Maintains 100% Gherkin BDD test coverage, strict type checking (`ty`), and standard `src/` layout.
- **Negative / Risks**:
  - Embedding generation adds initial CPU/memory footprint during indexing (mitigated by asynchronous chunk processing and optional batching).

# Remove Local Vector DB and RAG Subsystem Design Spec

**Date:** 2026-12-10
**Author:** OpenCode Agent
**Status:** Approved

## 1. Intent and Context

The NotebookLM toolchain is designed primarily as an ingestion software factory that scrapes, extracts, cleans, parses, consolidates, and uploads multi-format documents (PDF, DOCX, PPTX, XLSX, HTML, Obsidian, transcripts, IMAP email, OCR) to Google NotebookLM via Playwright browser automation.

Local LLM, Retrieval-Augmented Generation (RAG), and local Vector DB capabilities were added for offline semantic search across local archives. However, these components do not directly support the core mission of scraping and populating NotebookLM. Removing them simplifies the domain architecture, reduces dependency footprint, eliminates dead code, and speeds up test suite execution.

---

## 2. Goals & Non-Goals

### Goals
- Completely remove vector domain models, vector store adapters, vector search services, and RAG pipeline services.
- Remove RAG API endpoints (`/api/v1/rag/query`) from the FastAPI web dashboard.
- Remove vector count and search latency metrics from [metrics_service.py](src/notebookbridge/services/metrics_service.py) and vector query benchmarking from [benchmarks.py](src/notebookbridge/services/benchmarks.py).
- Delete dead Gherkin feature files (features 33, 35, 36, 39) and their corresponding test step definitions.
- Update module [__init__.py](__init__.py) files to remove all vector/RAG exports.
- Update existing test step definitions ([test_34_web_dashboard.py](tests/step_defs/test_34_web_dashboard.py), [test_38_e2e_benchmarks.py](tests/step_defs/test_38_e2e_benchmarks.py), [test_43_system_metrics.py](tests/step_defs/test_43_system_metrics.py)) so they no longer rely on or test vector/RAG functionality.
- Ensure all quality gates pass: `uv run pytest`, `uv run ty check`, `uv run ruff check .`.

### Non-Goals
- Modifying any document extraction, parsing, scraping, state tracking, consolidation, or Playwright upload capabilities.
- Modifying non-vector web dashboard routes (e.g. WebSocket status streaming, health, metrics).

---

## 3. Targeted Subsystem Files

### Files to Delete
- [src/notebooklm/domain/vector.py](src/notebooklm/domain/vector.py)
- [src/notebooklm/adapters/vector_store.py](src/notebooklm/adapters/vector_store.py)
- [src/notebooklm/adapters/sqlite_vector_store.py](src/notebooklm/adapters/sqlite_vector_store.py)
- [src/notebooklm/services/vector_search.py](src/notebooklm/services/vector_search.py)
- [src/notebooklm/services/rag_service.py](src/notebooklm/services/rag_service.py)
- [tests/features/33_vector_store.feature](tests/features/33_vector_store.feature)
- [tests/features/35_rag_pipeline.feature](tests/features/35_rag_pipeline.feature)
- [tests/features/36_web_dashboard_rag.feature](tests/features/36_web_dashboard_rag.feature)
- [tests/features/39_sqlite_vector_store.feature](tests/features/39_sqlite_vector_store.feature)
- [tests/step_defs/test_33_vector_store.py](tests/step_defs/test_33_vector_store.py)
- [tests/step_defs/test_35_rag_pipeline.py](tests/step_defs/test_35_rag_pipeline.py)
- [tests/step_defs/test_36_web_dashboard_rag.py](tests/step_defs/test_36_web_dashboard_rag.py)
- [tests/step_defs/test_39_sqlite_vector_store.py](tests/step_defs/test_39_sqlite_vector_store.py)

### Files to Modify
- [src/notebooklm/domain/__init__.py](src/notebookbridge/domain/__init__.py): Remove vector imports/exports.
- [src/notebooklm/adapters/__init__.py](src/notebookbridge/adapters/__init__.py): Remove vector store imports/exports.
- [src/notebooklm/services/__init__.py](src/notebookbridge/services/__init__.py): Remove `vector_search` and `rag_service` imports/exports.
- [src/notebooklm/services/metrics_service.py](src/notebookbridge/services/metrics_service.py): Remove `vector_count`, `vector_engine`, and vector search latency tracking.
- [src/notebooklm/services/benchmarks.py](src/notebookbridge/services/benchmarks.py): Remove `benchmark_rag_query` method.
- [src/notebooklm/gui/web_dashboard.py](src/notebookbridge/gui/web_dashboard.py): Remove `/api/v1/rag/query` route and `rag_service`/`vector_engine` parameters.
- [tests/step_defs/test_34_web_dashboard.py](tests/step_defs/test_34_web_dashboard.py): Remove vector engine / RAG dashboard references.
- [tests/step_defs/test_38_e2e_benchmarks.py](tests/step_defs/test_38_e2e_benchmarks.py): Remove RAG benchmark test steps.
- [tests/step_defs/test_43_system_metrics.py](tests/step_defs/test_43_system_metrics.py): Remove vector metric assertions.
- `docs/architecture/`: Update C4 models and view files to remove vector DB and RAG pipeline components.
- [docs/adr/0012-vector-embeddings-web-dashboard.md](docs/adr/0012-vector-embeddings-web-dashboard.md): Supersede or document removal of vector embeddings & RAG.

---

## 4. Verification Gate Requirements

All implementation tasks must satisfy:
1. `uv run pytest` (All tests pass, coverage >= 80%)
2. `uv run ty check` (Zero type errors)
3. `uv run ruff check .` (Zero linting issues)

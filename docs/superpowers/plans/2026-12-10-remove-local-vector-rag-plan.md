# Remove Local Vector DB and RAG Subsystem Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove all local vector DB, vector embedding, vector search, and RAG pipeline code, tests, and documentation, leaving a lean source scraping and NotebookLM ingestion codebase.

**Architecture:** Purge vector domain models ([domain/vector.py](domain/vector.py)), vector adapters ([vector_store.py](vector_store.py), [sqlite_vector_store.py](sqlite_vector_store.py)), search/RAG services ([vector_search.py](vector_search.py), [rag_service.py](rag_service.py)), RAG web dashboard routes, and associated metrics/benchmarks. Update module [__init__.py](__init__.py) files and BDD test suites to ensure zero dead imports and 100% test suite passage.

**Tech Stack:** Python 3.11+, `uv`, `pytest`, `pytest-bdd`, `ty`, `ruff`

**Spec:** [docs/superpowers/specs/2026-12-10-remove-local-vector-rag-design.md](docs/superpowers/specs/2026-12-10-remove-local-vector-rag-design.md)

## Global Constraints

- Python toolchain: `uv run pytest`, `uv run ty check`, `uv run ruff check .`
- Test suite minimum coverage: >= 80%
- Maintain 100% executable Gherkin BDD standard for all remaining test features.

## Review Focus

- **Dangling Imports:** Importing removed vector/RAG modules in domain/adapters/services [__init__.py](__init__.py) files throws `ImportError`. All module init files must be cleanly updated.
- **Web Dashboard API:** Instantiating `WebDashboard` should no longer require or accept `vector_engine` or `rag_service`.
- **System Metrics & Benchmarks:** `MetricsCollectorService` and `BenchmarkRunner` must function without vector store objects or vector latency fields.
- **Obsolete Tests:** BDD test features 33, 35, 36, and 39 must be completely removed so pytest does not attempt to execute missing feature files.
- **Static Typing & Linting:** Clean up all type annotations in metrics/dashboard to satisfy `ty check` and `ruff check .`.

---

### Task 1: Delete Vector Domain & Adapter Modules and Update Package Exports

**Files:**
- Delete: [src/notebooklm/domain/vector.py](src/notebooklm/domain/vector.py)
- Delete: [src/notebooklm/adapters/vector_store.py](src/notebooklm/adapters/vector_store.py)
- Delete: [src/notebooklm/adapters/sqlite_vector_store.py](src/notebooklm/adapters/sqlite_vector_store.py)
- Modify: [src/notebooklm/domain/__init__.py](src/notebookbridge/domain/__init__.py)
- Modify: [src/notebooklm/adapters/__init__.py](src/notebookbridge/adapters/__init__.py)

**Interfaces:**
- Consumes: None
- Produces: Cleaned `domain` and `adapters` packages without vector symbols.

- [ ] **Step 1: Delete vector domain and adapter files**

Delete [src/notebooklm/domain/vector.py](src/notebooklm/domain/vector.py), [src/notebooklm/adapters/vector_store.py](src/notebooklm/adapters/vector_store.py), and [src/notebooklm/adapters/sqlite_vector_store.py](src/notebooklm/adapters/sqlite_vector_store.py).

Run:
```bash
rm src/notebooklm/domain/vector.py src/notebooklm/adapters/vector_store.py src/notebooklm/adapters/sqlite_vector_store.py
```

- [ ] **Step 2: Update [src/notebooklm/domain/__init__.py](src/notebookbridge/domain/__init__.py)**

Remove vector exports (`DocumentChunk`, `VectorEmbedding`, `SearchResult`, `RAGResponse`, `VectorStoreProtocol`) from [src/notebooklm/domain/__init__.py](src/notebookbridge/domain/__init__.py).

- [ ] **Step 3: Update [src/notebooklm/adapters/__init__.py](src/notebookbridge/adapters/__init__.py)**

Remove vector store exports (`SQLiteVecStore`, `SQLiteVectorStore`, `InMemoryVectorStore`, `calculate_cosine_similarity`) from [src/notebooklm/adapters/__init__.py](src/notebookbridge/adapters/__init__.py).

- [ ] **Step 4: Verify type safety and linting for Task 1**

Run: `uv run ty check && uv run ruff check .`
Expected: PASS (no unresolved vector imports in domain or adapters)

- [ ] **Step 5: Commit Task 1**

```bash
git add src/notebooklm/domain/ src/notebooklm/adapters/
git commit -m "refactor: remove vector domain models and vector store adapters"
```

---

### Task 2: Delete RAG & Vector Search Services and Update Service Package Exports

**Files:**
- Delete: [src/notebooklm/services/vector_search.py](src/notebooklm/services/vector_search.py)
- Delete: [src/notebooklm/services/rag_service.py](src/notebooklm/services/rag_service.py)
- Modify: [src/notebooklm/services/__init__.py](src/notebookbridge/services/__init__.py)

**Interfaces:**
- Consumes: Cleaned domain and adapter packages from Task 1.
- Produces: Cleaned `services` package without RAG or vector search services.

- [ ] **Step 1: Delete vector search and RAG service files**

Delete [src/notebooklm/services/vector_search.py](src/notebooklm/services/vector_search.py) and [src/notebooklm/services/rag_service.py](src/notebooklm/services/rag_service.py).

Run:
```bash
rm src/notebooklm/services/vector_search.py src/notebooklm/services/rag_service.py
```

- [ ] **Step 2: Update [src/notebooklm/services/__init__.py](src/notebookbridge/services/__init__.py)**

Remove `RAGPipelineService`, `VectorSearchEngine`, and `default_embedding_generator` from [src/notebooklm/services/__init__.py](src/notebookbridge/services/__init__.py).

- [ ] **Step 3: Verify type safety and linting for Task 2**

Run: `uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 4: Commit Task 2**

```bash
git add src/notebooklm/services/
git commit -m "refactor: remove RAG pipeline and vector search services"
```

---

### Task 3: Refactor Metrics Service, Benchmarks Service, and Web Dashboard

**Files:**
- Modify: [src/notebooklm/services/metrics_service.py](src/notebookbridge/services/metrics_service.py)
- Modify: [src/notebooklm/services/benchmarks.py](src/notebookbridge/services/benchmarks.py)
- Modify: [src/notebooklm/gui/web_dashboard.py](src/notebookbridge/gui/web_dashboard.py)

**Interfaces:**
- Consumes: Cleaned services package from Task 2.
- Produces: Vector-free `MetricsCollectorService`, `BenchmarkRunner`, and `WebDashboard`.

- [ ] **Step 1: Refactor [src/notebooklm/services/metrics_service.py](src/notebookbridge/services/metrics_service.py)**

Remove `vector_count`, `vector_engine`, `record_vector_search_latency`, and `set_vector_count` from `MetricsSnapshot` and `MetricsCollectorService`. Retain CPU, RAM, and state metrics.

- [ ] **Step 2: Refactor [src/notebooklm/services/benchmarks.py](src/notebookbridge/services/benchmarks.py)**

Remove `benchmark_rag_query` and RAG benchmark latency aggregations from `BenchmarkRunner`. Retain consolidation and state benchmarks.

- [ ] **Step 3: Refactor [src/notebooklm/gui/web_dashboard.py](src/notebookbridge/gui/web_dashboard.py)**

Remove `vector_engine` and `rag_service` arguments from `WebDashboard.__init__`. Remove `POST /api/v1/rag/query` route and `RAGQueryRequest` schema.

- [ ] **Step 4: Verify type safety and linting for Task 3**

Run: `uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 5: Commit Task 3**

```bash
git add src/notebooklm/services/metrics_service.py src/notebooklm/services/benchmarks.py src/notebooklm/gui/web_dashboard.py
git commit -m "refactor: remove vector/RAG from metrics, benchmarks, and web dashboard"
```

---

### Task 4: Remove Obsolete Vector/RAG BDD Test Suites and Update Remaining Test Step Defs

**Files:**
- Delete: [tests/features/33_vector_store.feature](tests/features/33_vector_store.feature)
- Delete: [tests/features/35_rag_pipeline.feature](tests/features/35_rag_pipeline.feature)
- Delete: [tests/features/36_web_dashboard_rag.feature](tests/features/36_web_dashboard_rag.feature)
- Delete: [tests/features/39_sqlite_vector_store.feature](tests/features/39_sqlite_vector_store.feature)
- Delete: [tests/step_defs/test_33_vector_store.py](tests/step_defs/test_33_vector_store.py)
- Delete: [tests/step_defs/test_35_rag_pipeline.py](tests/step_defs/test_35_rag_pipeline.py)
- Delete: [tests/step_defs/test_36_web_dashboard_rag.py](tests/step_defs/test_36_web_dashboard_rag.py)
- Delete: [tests/step_defs/test_39_sqlite_vector_store.py](tests/step_defs/test_39_sqlite_vector_store.py)
- Modify: [tests/step_defs/test_34_web_dashboard.py](tests/step_defs/test_34_web_dashboard.py)
- Modify: [tests/step_defs/test_38_e2e_benchmarks.py](tests/step_defs/test_38_e2e_benchmarks.py)
- Modify: [tests/step_defs/test_43_system_metrics.py](tests/step_defs/test_43_system_metrics.py)

**Interfaces:**
- Consumes: Refactored core modules from Tasks 1-3.
- Produces: 100% passing pytest suite without vector/RAG references.

- [ ] **Step 1: Delete obsolete feature files and step definitions**

Run:
```bash
rm tests/features/33_vector_store.feature tests/features/35_rag_pipeline.feature tests/features/36_web_dashboard_rag.feature tests/features/39_sqlite_vector_store.feature
rm tests/step_defs/test_33_vector_store.py tests/step_defs/test_35_rag_pipeline.py tests/step_defs/test_36_web_dashboard_rag.py tests/step_defs/test_39_sqlite_vector_store.py
```

- [ ] **Step 2: Update [tests/step_defs/test_34_web_dashboard.py](tests/step_defs/test_34_web_dashboard.py)**

Remove vector engine and RAG service fixtures/initialization from [test_34_web_dashboard.py](tests/step_defs/test_34_web_dashboard.py).

- [ ] **Step 3: Update [tests/step_defs/test_38_e2e_benchmarks.py](tests/step_defs/test_38_e2e_benchmarks.py)**

Remove `RAGPipelineService`, `VectorSearchEngine`, and RAG benchmark steps from [test_38_e2e_benchmarks.py](tests/step_defs/test_38_e2e_benchmarks.py).

- [ ] **Step 4: Update [tests/step_defs/test_43_system_metrics.py](tests/step_defs/test_43_system_metrics.py)**

Remove vector count and vector latency step definitions and assertions from [test_43_system_metrics.py](tests/step_defs/test_43_system_metrics.py).

- [ ] **Step 5: Run full pytest suite**

Run: `uv run pytest`
Expected: PASS (All remaining tests pass, coverage >= 80%)

- [ ] **Step 6: Commit Task 4**

```bash
git add tests/
git commit -m "test: remove vector store and RAG pipeline test suites"
```

---

### Task 5: Update Documentation, Architecture Diagrams, and Verify All Gates

**Files:**
- Modify: [docs/adr/0012-vector-embeddings-web-dashboard.md](docs/adr/0012-vector-embeddings-web-dashboard.md)
- Modify: `docs/architecture/` (C4 diagrams and view specifications mentioning vector/RAG)
- Modify: [README.md](README.md), [GLOSSARY.md](GLOSSARY.md), [docs/USER_GUIDE.md](docs/USER_GUIDE.md) (if applicable)

**Interfaces:**
- Consumes: Complete codebase without vector/RAG subsystem.
- Produces: Synchronized architecture docs, ADRs, and 100% clean verification status.

- [ ] **Step 1: Update ADR 0012 and Architecture Markdown files**

Update [docs/adr/0012-vector-embeddings-web-dashboard.md](docs/adr/0012-vector-embeddings-web-dashboard.md) to note that vector embeddings and RAG capabilities have been removed to focus strictly on source ingestion. Update C4 / 4+1 diagrams in `docs/architecture/` to remove local vector database components.

- [ ] **Step 2: Run full quality suite**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: PASS with zero errors/warnings across all tools.

- [ ] **Step 3: Commit Task 5**

```bash
git add docs/ README.md GLOSSARY.md
git commit -m "docs: update ADRs, architecture diagrams, and user guide for vector/RAG removal"
```

# EGM Technical Spec: NotebookLM v1.2.0 Advanced Vector Storage, WebSockets Metrics & Hardened Infrastructure

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` or `superpowers:executing-plans` to implement this technical spec task-by-task. All test suites MUST strictly adhere to the project-wide Behavior-Driven Development (BDD) standard using executable Gherkin `.feature` files (`tests/features/`) and `pytest-bdd` step definitions (`tests/step_defs/`).

**Target Release:** NotebookLM v1.2.0
**Date:** 2026-12-10
**Status:** Approved Architectural Specification
**Pre-Mortem Reference:** [docs/superpowers/specs/2026-10-12-v1-2-0-pre-mortem-audit.md](docs/superpowers/specs/2026-10-12-v1-2-0-pre-mortem-audit.md)
**ADR Reference:** [docs/adr/0012-vector-embeddings-web-dashboard.md](docs/adr/0012-vector-embeddings-web-dashboard.md) & [docs/adr/0009-wsjf-feature-prioritization-matrix.md](docs/adr/0009-wsjf-feature-prioritization-matrix.md)

---

## 1. Executive Summary & Architecture Overview

NotebookLM v1.2.0 hardens and expands the v1.1.0 vector processing engine and web gateway into a **Production-Grade Persistent Vector Search Engine, Real-Time WebSockets Metrics Hub, and Fault-Tolerant System State Pipeline**.

### Key System Capabilities & Pre-Mortem Hardening
1. **Persistent SQLite Vector Store (`SQLiteVecStore`) [PM-01]**: Disk-backed vector storage and similarity search replacing in-memory-only lists with SQLite indexed persistence and vectorized similarity computation.
2. **Hardened WebSockets Subscriber & Metrics Hub (`HardenedEventHub`) [PM-02]**: Thread-safe subscriber management with `asyncio.Lock` protection, automatic dead connection pruning, and dynamic metrics streaming (`/ws/metrics`).
3. **Atomic File Persistence State Store (`AtomicJsonStateRepository`) [PM-05]**: Atomic write-rename state persistence (`state.json.tmp` -> [state.json](state.json)) preventing state corruption upon process interrupt.
4. **Subprocess Execution Guard (`SubprocessGuard`) [PM-04]**: Strict timeout limits (default 30s) and domain error wrapping for external CLI tools (`tesseract`, `ffmpeg`).

---

## 2. Domain-Driven Design (DDD) Module Architecture

```
src/notebooklm/
├── domain/
│   ├── vector.py             # Extended VectorStoreProtocol with batching & persistence methods
├── services/
│   ├── hardened_event_hub.py # EventHub with thread-safe lock & subscriber auto-pruning
│   ├── metrics_service.py    # SystemMetricsCollector (CPU, RAM, Vector Stats, Search Latency)
├── extractors/
│   ├── ocr_engine.py          # Hardened pytesseract subprocess with timeout guards
├── adapters/
│   ├── sqlite_vector_store.py# SQLiteVecStore implementing VectorStoreProtocol
│   ├── atomic_json_state.py   # AtomicJsonStateRepository with file replacement strategy
│   └── web/
│       └── routers/
│           └── metrics.py     # REST: /api/v1/metrics & WebSockets: /ws/metrics
```

---

## 3. WSJF Feature Prioritization Matrix (Layer 6, 7 & 8)

$$\text{WSJF} = \frac{\text{Cost of Delay}}{\text{Job Size (Implementation Complexity)}}$$

Where Cost of Delay ($\text{CoD}$) = User Value + Time Criticality + Risk Reduction / Opportunity Enablement. Token cost remains **$0.00**.

### Layer 6: Persistent Vector Storage & Vectorized Search
| Rank | Feature / Epic | CoD | Job Size | WSJF | Prerequisite For |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **6.1** | **Disk-Backed SQLite Vector Store ([sqlite_vector_store.py](sqlite_vector_store.py))** | 36 | 3 | **12.00** | Persistent Vector Search & System Benchmarks |
| **6.2** | **Vectorized Similarity Computation & Batch Ingestion** | 33 | 3 | **11.00** | Large-Scale Vector Processing |

### Layer 7: Hardened WebSockets Hub & Metrics Gateway
| Rank | Feature / Epic | CoD | Job Size | WSJF | Prerequisite For |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **7.1** | **Hardened Async Subscriber Event Hub ([hardened_event_hub.py](src/notebookbridge/services/hardened_event_hub.py))** | 30 | 2 | **15.00** | WebSockets Connection Stability |
| **7.2** | **System Metrics Collector & REST/WS Metrics Router ([routers/metrics.py](src/notebookbridge/adapters/web/routers/metrics.py))** | 26 | 2 | **13.00** | Live Dashboard Monitoring |

### Layer 8: Infrastructure Resilience & Atomic State Hardening
| Rank | Feature / Epic | CoD | Job Size | WSJF | Prerequisite For |
| :---: | :--- | :---: | :---: | :---: | :--- |
| **8.1** | **Atomic File State Persistence ([atomic_json_state.py](src/notebookbridge/adapters/atomic_json_state.py))** | 32 | 2 | **16.00** | Zero Corruption Data Storage |
| **8.2** | **Subprocess Execution Guard with Timeouts ([ocr_engine.py](src/notebookbridge/adapters/ocr_engine.py))** | 24 | 2 | **12.00** | OCR Subprocess Reliability |

---

## 4. Behavior-Driven Development (BDD) Test Plan

All test suites MUST be written as executable Gherkin `.feature` files under `tests/features/` with matching `pytest-bdd` step definitions under `tests/step_defs/`.

### Feature 39: [tests/features/39_sqlite_vector_store.feature](tests/features/39_sqlite_vector_store.feature)
```gherkin
Feature: Disk-Backed SQLite Vector Storage & Retrieval
  Scenario: Persistent vector indexing and cross-session retrieval
    Given a temporary SQLite database vector store
    When 5 document chunks with embeddings are indexed into the SQLite store
    And the vector store instance is closed and re-opened from disk
    Then querying the store with a vector should return the top matching chunk
    And the total indexed chunk count should equal 5
```

### Feature 40: [tests/features/40_hardened_event_hub.feature](tests/features/40_hardened_event_hub.feature)
```gherkin
Feature: Hardened Async WebSockets Subscriber Event Hub
  Scenario: Disconnect handling and subscriber auto-pruning
    Given a HardenedEventHub instance with an active subscriber and a failing subscriber
    When an event is broadcast to all subscribers
    Then the functional subscriber should receive the event
    And the failing subscriber should be automatically pruned without throwing uncaught exceptions
```

### Feature 41: [tests/features/41_atomic_state_store.feature](tests/features/41_atomic_state_store.feature)
```gherkin
Feature: Atomic File Persistence State Store
  Scenario: Writing state safely using atomic file replacement
    Given an AtomicJsonStateRepository targeting "test_state.json"
    When state updates are committed to the repository
    Then the target file "test_state.json" should be created atomically without residual temporary files
    And reading the state back should reflect all committed updates
```

---

## 5. Implementation Tasks Roadmap

- **Task 1: Disk-Backed SQLite Vector Store ([src/notebooklm/adapters/sqlite_vector_store.py](src/notebooklm/adapters/sqlite_vector_store.py))**
  - Files: [src/notebooklm/adapters/sqlite_vector_store.py](src/notebooklm/adapters/sqlite_vector_store.py), [tests/features/39_sqlite_vector_store.feature](tests/features/39_sqlite_vector_store.feature), [tests/step_defs/test_39_sqlite_vector_store.py](tests/step_defs/test_39_sqlite_vector_store.py)
  - Verification: `uv run pytest tests/step_defs/test_39_sqlite_vector_store.py`

- **Task 2: Hardened Async Event Hub & WebSockets Auto-Pruning ([src/notebooklm/services/hardened_event_hub.py](src/notebookbridge/services/hardened_event_hub.py))**
  - Files: [src/notebooklm/services/hardened_event_hub.py](src/notebookbridge/services/hardened_event_hub.py), [tests/features/40_hardened_event_hub.feature](tests/features/40_hardened_event_hub.feature), [tests/step_defs/test_40_hardened_event_hub.py](tests/step_defs/test_40_hardened_event_hub.py)
  - Verification: `uv run pytest tests/step_defs/test_40_hardened_event_hub.py`

- **Task 3: Atomic State Store & Subprocess Timeouts ([src/notebooklm/adapters/atomic_json_state.py](src/notebookbridge/adapters/atomic_json_state.py))**
  - Files: [src/notebooklm/adapters/atomic_json_state.py](src/notebookbridge/adapters/atomic_json_state.py), [tests/features/41_atomic_state_store.feature](tests/features/41_atomic_state_store.feature), [tests/step_defs/test_41_atomic_state_store.py](tests/step_defs/test_41_atomic_state_store.py)
  - Verification: `uv run pytest tests/step_defs/test_41_atomic_state_store.py`

---

## 6. Verification & Quality Gates Strategy

1. **BDD Test Suite Pass**: All step definitions pass cleanly with `uv run pytest`.
2. **Static Type Safety**: `uv run ty check` reports 0 errors.
3. **Style & Quality**: `uv run ruff check .` and `uv run ruff format --check .` report 0 issues.

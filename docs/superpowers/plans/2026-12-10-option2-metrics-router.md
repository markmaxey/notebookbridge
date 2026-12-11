# Option 2: System Metrics Collector & Router Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement `SystemMetricsCollector` service and real-time REST (`/api/v1/metrics`) & WebSockets (`/ws/metrics`) router for live system observability (CPU, RAM, vector count, search latency).

**Architecture:** Create [src/notebooklm/services/metrics_service.py](../../../src/notebookbridge/services/metrics_service.py) containing `SystemMetricsCollector` and `SystemMetrics`. Create [src/notebooklm/adapters/web/routers/metrics.py](../../../src/notebookbridge/adapters/web/routers/metrics.py) FastAPI router and mount it in [src/notebooklm/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py).

**Tech Stack:** Python 3.11+, FastAPI, Starlette, pytest, pytest-bdd, ty, ruff.

**Spec:** [docs/superpowers/specs/2026-12-10-v1-2-0-egm-technical-spec.md](../specs/2026-12-10-v1-2-0-egm-technical-spec.md) (Layer 7.2) & [docs/superpowers/specs/2026-12-10-v1-2-0-pre-mortem-audit.md](../specs/2026-12-10-v1-2-0-pre-mortem-audit.md) (PM-02)

## Global Constraints
- Must use `uv` for test and type verification.
- BDD executable test files in [tests/features/43_system_metrics.feature](../../../tests/features/43_system_metrics.feature) with step defs in [tests/step_defs/test_43_system_metrics.py](../../../tests/step_defs/test_43_system_metrics.py).
- Strict type safety (`uv run ty check`) and zero lint errors (`uv run ruff check .`).

## Review Focus
- Thread safety of metrics recording.
- Correct FastAPI REST endpoint payload and WebSockets broadcast format.

---

### Task 1: BDD Test Feature & Step Definitions for System Metrics

**Files:**
- Create: [tests/features/43_system_metrics.feature](../../../tests/features/43_system_metrics.feature)
- Create: [tests/step_defs/test_43_system_metrics.py](../../../tests/step_defs/test_43_system_metrics.py)

- [ ] **Step 1: Write BDD Feature File ([tests/features/43_system_metrics.feature](../../../tests/features/43_system_metrics.feature))**
- [ ] **Step 2: Write BDD Step Definitions ([tests/step_defs/test_43_system_metrics.py](../../../tests/step_defs/test_43_system_metrics.py))**
- [ ] **Step 3: Run pytest to confirm tests fail prior to implementation**
  - Run: `uv run pytest tests/step_defs/test_43_system_metrics.py`

### Task 2: Implement SystemMetricsCollector & REST/WS Metrics Router

**Files:**
- Create: [src/notebooklm/services/metrics_service.py](../../../src/notebookbridge/services/metrics_service.py)
- Create: [src/notebooklm/adapters/web/routers/metrics.py](../../../src/notebookbridge/adapters/web/routers/metrics.py)
- Modify: [src/notebooklm/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py)
- Modify: [src/notebooklm/services/__init__.py](../../../src/notebookbridge/services/__init__.py)

- [ ] **Step 1: Implement `SystemMetricsCollector` in [src/notebooklm/services/metrics_service.py](../../../src/notebookbridge/services/metrics_service.py)**
- [ ] **Step 2: Implement [metrics.py](../../../src/notebookbridge/adapters/web/routers/metrics.py) FastAPI router with REST `/api/v1/metrics` & WebSockets `/ws/metrics`**
- [ ] **Step 3: Mount router in [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py) app**
- [ ] **Step 4: Run full verification gate**
  - `uv run pytest tests/step_defs/test_43_system_metrics.py`
  - `uv run ty check`
  - `uv run ruff check .`

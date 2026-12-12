# Capability 19: Production Operational Risk Mitigation Suite Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Provide comprehensive production operational risk mitigations across batch scaling, multi-backend API contract drift, browser session expiry, and live multi-file target uploads via synthetic offline batch tests, multi-target mock contract suites, fast preflight session health checking with system tray warnings, and opt-in multi-source live canary probes.

**Architecture:** Implement high-capacity synthetic batch fixtures in `tests/e2e/test_batch_scale.py` under `@pytest.mark.batch_scale`, BDD multi-backend API contract specs in `tests/features/54_multi_backend_contracts.feature`, fast HTTP preflight session checking (`PreflightValidator.check_google_session()`) with system tray notification popups in `src/notebookbridge/adapters/tray_scheduler.py`, and opt-in multi-source live canary probe scenarios in `tests/e2e/smoke/test_notebooklm_live_probe.py`.

**Tech Stack:** Python 3.11+, `pytest`, `pytest-bdd`, `ty`, `ruff`, `modern-python` toolchain with `uv`.

**Spec:** [docs/superpowers/specs/2026-12-11-layer19-production-risk-mitigation-spec.md](../specs/2026-12-11-layer19-production-risk-mitigation-spec.md)

---

## Global Constraints

- Python 3.11+ strict typing compatible with `ty check`.
- Code formatting and linting clean via `ruff check . && ruff format --check .`.
- Exclusively BDD executable Gherkin feature testing via `pytest-bdd`.
- Performance budget cap: 50 synthetic multi-format files processed in under 5 seconds.
- Preflight session health check execution target: < 500ms.

---

### Task 1: Feature 19.1 — Synthetic Multi-Format Offline Batch Scale Test Suite (Can Run in Parallel - Worktree / Subagent A)

**Files:**
- Modify: [pyproject.toml](../../../pyproject.toml) (register `batch_scale` marker)
- Create: [tests/features/53_synthetic_batch_scale.feature](../../../tests/features/53_synthetic_batch_scale.feature)
- Create: [tests/e2e/test_batch_scale.py](../../../tests/e2e/test_batch_scale.py)

**Interfaces:**
- Consumes: `ConsolidationService`, `AtomicJsonStateRepository`, `ContentHash`
- Produces: `@pytest.mark.batch_scale` test suite verifying 50 synthetic multi-format files (PDF, DOCX, XLSX, HTML, audio stubs) processed in < 5s with SHA-256 deduplication and error quarantining

- [ ] **Step 1: Register `batch_scale` marker in `pyproject.toml`**
- [ ] **Step 2: Create Gherkin feature file `tests/features/53_synthetic_batch_scale.feature`**
- [ ] **Step 3: Implement step definitions and synthetic batch generators in `tests/e2e/test_batch_scale.py`**
- [ ] **Step 4: Run verification gate**
  ```bash
  uv run pytest -m batch_scale -v --no-cov
  ```

---

### Task 2: Feature 19.2 — Multi-Backend Gateway Offline Contract Test Suite (Can Run in Parallel - Worktree / Subagent B)

**Files:**
- Create: [tests/features/54_multi_backend_contracts.feature](../../../tests/features/54_multi_backend_contracts.feature)
- Create: [tests/step_defs/test_54_multi_backend_contracts.py](../../../tests/step_defs/test_54_multi_backend_contracts.py)

**Interfaces:**
- Consumes: `AnythingLLMProvider`, `LocalRAGProvider`, `ObsidianExporter`
- Produces: Executable BDD contract tests against local FastAPI mock endpoints verifying REST/WebSocket schemas and Obsidian front-matter syntax

- [ ] **Step 1: Create Gherkin feature file `tests/features/54_multi_backend_contracts.feature`**
- [ ] **Step 2: Implement step definitions and mock endpoints in `tests/step_defs/test_54_multi_backend_contracts.py`**
- [ ] **Step 3: Run verification gate**
  ```bash
  uv run pytest tests/step_defs/test_54_multi_backend_contracts.py -v --no-cov
  ```

---

### Task 3: Feature 19.3 — Fast Preflight Session Health Checker & System Tray Warning (Sequential - Subagent C / Main)

**Files:**
- Modify: [src/notebookbridge/services/validation.py](../../../src/notebookbridge/services/validation.py)
- Modify: [src/notebookbridge/adapters/tray_scheduler.py](../../../src/notebookbridge/adapters/tray_scheduler.py)
- Create: [tests/features/55_preflight_session_health.feature](../../../tests/features/55_preflight_session_health.feature)
- Create: [tests/step_defs/test_55_preflight_session_health.py](../../../tests/step_defs/test_55_preflight_session_health.py)

**Interfaces:**
- Consumes: `PreflightValidator`, `SystemTrayAdapter`
- Produces: `PreflightValidator.check_google_session()` (<500ms HTTP check) and `SystemTrayAdapter.notify_session_expired()`

- [ ] **Step 1: Create Gherkin feature file `tests/features/55_preflight_session_health.feature`**
- [ ] **Step 2: Implement `check_google_session()` in `src/notebookbridge/services/validation.py`**
- [ ] **Step 3: Implement `notify_session_expired()` in `src/notebookbridge/adapters/tray_scheduler.py`**
- [ ] **Step 4: Implement step definitions in `tests/step_defs/test_55_preflight_session_health.py`**
- [ ] **Step 5: Run verification gate**
  ```bash
  uv run pytest tests/step_defs/test_55_preflight_session_health.py -v --no-cov
  ```

---

### Task 4: Feature 19.4 — Opt-In Multi-Source Live Canary Probe Scenario (Sequential - Subagent D / Main)

**Files:**
- Modify: [tests/features/51_hybrid_smoke_suite.feature](../../../tests/features/51_hybrid_smoke_suite.feature)
- Modify: [tests/e2e/smoke/test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py)

**Interfaces:**
- Consumes: `PlaywrightNotebookLMGateway`, `NotebookLMTargetProvider`
- Produces: Opt-in live multi-source scenario uploading 3 multi-format fixtures with context metadata assertions prior to teardown

- [ ] **Step 1: Append multi-source scenario to `tests/features/51_hybrid_smoke_suite.feature`**
- [ ] **Step 2: Implement multi-source step definitions in `tests/e2e/smoke/test_notebooklm_live_probe.py`**
- [ ] **Step 3: Run verification gate**
  ```bash
  NOTEBOOKLM_LIVE_SMOKE=true NOTEBOOKLM_LIVE_MULTI_SOURCE=true uv run pytest tests/e2e/smoke/test_notebooklm_live_probe.py -v --no-cov
  ```

---

## Final Milestone Verification Gate

Execute full repository quality suite:
```bash
uv run pytest -m batch_scale -v --no-cov
uv run pytest tests/step_defs/test_54_multi_backend_contracts.py tests/step_defs/test_55_preflight_session_health.py -v --no-cov
uv run ty check
uv run ruff check .
```

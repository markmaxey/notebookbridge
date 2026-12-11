# Option 1: Subprocess Execution Guard Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement a thread-safe, timeout-enforced Subprocess Execution Guard (`SubprocessGuard`) for external CLI invocations (e.g. pytesseract / ffmpeg) to prevent hung subprocesses and translate OS process failures into domain-specific exceptions.

**Architecture:** Create [src/notebooklm/services/subprocess_guard.py](../../../src/notebookbridge/services/subprocess_guard.py) containing `SubprocessGuard` and domain exceptions (`SubprocessTimeoutError`, `SubprocessExecutionError`). Refactor `OCREngineAdapter` in [src/notebooklm/adapters/ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py) to accept timeout budgets (default 30.0s) and leverage `SubprocessGuard`.

**Tech Stack:** Python 3.11+, `subprocess`, `pytest`, `pytest-bdd`, `ty`, `ruff`.

**Spec:** [docs/superpowers/specs/2026-12-10-v1-2-0-egm-technical-spec.md](../specs/2026-12-10-v1-2-0-egm-technical-spec.md) & [docs/superpowers/specs/2026-12-10-v1-2-0-pre-mortem-audit.md](../specs/2026-12-10-v1-2-0-pre-mortem-audit.md) (PM-04)

## Global Constraints
- Must use `uv` for test and type verification.
- BDD executable test files in [tests/features/42_subprocess_guard.feature](../../../tests/features/42_subprocess_guard.feature) with step defs in [tests/step_defs/test_42_subprocess_guard.py](../../../tests/step_defs/test_42_subprocess_guard.py).
- Strict type safety (`uv run ty check`) and zero lint errors (`uv run ruff check .`).

## Review Focus
- Handling `subprocess.TimeoutExpired` gracefully without leaving zombie subprocesses.
- Converting low-level OS errors into domain exceptions (`SubprocessTimeoutError`, `OCRExtractionError`).

---

### Task 1: BDD Test Feature & Step Definitions for Subprocess Guard

**Files:**
- Create: [tests/features/42_subprocess_guard.feature](../../../tests/features/42_subprocess_guard.feature)
- Create: [tests/step_defs/test_42_subprocess_guard.py](../../../tests/step_defs/test_42_subprocess_guard.py)

- [ ] **Step 1: Write BDD Feature File ([tests/features/42_subprocess_guard.feature](../../../tests/features/42_subprocess_guard.feature))**
- [ ] **Step 2: Write BDD Step Definitions ([tests/step_defs/test_42_subprocess_guard.py](../../../tests/step_defs/test_42_subprocess_guard.py))**
- [ ] **Step 3: Run pytest to confirm tests fail prior to implementation**
  - Run: `uv run pytest tests/step_defs/test_42_subprocess_guard.py`

### Task 2: Implement SubprocessGuard Service & Domain Exceptions

**Files:**
- Create: [src/notebooklm/services/subprocess_guard.py](../../../src/notebookbridge/services/subprocess_guard.py)
- Modify: [src/notebooklm/services/__init__.py](../../../src/notebookbridge/services/__init__.py)

- [ ] **Step 1: Implement `SubprocessGuard` with timeout execution and exception translation**
- [ ] **Step 2: Export `SubprocessGuard`, `SubprocessTimeoutError`, `SubprocessExecutionError` in `services/__init__.py`**
- [ ] **Step 3: Integrate `SubprocessGuard` into `OCREngineAdapter` in [src/notebooklm/adapters/ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py)**
- [ ] **Step 4: Run full verification gate**
  - `uv run pytest tests/step_defs/test_42_subprocess_guard.py`
  - `uv run ty check`
  - `uv run ruff check .`

# Layer 1.1: Fault Tolerance, Retries & Atomic Checkpoints Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement `CheckpointService` and `ResilientExecutionEngine` to provide retry capabilities (`tenacity`) and crash-resilient batch checkpointing over `JsonStateRepository`.

**Architecture:** A `ResilientExecutionEngine` wraps transient I/O and network operations with exponential backoff retry policies via `tenacity`. A `CheckpointService` orchestrates batch document ingestion, committing intermediate progress to `JsonStateRepository` per item so partial failures resume from the last known checkpoint without duplicate work.

**Tech Stack:** Python 3.11+, `tenacity`, `pytest-bdd`, `JsonStateRepository`, `uv`.

**Spec:** [docs/superpowers/specs/2026-12-09-egm-comprehensive-module-architecture.md](../specs/2026-12-09-egm-comprehensive-module-architecture.md)

## Global Constraints

- Manage dependencies strictly via `uv` (`uv add tenacity`).
- Domain models in `src/notebooklm/domain/` MUST remain zero-dependency. `services/` and `adapters/` may use `tenacity`.
- Require all tests to be written using `pytest-bdd` with executable `.feature` files (`tests/features/`) and step defs (`tests/step_defs/`).
- Verification gate: `uv run pytest`, `uv run ty check`, `uv run ruff check . && uv run ruff format --check .`.

## Review Focus

- **Transient I/O Retries:** Retries must only trigger on configured retryable exception types (e.g., `OSError`, `TimeoutError`), not on permanent errors (`ValidationError`).
- **Batch Partial Failures:** When a batch of 10 items fails on item 5, items 1-4 must remain committed in `JsonStateRepository`.
- **Corrupted State Protection:** `CheckpointService` must handle `StateError` from corrupted `state.json` without clobbering or ignoring it.
- **Max Retry Exhaustion:** After reaching `max_attempts`, `ResilientExecutionEngine` must re-raise the original underlying exception.
- **Exponential Backoff Bounds:** Retry delays must observe configured `min_delay` and `max_delay` parameters.

---

### Task 1: Add `tenacity` Dependency & Define `ResilientExecutionEngine`

**Files:**
- Modify: [pyproject.toml](../../../pyproject.toml)
- Create: [src/notebooklm/services/resilience.py](../../../src/notebookbridge/services/resilience.py)
- Create: [tests/features/08_resilience.feature](../../../tests/features/08_resilience.feature)
- Create: [tests/step_defs/test_08_resilience.py](../../../tests/step_defs/test_08_resilience.py)

**Interfaces:**
- Produces: `ResilientExecutionEngine(max_attempts: int = 3, min_delay: float = 0.1, max_delay: float = 1.0, retry_exceptions: tuple[type[BaseException], ...] = (OSError, TimeoutError))` with `execute(func: Callable[[], T]) -> T`.

- [ ] **Step 1: Add `tenacity` dependency via `uv`**

Run: `uv add tenacity`

- [ ] **Step 2: Write failing BDD test feature for resilience engine**

Create [tests/features/08_resilience.feature](../../../tests/features/08_resilience.feature):
```gherkin
Feature: Resilient Execution Engine with Retries
  Scenario: Retrying transient errors until success
    Given a resilient execution engine with max attempts 3
    When a function fails 2 times with OSError before succeeding
    Then the resilient execution engine should return the successful result
    And total function invocations should equal 3

  Scenario: Exhausting retries on persistent transient error
    Given a resilient execution engine with max attempts 3
    When a function fails 3 times with TimeoutError
    Then a TimeoutError should be raised
    And total function invocations should equal 3
```

- [ ] **Step 3: Implement step definitions in [tests/step_defs/test_08_resilience.py](../../../tests/step_defs/test_08_resilience.py)**

Create [tests/step_defs/test_08_resilience.py](../../../tests/step_defs/test_08_resilience.py) linking to [08_resilience.feature](../../../tests/features/08_resilience.feature).

- [ ] **Step 4: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_08_resilience.py`
Expected: FAIL (module `notebooklm.services.resilience` not found)

- [ ] **Step 5: Implement `ResilientExecutionEngine` in [src/notebooklm/services/resilience.py](../../../src/notebookbridge/services/resilience.py)**

Implement class `ResilientExecutionEngine` using `tenacity.Retrying`, `stop_after_attempt`, `wait_exponential`, and `retry_if_exception_type`.

- [ ] **Step 6: Run verification gate**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add pyproject.toml uv.lock src/notebooklm/services/resilience.py tests/features/08_resilience.feature tests/step_defs/test_08_resilience.py
git commit -m "feat(resilience): add tenacity-backed ResilientExecutionEngine"
```

---

### Task 2: Implement `CheckpointService` with Atomic Batch Recovery

**Files:**
- Create: [src/notebooklm/services/checkpoint.py](../../../src/notebookbridge/services/checkpoint.py)
- Create: [tests/features/09_checkpoint.feature](../../../tests/features/09_checkpoint.feature)
- Create: [tests/step_defs/test_09_checkpoint.py](../../../tests/step_defs/test_09_checkpoint.py)

**Interfaces:**
- Consumes: `JsonStateRepository` ([src/notebooklm/adapters/json_state.py](../../../src/notebookbridge/adapters/json_state.py)), `IngestionState` ([src/notebooklm/domain/state.py](../../../src/notebookbridge/domain/state.py)), `ResilientExecutionEngine` ([src/notebooklm/services/resilience.py](../../../src/notebookbridge/services/resilience.py))
- Produces: `CheckpointService(repo: StateRepository, execution_engine: ResilientExecutionEngine | None = None)` with `process_batch(items: Sequence[SourceDocument], sync_fn: Callable[[SourceDocument], str]) -> dict[str, Any]`.

- [ ] **Step 1: Write failing BDD feature for `CheckpointService`**

Create [tests/features/09_checkpoint.feature](../../../tests/features/09_checkpoint.feature):
```gherkin
Feature: Batch Checkpoint Service
  Scenario: Committing progress atomically per document
    Given a CheckpointService with a temporary JsonStateRepository
    When processing a batch of 3 documents where document 2 fails
    Then document 1 should be recorded in state as synced
    And document 3 should remain unsynced
    And the batch results should record 1 success and 1 error

  Scenario: Resuming processing from last checkpoint
    Given a CheckpointService with state containing document 1
    When processing a batch containing document 1 and document 2
    Then document 1 should be skipped as already synced
    And document 2 should be processed and recorded in state
```

- [ ] **Step 2: Implement step definitions in [tests/step_defs/test_09_checkpoint.py](../../../tests/step_defs/test_09_checkpoint.py)**

Create [tests/step_defs/test_09_checkpoint.py](../../../tests/step_defs/test_09_checkpoint.py) linking to [09_checkpoint.feature](../../../tests/features/09_checkpoint.feature).

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_09_checkpoint.py`
Expected: FAIL (module `notebooklm.services.checkpoint` not found)

- [ ] **Step 4: Implement `CheckpointService` in [src/notebooklm/services/checkpoint.py](../../../src/notebookbridge/services/checkpoint.py)**

Implement `CheckpointService` with `process_batch()`. Check `state.is_synced()` before invoking `sync_fn`, use `execution_engine` for transient retries, and call `repo.save(state)` immediately after each successful document sync.

- [ ] **Step 5: Run full verification gate**

Run: `uv run pytest && uv run ty check && uv run ruff check . && uv run ruff format --check .`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebooklm/services/checkpoint.py tests/features/09_checkpoint.feature tests/step_defs/test_09_checkpoint.py
git commit -m "feat(checkpoint): add CheckpointService for resilient batch ingestion"
```

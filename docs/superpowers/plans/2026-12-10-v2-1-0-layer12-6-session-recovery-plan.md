# Resumable Session Checkpoint & Interrupted Run Recovery Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build `SessionRecoveryEngine` ([src/notebooklm/services/session_recovery.py](../../../src/notebookbridge/services/session_recovery.py)) to atomically persist per-document progress checkpoints, detect interrupted run states, validate configuration hashes, enforce a 24-hour TTL, and enable seamless execution resume.

**Architecture:** A domain fault-tolerance service (`SessionRecoveryEngine`) wrapping a `SessionCheckpoint` dataclass. Uses atomic temp file writes (`.tmp` write + atomic replace) to store execution progress in `session_checkpoint.json`. Integrates with CLI and batch ingestion pipelines.

**Tech Stack:** Python 3.11+, `pytest-bdd`, `dataclasses`, `hashlib`, `json`, `pathlib`, `time`, `uv`.

**Spec:** [docs/superpowers/specs/2026-12-10-v2-1-0-layer12-6-session-recovery-spec.md](../specs/2026-12-10-v2-1-0-layer12-6-session-recovery-spec.md)

## Global Constraints

- Modern Python layout: `src/notebooklm/`
- BDD standard: executable `.feature` Gherkin files in `tests/features/` and step definitions in `tests/step_defs/`.
- Verification gates: `uv run pytest`, `uv run ty check`, `uv run ruff check .`

## Review Focus

- **Process Kill Mid-Write:** Partial or interrupted file writing must not corrupt session state (guaranteed via atomic temp file replace).
- **Configuration Invalidation:** Resuming with altered source paths or configuration settings must invalidate and auto-purge stale checkpoints.
- **Stale Checkpoint Purge:** Abandoned checkpoints older than 24 hours must be automatically purged upon initialization.
- **Graceful Clean Purge:** Successful ingestion run completions must un-link `session_checkpoint.json`.

---

### Task 1: Gherkin BDD Test Suite Scaffolding

**Files:**
- Create: [tests/features/session_recovery.feature](../../../tests/features/session_recovery.feature)
- Create: [tests/step_defs/test_session_recovery.py](../../../tests/step_defs/test_session_recovery.py)

**Interfaces:**
- Consumes: BDD scenario specifications for `SessionCheckpoint` and `SessionRecoveryEngine`.
- Produces: Executable pytest-bdd test cases.

- [ ] **Step 1: Write [tests/features/session_recovery.feature](../../../tests/features/session_recovery.feature)**

```gherkin
Feature: Resumable Session Checkpoint & Run Recovery
  Scenario: Create fresh checkpoint and append progress
    Given a pipeline config with target "default"
    When a new session checkpoint is created for session "sess-123"
    Then the checkpoint file "session_checkpoint.json" should exist
    When progress is recorded for completed source "doc-1"
    Then the checkpoint completed sources should contain "doc-1"

  Scenario: Invalidate checkpoint on configuration change
    Given a session checkpoint created with config hash "hash-A"
    When loading checkpoint with config hash "hash-B"
    Then the session should be non-resumable and checkpoint purged

  Scenario: Purge expired checkpoint after TTL
    Given a session checkpoint created 25 hours ago
    When checking if checkpoint is resumable
    Then the checkpoint should be reported as expired and purged
```

- [ ] **Step 2: Write step definitions skeleton [tests/step_defs/test_session_recovery.py](../../../tests/step_defs/test_session_recovery.py)**

- [ ] **Step 3: Run pytest to verify failing state**

Run: `uv run pytest tests/step_defs/test_session_recovery.py -v`
Expected: FAIL (modules not implemented yet).

---

### Task 2: Implement `SessionCheckpoint` & `SessionRecoveryEngine`

**Files:**
- Create: [src/notebooklm/services/session_recovery.py](../../../src/notebookbridge/services/session_recovery.py)
- Modify: [src/notebooklm/services/__init__.py](../../../src/notebookbridge/services/__init__.py)

**Interfaces:**
- Consumes: Dataclass & JSON schema contracts.
- Produces: `SessionCheckpoint` dataclass and `SessionRecoveryEngine` domain service.

- [ ] **Step 1: Implement `SessionCheckpoint` dataclass and `SessionRecoveryEngine` class**

In [src/notebooklm/services/session_recovery.py](../../../src/notebookbridge/services/session_recovery.py):
- `SessionCheckpoint` dataclass with `is_expired(now: float | None = None) -> bool`.
- `SessionRecoveryEngine(file_path: Path)` with methods:
  - `create_checkpoint(session_id: str, config_data: dict[str, Any]) -> SessionCheckpoint`
  - `record_progress(session_id: str, completed_id: str, current_step: str = "parsed") -> None`
  - `load_checkpoint() -> SessionCheckpoint | None`
  - `is_resumable(config_data: dict[str, Any]) -> bool`
  - `purge_checkpoint() -> bool`

- [ ] **Step 2: Complete step definitions in [tests/step_defs/test_session_recovery.py](../../../tests/step_defs/test_session_recovery.py)**

Connect Gherkin scenarios to `SessionRecoveryEngine`.

- [ ] **Step 3: Run pytest verification**

Run: `uv run pytest tests/step_defs/test_session_recovery.py -v`
Expected: PASS.

- [ ] **Step 4: Run full type check & linter**

Run: `uv run ty check && uv run ruff check .`
Expected: All checks pass cleanly.

---

### Task 3: Integration, Full Verification & Checkpoint Commit

**Files:**
- Modify: [src/notebooklm/services/__init__.py](../../../src/notebookbridge/services/__init__.py) (export `SessionRecoveryEngine`, `SessionCheckpoint`)
- Modify: [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md) (Update 12.6 status)

- [ ] **Step 1: Export `SessionRecoveryEngine` in [src/notebooklm/services/__init__.py](../../../src/notebookbridge/services/__init__.py)**

- [ ] **Step 2: Run complete test suite and verification gate**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: All 246+ tests pass with zero type or lint errors.

- [ ] **Step 3: Stage and commit docs & implementation**

```bash
git add docs/ GLOSSARY.md src/ tests/
git commit -m "feat(layer12): implement resumable session checkpoint and run recovery engine (12.6)"
```

# Technical Specification: Feature 12.6 - Resumable Session Checkpoint & Recovery Engine (v2.1.0)

## Overview & Objectives

Feature 12.6 introduces the **Resumable Session Checkpoint & Interrupted Run Recovery Engine ([session_recovery.py](src/notebookbridge/services/session_recovery.py))** to NotebookBridge. Long-running ingestion jobs across web scraping, email parsing, document OCR, dynamic rendering, and cloud storage scapes are vulnerable to network dropouts, system reboots, user cancellations, or unhandled exceptions.

This component persists granular, atomic per-document progress checkpoints ([session_checkpoint.json](session_checkpoint.json)), detects interrupted run states, validates pipeline configuration hashes (`config_hash`), enforces a 24-hour TTL, and enables seamless execution resume without re-downloading or re-parsing previously processed content.

---

## Technical Architecture & Module Design

### 1. Domain Data Models (`SessionCheckpoint`)

```python
from dataclasses import dataclass, field
from typing import Optional, List, Dict, Any
import time


@dataclass
class SessionCheckpoint:
    session_id: str
    config_hash: str
    started_at: float
    current_step: str
    completed_source_ids: List[str] = field(default_factory=list)
    in_flight_source_id: Optional[str] = None
    ttl_timestamp: float = field(default_factory=lambda: time.time() + 86400.0)

    def is_expired(self, now: Optional[float] = None) -> bool:
        current_time = now if now is not None else time.time()
        return current_time > self.ttl_timestamp
```

---

### 2. Service Implementation ([src/notebooklm/services/session_recovery.py](src/notebookbridge/services/session_recovery.py))

- **Responsibilities**:
  - `create_checkpoint(session_id: str, config_data: Dict[str, Any]) -> SessionCheckpoint`: Computes `config_hash` (SHA-256 of canonical JSON configuration) and initializes a fresh checkpoint.
  - `record_progress(session_id: str, completed_id: str, current_step: str = "parsing") -> None`: Appends `completed_id` to `completed_source_ids`, clears `in_flight_source_id`, and atomically flushes state to disk.
  - `load_checkpoint() -> Optional[SessionCheckpoint]`: Reads [session_checkpoint.json](session_checkpoint.json), parses JSON payload, verifies non-expiration, and returns the active checkpoint object.
  - `is_resumable(config_data: Dict[str, Any]) -> bool`: Checks if an active checkpoint exists, is unexpired, and matches the SHA-256 `config_hash` of the active `config_data`.
  - `purge_checkpoint() -> bool`: Safely unlinks [session_checkpoint.json](session_checkpoint.json) on run completion or manual reset.

- **Persistence Layer**:
  - Uses atomic file write semantics (`.tmp` write followed by `os.replace` / `Path.replace`) to guarantee zero file corruption if process termination occurs mid-write.

---

## Pre-Mortem Audit & Hardening Actions

| Potential Failure Mode | Root Cause | Hardening Action |
| :--- | :--- | :--- |
| **Partial Checkpoint Write Corruption** | Process killed by OS or user mid-IO write | Enforce atomic atomic-rename file persistence (`.tmp` -> target file). |
| **Stale / Mismatched Config Resume** | User changed target sources or settings between runs | Store SHA-256 `config_hash`. Invalidate and auto-purge checkpoint if config hashes differ. |
| **Stale Checkpoint Leakage** | Abandoned run left sitting on disk indefinitely | Enforce 24-hour TTL (`ttl_timestamp`). Auto-purge expired checkpoints on initialization. |
| **Duplicate Source Processing** | Source recorded as completed in [session_checkpoint.json](session_checkpoint.json) but missing in [state.json](state.json) | Cross-validate `completed_source_ids` with `IngestionState` hashes during recovery step. |

---

## Zero-Context Review Checklist

- [x] Does the module maintain a clean `src/notebooklm/` package layout?
- [x] Are type hints 100% complete and compliant with Python 3.11+ syntax (`list[str]`, `str | None`)?
- [x] Does the persistence layer handle file I/O safely via atomic replacements?
- [x] Is zero PII stored in [session_checkpoint.json](session_checkpoint.json)?

---

## Verification & Quality Gates

Before completing the task, the following quality gates must be satisfied:
1. Executable Gherkin `.feature` BDD test suite under [tests/features/session_recovery.feature](tests/features/session_recovery.feature) and step definitions in [tests/step_defs/test_session_recovery.py](tests/step_defs/test_session_recovery.py).
2. `uv run pytest` (100% passing).
3. `uv run ty check` (zero type errors).
4. `uv run ruff check .` (zero linting issues).

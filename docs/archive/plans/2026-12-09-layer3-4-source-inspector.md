# Epic 3.4 Implementation Plan: Advanced Source Inspector & Sync History Dashboard

**Goal:** Enhance Source Inspector and Sync History Dashboard view model for content preview, token estimation, sync audit trail, and batch retry.

## Target Branch & Worktree
- Branch: `feat/layer3-4-source-inspector`
- Worktree Directory: `../NotebookLM-layer3-4-source-inspector`

## Target Files
- [src/notebooklm/gui/dashboard.py](../../../src/notebookbridge/gui/dashboard.py)
- [tests/features/27_source_inspector_dashboard.feature](../../../tests/features/27_source_inspector_dashboard.feature)
- [tests/step_defs/test_27_source_inspector_dashboard.py](../../../tests/step_defs/test_27_source_inspector_dashboard.py)

## Implementation Steps

### Task 1: BDD Specifications
- Write [tests/features/27_source_inspector_dashboard.feature](../../../tests/features/27_source_inspector_dashboard.feature) covering:
  - Detailed source inspection with character count, word count, and token estimation.
  - Sync history timeline log retrieval.
  - Retrying single failed source entries and batch retrying all failed entries.
  - Exporting sync history log to formatted JSON.

### Task 2: Advanced Dashboard ViewModel Enhancements
- Update `SourceItemViewModel` in [src/notebooklm/gui/dashboard.py](../../../src/notebookbridge/gui/dashboard.py) with `word_count`, `estimated_tokens`, `file_type`, `error_message`, `sync_attempts`.
- Implement in `SourceInspectorDashboard`:
  - `get_detailed_source_inspection(source_id: str) -> dict[str, Any]`
  - `get_sync_history() -> list[dict[str, Any]]`
  - `retry_sync_entry(source_id: str) -> bool`
  - `batch_retry_failed() -> int`
  - `export_sync_history_json() -> str`

### Task 3: Step Definitions & Verification
- Create [tests/step_defs/test_27_source_inspector_dashboard.py](../../../tests/step_defs/test_27_source_inspector_dashboard.py).
- Run verification gates: `uv run pytest`, `uv run ty check`, `uv run ruff check .`.

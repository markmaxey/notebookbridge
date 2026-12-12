# Implementation Plan: Feature 20.1 Pruning Content Loss Guardrail & Key Fact Preservation Engine

**Target Feature:** Feature 20.1 Pruning Content Loss Guardrail & Key Fact Preservation Engine
**Worktree Location:** `/home/markm/.local/share/opencode/worktree/7903cf/feat-20-1-pruning-guardrail`
**Spec Document:** [docs/specs/56_pruning_content_loss_guardrail.md](../../specs/56_pruning_content_loss_guardrail.md)
**Gherkin Feature File:** [tests/features/56_pruning_content_loss_guardrail.feature](../../../tests/features/56_pruning_content_loss_guardrail.feature)
**Target Implementation Files:**
- [src/notebookbridge/domain/exceptions.py](../../../src/notebookbridge/domain/exceptions.py)
- [src/notebookbridge/services/pruning_service.py](../../../src/notebookbridge/services/pruning_service.py)
- [tests/step_defs/test_pruning_service.py](../../../tests/step_defs/test_pruning_service.py)

---

## 1. Plan Overview

This plan implements Feature 20.1 by adding `ContentLossBlockedError` exception, `EntityRetentionResult`, `ContentLossAuditReport`, and `ContentLossGuardrail` engine into [src/notebookbridge/services/pruning_service.py](../../../src/notebookbridge/services/pruning_service.py), integrating `prune_with_guardrail` on `SourcePruningEngine`, and implementing pytest-bdd step definitions in [tests/step_defs/test_pruning_service.py](../../../tests/step_defs/test_pruning_service.py) for [tests/features/56_pruning_content_loss_guardrail.feature](../../../tests/features/56_pruning_content_loss_guardrail.feature).

---

## 2. Step-by-Step Implementation Tasks

### Task 1: Domain Exception Hierarchy Extension
- **File:** [src/notebookbridge/domain/exceptions.py](../../../src/notebookbridge/domain/exceptions.py)
- **Description:** Add `ContentLossBlockedError(ValidationError)` exception to handle cases where document pruning is halted due to potential un-duplicated content/entity loss.
- **Verification:** `uv run ty check`

### Task 2: Data Structures & `ContentLossGuardrail` Class Implementation
- **File:** [src/notebookbridge/services/pruning_service.py](../../../src/notebookbridge/services/pruning_service.py)
- **Description:**
  - Define `EntityRetentionResult` and `ContentLossAuditReport` dataclasses.
  - Implement `ContentLossGuardrail` class:
    - `extract_named_entities(text: str) -> set[str]` for regex entity extraction.
    - `evaluate_pruning(candidate_docs, retained_docs, force_prune=False)` to calculate retention scores and flag unique entity loss.
    - Diagnostic audit summary formatter `format_diagnostic_summary()`.
- **Verification:** `uv run ty check`

### Task 3: `SourcePruningEngine` Integration
- **File:** [src/notebookbridge/services/pruning_service.py](../../../src/notebookbridge/services/pruning_service.py)
- **Description:** Update `SourcePruningEngine.__init__` with optional `enable_guardrail` and `guardrail` parameters. Add `prune_with_guardrail(documents, query="", force_prune=False)` method to run 3-tier pruning followed by content loss guardrail evaluation.
- **Verification:** `uv run ty check`

### Task 4: Pytest-BDD Step Definitions
- **File:** [tests/step_defs/test_pruning_service.py](../../../tests/step_defs/test_pruning_service.py)
- **Description:**
  - Bind `scenarios("../features/56_pruning_content_loss_guardrail.feature")`.
  - Implement `@given`, `@when`, and `@then` step definitions corresponding to all 3 scenarios:
    1. `Detecting unique named entities and blocking accidental pruning of non-redundant content`
    2. `Bypassing content loss guardrail with explicit force-prune flag`
    3. `Logging content loss audit diagnostic reports when pruning is blocked`
- **Verification:** `uv run pytest tests/step_defs/test_pruning_service.py`

### Task 5: Quality Gate & Verification Pass
- Run full suite:
  - `uv run pytest`
  - `uv run ty check`
  - `uv run ruff check . && uv run ruff format --check .`
- Stage and commit with message: `feat(pruning-guardrail): implement content loss guardrail, retention scoring, and force-prune bypass`

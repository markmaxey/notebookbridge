# TargetProvider Protocol & Auto-Create Notebook Engine Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Provide a pluggable multi-target abstract interface (`TargetProvider`) and auto-create notebook engine allowing NotebookBridge to upload sources to Google NotebookLM and extensible alternative backends.

**Architecture:** Define `TargetProvider` protocol in domain model with auto-creation semantics. Implement `NotebookLMTargetProvider` wrapping `NotebookLMGateway` and a flexible `TargetProviderRegistry` for dynamically resolving target engines.

**Tech Stack:** Python 3.11+, `pytest-bdd`, `pydantic`, `typing.Protocol`.

**Spec:** [docs/adr/0013-notebookbridge-rebranding-multi-target-distribution-and-zero-pii-acceptance-testing.md](../../adr/0013-notebookbridge-rebranding-multi-target-distribution-and-zero-pii-acceptance-testing.md) and [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md).

## Global Constraints

- All tests must use executable BDD Gherkin `.feature` files (`tests/features/`) with `pytest-bdd`.
- Type checking must pass with `uv run ty check`.
- Code formatting and linting must pass with `uv run ruff check . && uv run ruff format --check .`.
- Execution test suite must pass with `uv run pytest`.

## Review Focus

- Missing target provider name raises `KeyError` or domain exception.
- Auto-creation returns valid notebook ID when notebook exists or when newly created.
- `upload_document` delegates cleanly to target backend.

---

### Task 1: TargetProvider Domain Protocol & Model Definitions

**Files:**
- Create: [src/notebooklm/domain/target.py](../../../src/notebookbridge/domain/target.py)
- Modify: [src/notebooklm/domain/__init__.py](../../../src/notebookbridge/domain/__init__.py)
- Test: [tests/features/target_provider_domain.feature](../../../tests/features/target_provider_domain.feature)
- Test: [tests/step_defs/test_target_provider_domain.py](../../../tests/step_defs/test_target_provider_domain.py)

**Interfaces:**
- Produces: `TargetProvider` protocol (`target_name() -> str`, `ensure_notebook_exists(title: str) -> str`, `upload_document(notebook_id: str, document: SourceDocument) -> str`, `list_notebooks() -> list[dict[str, str]]`)

- [ ] **Step 1: Write the failing BDD feature test**

Create [tests/features/target_provider_domain.feature](../../../tests/features/target_provider_domain.feature):
```gherkin
Feature: TargetProvider Domain Protocol
  As a developer
  I want a TargetProvider protocol
  So that alternative target backends can be plugged into NotebookBridge

  Scenario: TargetProvider compliance verification
    Given a mock target provider class implementing TargetProvider
    When checking runtime protocol compliance
    Then it is identified as a valid TargetProvider
```

Write [tests/step_defs/test_target_provider_domain.py](../../../tests/step_defs/test_target_provider_domain.py) asserting protocol compliance with `@runtime_checkable`.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_target_provider_domain.py -v`
Expected: FAIL (TargetProvider not defined)

- [ ] **Step 3: Implement `TargetProvider` protocol in [src/notebooklm/domain/target.py](../../../src/notebookbridge/domain/target.py)**

Define `TargetProvider` protocol with `@runtime_checkable` and required methods. Export in [src/notebooklm/domain/__init__.py](../../../src/notebookbridge/domain/__init__.py).

- [ ] **Step 4: Run verification suite**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 5: Commit task**

```bash
git add src/notebooklm/domain/ target_provider_domain.feature tests/step_defs/test_target_provider_domain.py tests/features/target_provider_domain.feature
git commit -m "feat(domain): add TargetProvider protocol definition"
```

---

### Task 2: NotebookLMTargetProvider & TargetProviderRegistry Service

**Files:**
- Create: [src/notebooklm/adapters/target_provider.py](../../../src/notebookbridge/adapters/target_provider.py)
- Create: [src/notebooklm/services/target_engine.py](../../../src/notebookbridge/services/target_engine.py)
- Test: [tests/features/target_engine.feature](../../../tests/features/target_engine.feature)
- Test: [tests/step_defs/test_target_engine.py](../../../tests/step_defs/test_target_engine.py)

**Interfaces:**
- Consumes: `TargetProvider` protocol, `NotebookLMGateway` protocol
- Produces: `NotebookLMTargetProvider`, `TargetProviderRegistry` (`register(provider)`, `get(name) -> TargetProvider`, `auto_create_and_upload(target_name, notebook_title, document) -> tuple[str, str]`)

- [ ] **Step 1: Write the failing BDD feature test**

Create [tests/features/target_engine.feature](../../../tests/features/target_engine.feature):
```gherkin
Feature: Target Engine and Registry
  As a system service
  I want to register target providers and auto-create notebooks before upload
  So that sources are uploaded seamlessly to any target backend

  Scenario: Register and resolve NotebookLM target provider
    Given a TargetProviderRegistry with a NotebookLMTargetProvider
    When requesting target provider "notebooklm"
    Then the registry returns the NotebookLMTargetProvider instance

  Scenario: Auto-create notebook and upload document
    Given a TargetProviderRegistry with a mock target provider
    When auto-creating notebook "Research Notes" and uploading document "doc-1"
    Then the notebook is created and the document remote ID is returned
```

Write step definitions in [tests/step_defs/test_target_engine.py](../../../tests/step_defs/test_target_engine.py).

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_target_engine.py -v`
Expected: FAIL (TargetProviderRegistry not defined)

- [ ] **Step 3: Implement `NotebookLMTargetProvider` and `TargetProviderRegistry`**

Implement `NotebookLMTargetProvider` in [src/notebooklm/adapters/target_provider.py](../../../src/notebookbridge/adapters/target_provider.py) wrapping `NotebookLMGateway`. Implement `TargetProviderRegistry` in [src/notebooklm/services/target_engine.py](../../../src/notebookbridge/services/target_engine.py).

- [ ] **Step 4: Run verification suite**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 5: Commit task**

```bash
git add src/notebooklm/adapters/target_provider.py src/notebooklm/services/target_engine.py tests/features/target_engine.feature tests/step_defs/test_target_engine.py
git commit -m "feat(services): implement NotebookLMTargetProvider and TargetProviderRegistry"
```

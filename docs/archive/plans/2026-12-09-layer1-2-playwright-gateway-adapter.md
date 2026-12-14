# Layer 1.2: Core Playwright Gateway Adapter Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement `PlaywrightNotebookLMGateway` to automate Playwright persistent browser context management, Google authentication verification, notebook selection, source document uploads, and source deletions.

**Architecture:** A `PlaywrightNotebookLMGateway` adapter abstracts the Playwright API behind clean Python domain interfaces (`NotebookLMGateway` protocol). It uses mockable browser context dependencies for unit testing and interacts with the Google NotebookLM UI elements via resilient DOM selection strategies.

**Tech Stack:** Python 3.11+, `playwright`, `pytest-bdd`, `pytest-mock`, `uv`.

**Spec:** [docs/superpowers/specs/2026-12-09-egm-comprehensive-module-architecture.md](../specs/2026-12-09-egm-comprehensive-module-architecture.md)

## Global Constraints

- Manage dependencies strictly via `uv` (`uv add playwright`).
- Keep `src/notebooklm/domain/` 100% free of external runtime imports. Infrastructure adapters in `src/notebooklm/adapters/` may import `playwright`.
- Require all tests to be written using `pytest-bdd` with executable `.feature` files (`tests/features/`) and step defs (`tests/step_defs/`).
- Verification gate: `uv run pytest`, `uv run ty check`, `uv run ruff check . && uv run ruff format --check .`.

## Review Focus

- **Authentication Session Expiry:** Session verification must detect when cookies/tokens expire and raise an explicit `AuthenticationError`.
- **Selector Fragility:** Element selectors must use robust attribute/text strategies to minimize breakdown when Google updates UI layouts.
- **Resource Cleanup:** Browser contexts and pages must be properly closed on exit or exception to avoid leaked processes.
- **Upload Timeout Handling:** Large document uploads must observe configured timeouts and throw retryable errors.

---

### Task 1: Add `playwright` Dependency & Define `NotebookLMGateway` Protocol

**Files:**
- Modify: [pyproject.toml](../../../pyproject.toml)
- Create: [src/notebooklm/domain/protocols.py](../../../src/notebookbridge/domain/protocols.py)
- Create: [tests/features/10_gateway_protocol.feature](../../../tests/features/10_gateway_protocol.feature)
- Create: [tests/step_defs/test_10_gateway_protocol.py](../../../tests/step_defs/test_10_gateway_protocol.py)

**Interfaces:**
- Produces: `NotebookLMGateway` runtime checkable Protocol defining `authenticate()`, `select_notebook(name: str) -> str`, `upload_source(notebook_id: str, document: SourceDocument) -> str`, and `delete_source(notebook_id: str, remote_source_id: str) -> bool`.

- [ ] **Step 1: Add `playwright` dependency via `uv`**

Run: `uv add playwright`
Expected: `playwright` added to [pyproject.toml](../../../pyproject.toml).

- [ ] **Step 2: Write failing BDD test feature for `NotebookLMGateway` protocol**

Create [tests/features/10_gateway_protocol.feature](../../../tests/features/10_gateway_protocol.feature):
```gherkin
Feature: NotebookLM Gateway Protocol Definition
  Scenario: Verifying protocol implementation compliance
    Given a mock gateway class implementing NotebookLMGateway
    Then it should satisfy the NotebookLMGateway runtime protocol check
```

- [ ] **Step 3: Implement step definitions in [tests/step_defs/test_10_gateway_protocol.py](../../../tests/step_defs/test_10_gateway_protocol.py)**

Create [tests/step_defs/test_10_gateway_protocol.py](../../../tests/step_defs/test_10_gateway_protocol.py).

- [ ] **Step 4: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_10_gateway_protocol.py`
Expected: FAIL (module `notebooklm.domain.protocols` not found)

- [ ] **Step 5: Implement `NotebookLMGateway` protocol in [src/notebooklm/domain/protocols.py](../../../src/notebookbridge/domain/protocols.py)**

Define `NotebookLMGateway` with `@runtime_checkable` `Protocol`.

- [ ] **Step 6: Run verification gate**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 7: Commit**

```bash
git add pyproject.toml uv.lock src/notebooklm/domain/protocols.py tests/features/10_gateway_protocol.feature tests/step_defs/test_10_gateway_protocol.py
git commit -m "feat(domain): define NotebookLMGateway protocol and add playwright dependency"
```

---

### Task 2: Implement `PlaywrightNotebookLMGateway` Adapter

**Files:**
- Create: [src/notebooklm/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py)
- Create: [tests/features/11_playwright_gateway.feature](../../../tests/features/11_playwright_gateway.feature)
- Create: [tests/step_defs/test_11_playwright_gateway.py](../../../tests/step_defs/test_11_playwright_gateway.py)

**Interfaces:**
- Consumes: `NotebookLMGateway` ([src/notebooklm/domain/protocols.py](../../../src/notebookbridge/domain/protocols.py)), `SourceDocument` ([src/notebooklm/domain/models.py](../../../src/notebookbridge/domain/models.py))
- Produces: `PlaywrightNotebookLMGateway(user_data_dir: str | Path = "~/.config/notebooklm/playwright", headless: bool = True)` implementing `NotebookLMGateway`.

- [ ] **Step 1: Write failing BDD feature for `PlaywrightNotebookLMGateway`**

Create [tests/features/11_playwright_gateway.feature](../../../tests/features/11_playwright_gateway.feature):
```gherkin
Feature: Playwright NotebookLM Gateway Adapter
  Scenario: Uploading a source document via mock Playwright page
    Given a PlaywrightNotebookLMGateway initialized with a mock browser context
    When uploading a SourceDocument titled "Test Doc"
    Then the gateway should return a valid remote source identifier
    And the browser context should be cleaned up on close
```

- [ ] **Step 2: Implement step definitions in [tests/step_defs/test_11_playwright_gateway.py](../../../tests/step_defs/test_11_playwright_gateway.py)**

Create [tests/step_defs/test_11_playwright_gateway.py](../../../tests/step_defs/test_11_playwright_gateway.py).

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_11_playwright_gateway.py`
Expected: FAIL (module `notebooklm.adapters.playwright_gateway` not found)

- [ ] **Step 4: Implement `PlaywrightNotebookLMGateway` in [src/notebooklm/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py)**

Implement `PlaywrightNotebookLMGateway` class using `playwright.sync_api`.

- [ ] **Step 5: Run full verification gate**

Run: `uv run pytest && uv run ty check && uv run ruff check . && uv run ruff format --check .`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add src/notebooklm/adapters/playwright_gateway.py tests/features/11_playwright_gateway.feature tests/step_defs/test_11_playwright_gateway.py
git commit -m "feat(adapters): implement PlaywrightNotebookLMGateway"
```

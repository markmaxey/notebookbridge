# Implementation Plan: Feature 20.4 — Non-NotebookLM Multi-Backend Test Suite & Contract Mock Engine

## Plan Overview
This implementation plan covers the step definitions and mock contract assertions for Feature 20.4 (Non-NotebookLM Multi-Backend Test Suite & Contract Mock Engine), fulfilling the approved spec [docs/specs/59_non_notebooklm_contract_mocks.md](../../specs/59_non_notebooklm_contract_mocks.md) and feature file [tests/features/59_non_notebooklm_contract_mocks.feature](../../../tests/features/59_non_notebooklm_contract_mocks.feature).

- **Parent Capability:** Capability 20 (Advanced Reliability, Content Loss Safety & Interface Anti-Fragility)
- **Feature:** Feature 20.4 (Non-NotebookLM Multi-Backend Test Suite & Contract Mock Engine)
- **Target Test File:** [tests/step_defs/test_54_multi_backend_contracts.py](../../../tests/step_defs/test_54_multi_backend_contracts.py)
- **Target Feature File:** [tests/features/59_non_notebooklm_contract_mocks.feature](../../../tests/features/59_non_notebooklm_contract_mocks.feature)
- **Target Source Modules:**
  - [src/notebookbridge/adapters/target_provider.py](../../../src/notebookbridge/adapters/target_provider.py)
  - [src/notebookbridge/extractors/obsidian.py](../../../src/notebookbridge/extractors/obsidian.py)

---

## User Stories & Execution Steps

### Story 1: AnythingLLM REST API Mock Contract & Network Retry Step Definitions
- **Gherkin Target:** `Scenario: Executing AnythingLLM REST API contract verification with simulated network failures`
- **Implementation Goal:**
  - Add `@given("a mock AnythingLLM REST API endpoint")` setting up a stateful FastAPI mock client simulating initial network 503 error before succeeding on retry.
  - Add `@when("dispatching source ingestion requests to AnythingLLM provider")` exercising `AnythingLLMProvider.ensure_notebook_exists()` and `upload_document()` with retry logic or custom transport.
  - Add `@then("it should conform to API schema contracts and handle network retries gracefully")` verifying payload compliance and successful resilience handling.

### Story 2: Local RAG Filesystem Directory Ingestion Contract Step Definitions
- **Gherkin Target:** `Scenario: Verifying Local RAG filesystem directory ingestion contracts`
- **Implementation Goal:**
  - Add `@given("a local RAG target provider directory")` initializing local filesystem target directory fixtures and Local RAG FastAPI mock server client.
  - Add `@when("ingesting consolidated sources into local RAG target")` executing `LocalRAGProvider` ingestion workflow.
  - Add `@then("it should place documents into expected directory structures with valid metadata")` asserting collection creation, payload schema, and filesystem/metadata validity.

### Story 3: Obsidian Knowledge Vault Formatting & Wikilink Integrity Step Definitions
- **Gherkin Target:** `Scenario: Validating Obsidian vault Markdown note formatting and wikilink integrity`
- **Implementation Goal:**
  - Add `@given("a batch of source documents destined for Obsidian vault exporter")` instantiating source document fixtures with breadcrumbs and cross-references.
  - Add `@when("formatting documents for Obsidian vault export")` invoking `ObsidianExporter.export_vault()`.
  - Add `@then("it should generate clean YAML frontmatter and valid wikilink syntax")` parsing exported Markdown notes to confirm frontmatter YAML attributes and `[[wikilink]]` syntax.

---

## Verification & Quality Gates
1. `uv run pytest tests/step_defs/test_54_multi_backend_contracts.py --no-cov`
2. `uv run pytest`
3. `uv run ty check`
4. `uv run ruff check . && uv run ruff format --check .`

# EGM Technical Specification: Feature 20.4 — Non-NotebookLM Multi-Backend Test Suite & Contract Mock Engine

## 1. Domain Taxonomy & Acceptance Criteria

### Capability 20: Advanced Reliability, Content Loss Safety & Interface Anti-Fragility
- **Capability AC:** *System enforces content loss guardrails during pruning, provides interactive and rule-based playlist/podcast item selection for live media acceptance testing, extracts and compacts NotebookLM sources to local disk Markdown archives, expands non-NotebookLM contract test suites, and insulates against external interface/selector drifts.*

---

### Feature 20.4: Non-NotebookLM Multi-Backend Test Suite & Contract Mock Engine
- **Parent Capability:** Capability 20
- **Feature AC:** Expands offline contract tests and BDD step definitions for non-NotebookLM targets (AnythingLLM, Local RAG, Obsidian Vault) to verify API schemas, payload formatting, and error handling without external dependencies.
- **WSJF Score:** 16.00 (Cost of Delay: 32, Job Size: 2)
- **Status:** Planned / Spec Approved
- **Target Feature File:** [tests/features/59_non_notebooklm_contract_mocks.feature](../../tests/features/59_non_notebooklm_contract_mocks.feature)
- **Target Test File:** [tests/step_defs/test_54_multi_backend_contracts.py](../../tests/step_defs/test_54_multi_backend_contracts.py)
- **Target Source Modules:**
  - [src/notebookbridge/adapters/target_provider.py](../../src/notebookbridge/adapters/target_provider.py)
  - [src/notebookbridge/extractors/obsidian.py](../../src/notebookbridge/extractors/obsidian.py)
  - [src/notebookbridge/domain/models.py](../../src/notebookbridge/domain/models.py)
- **Priorization Reference:** [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../adr/0009-wsjf-feature-prioritization-matrix.md)

---

## 2. Executable Gherkin Scenarios Specification

### Target Gherkin Feature File: [tests/features/59_non_notebooklm_contract_mocks.feature](../../tests/features/59_non_notebooklm_contract_mocks.feature)

```gherkin
Feature: 59.1 Non-NotebookLM Multi-Backend Test Suite & Contract Mock Engine

  Scenario: Executing AnythingLLM REST API contract verification with simulated network failures
    Given a mock AnythingLLM REST API endpoint
    When dispatching source ingestion requests to AnythingLLM provider
    Then it should conform to API schema contracts and handle network retries gracefully

  Scenario: Verifying Local RAG filesystem directory ingestion contracts
    Given a local RAG target provider directory
    When ingesting consolidated sources into local RAG target
    Then it should place documents into expected directory structures with valid metadata

  Scenario: Validating Obsidian vault Markdown note formatting and wikilink integrity
    Given a batch of source documents destined for Obsidian vault exporter
    When formatting documents for Obsidian vault export
    Then it should generate clean YAML frontmatter and valid wikilink syntax
```

---

## 3. Architecture & Technical Design (`modern-python`)

### A. AnythingLLM Mock Engine & Network Fault Injection (`AnythingLLMProvider`)
- **Target Module:** [src/notebookbridge/adapters/target_provider.py](../../src/notebookbridge/adapters/target_provider.py)
- **REST Endpoints Mocked:**
  - `POST /api/v1/workspace/new`: Validates payload `{"name": title}` and header `Authorization: Bearer <api_key>`. Returns workspace slug.
  - `POST /api/v1/workspace/{slug}/upload`: Accepts JSON payload `{"title": str, "content": str, "metadata": dict}`. Returns document ID (`doc-anything-<slug>`).
  - `GET /api/v1/workspaces`: Returns array of active workspace dictionaries.
- **Fault Simulation Architecture:**
  - Implements stateful fault simulation where initial API calls trigger temporary 500/503 HTTP errors or network connectivity exceptions (`httpx.RequestError`).
  - `AnythingLLMProvider` retries failed upload requests or surfaces standardized exceptions (`httpx.HTTPStatusError`) with structured diagnostic logs.

### B. Local RAG Directory & Vector DB Ingestion Contract Engine (`LocalRAGProvider`)
- **Target Module:** [src/notebookbridge/adapters/target_provider.py](../../src/notebookbridge/adapters/target_provider.py)
- **REST & Directory Contracts:**
  - `POST /api/v1/rag/collections`: Receives `{"name": title}` and returns collection ID.
  - `POST /api/v1/rag/collections/{collection_id}/ingest`: Ingests structured document chunks with vector dimensional checks (`vector_dim: 1536`).
  - `GET /api/v1/rag/collections/{collection_id}/metadata`: Confirms updated document counts.
- **Filesystem Verification:**
  - Validates creation of target storage subdirectories (`collections/{collection_id}/sources/`).
  - Verifies presence of sidecar JSON metadata files containing title, source URLs, content hashes, and timestamp tags.

### C. Obsidian Knowledge Vault Formatter & Integrity Validator (`ObsidianExporter`)
- **Target Module:** [src/notebookbridge/extractors/obsidian.py](../../src/notebookbridge/extractors/obsidian.py)
- **Formatting Specifications:**
  - **YAML Frontmatter:** Embedded block enclosed between `---` containing `title`, `word_count`, `content_hash`, `author`, `source_url`, `created_at`, and `breadcrumbs`.
  - **Wikilink Syntax Engine:** Automatic conversion of breadcrumbs (`Section A > Topic B` to `[[Section A]] > [[Topic B]]`) and inline chapter references (`See Chapter 1` to `See [[Chapter 1]]`).
  - **Index File Generation:** Automated generation of `_Vault_Index.md` listing relative Markdown note links and metadata summaries.

### D. BDD Step Definition Structure
- **Target Test File:** [tests/step_defs/test_54_multi_backend_contracts.py](../../tests/step_defs/test_54_multi_backend_contracts.py)
- **Binds:** [tests/features/59_non_notebooklm_contract_mocks.feature](../../tests/features/59_non_notebooklm_contract_mocks.feature) via `pytest-bdd` `scenarios()`.
- **Step Mapping Matrix:**

| Gherkin Step | Step Definition Function | Verification Target |
| :--- | :--- | :--- |
| `Given a mock AnythingLLM REST API endpoint` | `given_mock_anythingllm_endpoint()` | Configures FastAPI TestClient with fault-injection state toggle |
| `When dispatching source ingestion requests to AnythingLLM provider` | `when_dispatching_anythingllm_ingestion()` | Invokes `AnythingLLMProvider.ensure_notebook_exists()` and `upload_document()` |
| `Then it should conform to API schema contracts and handle network retries gracefully` | `then_conforms_to_anythingllm_contract()` | Asserts HTTP 200 response, document ID, and fault tolerance handling |
| `Given a local RAG target provider directory` | `given_local_rag_directory()` | Prepares temporary local directory and FastAPI mock client |
| `When ingesting consolidated sources into local RAG target` | `when_ingesting_sources_to_local_rag()` | Invokes `LocalRAGProvider` ingestion workflow |
| `Then it should place documents into expected directory structures with valid metadata` | `then_verifies_local_rag_structures()` | Asserts collection creation, chunk ingestion, and metadata integrity |
| `Given a batch of source documents destined for Obsidian vault exporter` | `given_obsidian_source_batch()` | Instantiates `SourceDocument` batch with breadcrumb tags |
| `When formatting documents for Obsidian vault export` | `when_formatting_obsidian_vault()` | Executes `ObsidianExporter.export_vault()` |
| `Then it should generate clean YAML frontmatter and valid wikilink syntax` | `then_validates_obsidian_vault_integrity()` | Validates YAML frontmatter parsing and `[[wikilink]]` syntax match |

---

## 4. Verification & Quality Gates

To verify Feature 20.4, all changes must pass:
1. `uv run pytest tests/step_defs/test_54_multi_backend_contracts.py --no-cov`
2. `uv run ty check`
3. `uv run ruff check . && uv run ruff format --check .`

---

## 5. Zero-Context Goldfish Review & Verdict

### Review Checklist

| Axis | Criteria | Status | Notes |
| :--- | :--- | :---: | :--- |
| **Requirements Hierarchy** | Capability 20 -> Feature 20.4 mapping defined with ACs and WSJF score. | **PASS** | Fully aligned with [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../adr/0009-wsjf-feature-prioritization-matrix.md). |
| **Gherkin Traceability** | Covers all 3 scenarios from [tests/features/59_non_notebooklm_contract_mocks.feature](../../tests/features/59_non_notebooklm_contract_mocks.feature). | **PASS** | Full scenario step definitions mapped in [tests/step_defs/test_54_multi_backend_contracts.py](../../tests/step_defs/test_54_multi_backend_contracts.py). |
| **Backend Coverage** | AnythingLLM, Local RAG, and Obsidian Vault mock engines detailed. | **PASS** | Outlines schema endpoints, fault injection, directory layout, and frontmatter/wikilinks assertions. |
| **Hyperlink Verification** | All real Markdown file references use valid relative paths. | **PASS** | Validated paths (`../../tests/features/59_non_notebooklm_contract_mocks.feature`, `../../tests/step_defs/test_54_multi_backend_contracts.py`, `../../src/notebookbridge/adapters/target_provider.py`, `../../src/notebookbridge/extractors/obsidian.py`). |
| **Modern Python Standards** | Follows Python 3.11+ type hints (`httpx.Client`, `TestClient`, `dict[str, Any]`), `uv` toolchain, and `pytest-bdd`. | **PASS** | Strict typing and linting gates embedded. |

### Verdict: APPROVED
Specification `docs/specs/59_non_notebooklm_contract_mocks.md` satisfies all design and zero-context review standards. Ready for TDD step definition implementation.

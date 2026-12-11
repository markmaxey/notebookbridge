# Layer 0: Core Domain Models, Consolidation & Validation BDD Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Layer 0 foundational core domain models, state management, document consolidation service, pre-flight validator, ethical crawler policy, and atomic JSON state store for `notebooklm` using 100% Behavior-Driven Development (BDD) with Gherkin `.feature` files and `pytest-bdd`.

**Architecture:** A clean Layered Domain-Driven Design (DDD) architecture in `src/notebooklm/` (`domain/`, `services/`, `adapters/`) where domain models are 100% pure standard library objects, services implement core domain operations, and infrastructure adapters manage persistence via atomic file writes.

**Tech Stack:** Python 3.11+, `uv`, `pytest-bdd`, `ty` (static type checking), `ruff` (linting & formatting), `pytest` / `pytest-cov` (>= 80% coverage).

**Spec:** [docs/superpowers/specs/2026-12-09-egm-comprehensive-module-architecture.md](../specs/2026-12-09-egm-comprehensive-module-architecture.md)

## Global Constraints

- Python version floor: `>= 3.11`
- Global BDD Standard: ALL tests MUST be written as Gherkin `.feature` files (`tests/features/`) with `pytest-bdd` step definitions (`tests/step_defs/`)
- Type checking: `uv run ty check` MUST pass with zero errors
- Linting & formatting: `uv run ruff check .` and `uv run ruff format --check .` MUST pass cleanly
- Test suite: `uv run pytest` MUST pass with >= 80% code coverage
- Domain isolation: `src/notebooklm/domain/` MUST NOT import any third-party runtime library
- Package layout: Standard `src/` layout (`src/notebooklm/`)

## Review Focus

1. **Unchecked PII email input:** Gated profiles with malformed or missing emails must raise `ValidationError` rather than proceeding to network requests.
2. **State store file corruption on crash:** Interrupted state writes must leave existing `state.json` intact via atomic file rename (`state.json.tmp` -> `state.json`).
3. **Exceeding NotebookLM source word limit:** Consolidation bundles exceeding ~500,000 words must split into multiple `ConsolidatedSource` instances.
4. **Invalid robots.txt syntax:** Unparseable `robots.txt` must fall back to conservative default rate limits (crawl delay = 2 seconds).
5. **Disk space exhaustion:** Pre-flight validation when free disk space is under 1GB must return an explicit failure result.

---

### Task 1: Domain Exceptions & Core Models (`src/notebooklm/domain/`)

**Files:**
- Create: [tests/features/01_domain_models.feature](../../../tests/features/01_domain_models.feature)
- Create: [tests/step_defs/test_01_domain_models.py](../../../tests/step_defs/test_01_domain_models.py)
- Create: [src/notebooklm/domain/exceptions.py](../../../src/notebookbridge/domain/exceptions.py)
- Create: [src/notebooklm/domain/models.py](../../../src/notebookbridge/domain/models.py)

**Interfaces:**
- Produces: `DomainError`, `ValidationError`, `ConsolidationError`, `StateError`, `ContentHash`, `ContextMetadata`, `GatedRegistrationProfile`, `SourceDocument`, `ConsolidatedSource`, `Notebook`

- [ ] **Step 1: Write the failing Gherkin feature file and BDD step definitions**

Write [tests/features/01_domain_models.feature](../../../tests/features/01_domain_models.feature) with Scenarios for `ContentHash` generation, `GatedRegistrationProfile` email format validation, and `SourceDocument` creation.

```gherkin
Feature: Core Domain Models & Value Objects
  Scenario: Computing SHA-256 ContentHash from payload
    Given a raw document payload "NotebookLM research document payload"
    When the content hash is generated
    Then the hash value should be 64 hexadecimal characters long
    And identical payloads should yield identical content hashes

  Scenario: Validating gated registration profile emails
    Given a profile with name "Mark Maxey" and invalid email "not-an-email"
    When the GatedRegistrationProfile is instantiated
    Then a ValidationError should be raised
```

Write [tests/step_defs/test_01_domain_models.py](../../../tests/step_defs/test_01_domain_models.py) using `@given`, `@when`, `@then` decorators binding to [tests/features/01_domain_models.feature](../../../tests/features/01_domain_models.feature).

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_01_domain_models.py`
Expected: FAIL with ModuleNotFoundError or step binding failure.

- [ ] **Step 3: Implement domain exceptions and core models**

Create [src/notebooklm/domain/exceptions.py](../../../src/notebookbridge/domain/exceptions.py) and [src/notebooklm/domain/models.py](../../../src/notebookbridge/domain/models.py) with zero third-party dependencies (`dataclasses`, `typing`, `hashlib`, `re`, `datetime`).

- [ ] **Step 4: Run verification tools to verify it passes**

Run: `uv run pytest tests/step_defs/test_01_domain_models.py`
Run: `uv run ty check`
Run: `uv run ruff check .`
Expected: All pass cleanly.

- [ ] **Step 5: Commit**

```bash
git add tests/features/01_domain_models.feature tests/step_defs/test_01_domain_models.py src/notebooklm/domain/exceptions.py src/notebooklm/domain/models.py
git commit -m "feat(domain): add core models, value objects, exceptions, and BDD tests"
```

---

### Task 2: Ingestion State Aggregate & Repository Protocol ([src/notebooklm/domain/state.py](../../../src/notebookbridge/domain/state.py))

**Files:**
- Create: [tests/features/02_domain_state.feature](../../../tests/features/02_domain_state.feature)
- Create: [tests/step_defs/test_02_domain_state.py](../../../tests/step_defs/test_02_domain_state.py)
- Create: [src/notebooklm/domain/state.py](../../../src/notebookbridge/domain/state.py)

**Interfaces:**
- Consumes: `ContentHash` from `notebooklm.domain.models`
- Produces: `StateEntry`, `IngestionState`, `StateRepository` (typing.Protocol)

- [ ] **Step 1: Write the failing Gherkin feature file and BDD step definitions**

Write [tests/features/02_domain_state.feature](../../../tests/features/02_domain_state.feature):

```gherkin
Feature: Ingestion State Tracking Aggregate
  Scenario: Tracking source sync status in IngestionState
    Given an empty IngestionState aggregate
    When a source "doc_001" is registered with hash "abc123hash" and NotebookLM ID "nlm_99"
    Then the state should record "doc_001" as present
    And the state should confirm "doc_001" is synced for hash "abc123hash"
    And the state should confirm "doc_001" is not synced for modified hash "different_hash"
```

Write [tests/step_defs/test_02_domain_state.py](../../../tests/step_defs/test_02_domain_state.py) binding steps to [02_domain_state.feature](../../../tests/features/02_domain_state.feature).

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_02_domain_state.py`
Expected: FAIL with ModuleNotFoundError.

- [ ] **Step 3: Implement `IngestionState` dataclass and `StateRepository` protocol**

Create [src/notebooklm/domain/state.py](../../../src/notebookbridge/domain/state.py) defining `StateEntry`, `IngestionState`, and `StateRepository(typing.Protocol)`.

- [ ] **Step 4: Run verification tools to verify it passes**

Run: `uv run pytest tests/step_defs/test_02_domain_state.py`
Run: `uv run ty check`
Run: `uv run ruff check .`
Expected: All pass cleanly.

- [ ] **Step 5: Commit**

```bash
git add tests/features/02_domain_state.feature tests/step_defs/test_02_domain_state.py src/notebooklm/domain/state.py
git commit -m "feat(domain): add IngestionState aggregate, StateRepository protocol, and BDD tests"
```

---

### Task 3: Consolidation Domain Service ([src/notebooklm/services/consolidation.py](../../../src/notebookbridge/services/consolidation.py))

**Files:**
- Create: [tests/features/03_consolidation.feature](../../../tests/features/03_consolidation.feature)
- Create: [tests/step_defs/test_03_consolidation.py](../../../tests/step_defs/test_03_consolidation.py)
- Create: [src/notebooklm/services/consolidation.py](../../../src/notebookbridge/services/consolidation.py)

**Interfaces:**
- Consumes: `SourceDocument`, `ConsolidatedSource`, `ContentHash` from `notebooklm.domain.models`
- Produces: `ConsolidationService`

- [ ] **Step 1: Write the failing Gherkin feature file and BDD step definitions**

Write [tests/features/03_consolidation.feature](../../../tests/features/03_consolidation.feature):

```gherkin
Feature: Consolidation Domain Service
  Scenario: Bundling multiple source documents into a single consolidated source
    Given a list of 2 source documents for notebook "Bible"
    When ConsolidationService processes the documents with max word cap 500000
    Then a single ConsolidatedSource bundle should be created
    And the bundle content should contain headers for both documents
    And the bundle composite hash should be non-empty

  Scenario: Splitting documents when word count cap is exceeded
    Given a source document exceeding 500000 words
    When ConsolidationService processes the document
    Then multiple ConsolidatedSource bundles should be produced
```

Write [tests/step_defs/test_03_consolidation.py](../../../tests/step_defs/test_03_consolidation.py) binding steps to [03_consolidation.feature](../../../tests/features/03_consolidation.feature).

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_03_consolidation.py`
Expected: FAIL with ModuleNotFoundError.

- [ ] **Step 3: Implement `ConsolidationService`**

Implement `ConsolidationService` in [src/notebooklm/services/consolidation.py](../../../src/notebookbridge/services/consolidation.py).

- [ ] **Step 4: Run verification tools to verify it passes**

Run: `uv run pytest tests/step_defs/test_03_consolidation.py`
Run: `uv run ty check`
Run: `uv run ruff check .`
Expected: All pass cleanly.

- [ ] **Step 5: Commit**

```bash
git add tests/features/03_consolidation.feature tests/step_defs/test_03_consolidation.py src/notebooklm/services/consolidation.py
git commit -m "feat(services): add ConsolidationService and BDD feature tests"
```

---

### Task 4: Pre-Flight Health & PII Validator ([src/notebooklm/services/validation.py](../../../src/notebookbridge/services/validation.py))

**Files:**
- Create: [tests/features/04_validation.feature](../../../tests/features/04_validation.feature)
- Create: [tests/step_defs/test_04_validation.py](../../../tests/step_defs/test_04_validation.py)
- Create: [src/notebooklm/services/validation.py](../../../src/notebookbridge/services/validation.py)

**Interfaces:**
- Consumes: `GatedRegistrationProfile` from `notebooklm.domain.models`
- Produces: `ValidationResult`, `PreflightValidator`

- [ ] **Step 1: Write the failing Gherkin feature file and BDD step definitions**

Write [tests/features/04_validation.feature](../../../tests/features/04_validation.feature):

```gherkin
Feature: Pre-Flight Health & PII Validator
  Scenario: Validating valid PII registration profile
    Given a GatedRegistrationProfile with email "user@example.com"
    When PreflightValidator validates the profile
    Then the validation result should be successful

  Scenario: Failing validation when disk space is below minimum threshold
    Given disk space is less than 1.0 GB free
    When PreflightValidator checks environment health
    Then the validation result should fail with disk space error
```

Write [tests/step_defs/test_04_validation.py](../../../tests/step_defs/test_04_validation.py) binding steps to [04_validation.feature](../../../tests/features/04_validation.feature).

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_04_validation.py`
Expected: FAIL with ModuleNotFoundError.

- [ ] **Step 3: Implement `PreflightValidator`**

Implement `PreflightValidator` in [src/notebooklm/services/validation.py](../../../src/notebookbridge/services/validation.py).

- [ ] **Step 4: Run verification tools to verify it passes**

Run: `uv run pytest tests/step_defs/test_04_validation.py`
Run: `uv run ty check`
Run: `uv run ruff check .`
Expected: All pass cleanly.

- [ ] **Step 5: Commit**

```bash
git add tests/features/04_validation.feature tests/step_defs/test_04_validation.py src/notebooklm/services/validation.py
git commit -m "feat(services): add PreflightValidator and BDD health check tests"
```

---

### Task 5: Ethical Crawling & Rate Throttling Policy ([src/notebooklm/services/policy.py](../../../src/notebookbridge/services/policy.py))

**Files:**
- Create: [tests/features/05_policy.feature](../../../tests/features/05_policy.feature)
- Create: [tests/step_defs/test_05_policy.py](../../../tests/step_defs/test_05_policy.py)
- Create: [src/notebooklm/services/policy.py](../../../src/notebookbridge/services/policy.py)

**Interfaces:**
- Produces: `EthicalCrawlingPolicy`

- [ ] **Step 1: Write the failing Gherkin feature file and BDD step definitions**

Write [tests/features/05_policy.feature](../../../tests/features/05_policy.feature):

```gherkin
Feature: Ethical Crawling & Rate Throttling Policy
  Scenario: Enforcing polite default crawl delay for web targets
    Given an EthicalCrawlingPolicy configured with default delay 2.0 seconds
    When querying the crawl delay for target URL "http://example.com"
    Then the delay returned should be at least 2.0 seconds
```

Write [tests/step_defs/test_05_policy.py](../../../tests/step_defs/test_05_policy.py) binding steps to [05_policy.feature](../../../tests/features/05_policy.feature).

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_05_policy.py`
Expected: FAIL with ModuleNotFoundError.

- [ ] **Step 3: Implement `EthicalCrawlingPolicy`**

Implement `EthicalCrawlingPolicy` in [src/notebooklm/services/policy.py](../../../src/notebookbridge/services/policy.py).

- [ ] **Step 4: Run verification tools to verify it passes**

Run: `uv run pytest tests/step_defs/test_05_policy.py`
Run: `uv run ty check`
Run: `uv run ruff check .`
Expected: All pass cleanly.

- [ ] **Step 5: Commit**

```bash
git add tests/features/05_policy.feature tests/step_defs/test_05_policy.py src/notebooklm/services/policy.py
git commit -m "feat(services): add EthicalCrawlingPolicy and BDD rate limit tests"
```

---

### Task 6: Atomic State Store JSON Repository ([src/notebooklm/adapters/json_state.py](../../../src/notebookbridge/adapters/json_state.py))

**Files:**
- Create: [tests/features/06_json_state.feature](../../../tests/features/06_json_state.feature)
- Create: [tests/step_defs/test_06_json_state.py](../../../tests/step_defs/test_06_json_state.py)
- Create: [src/notebooklm/adapters/json_state.py](../../../src/notebookbridge/adapters/json_state.py)

**Interfaces:**
- Consumes: `IngestionState`, `StateRepository` from `notebooklm.domain.state`
- Produces: `JsonStateRepository`

- [ ] **Step 1: Write the failing Gherkin feature file and BDD step definitions**

Write [tests/features/06_json_state.feature](../../../tests/features/06_json_state.feature):

```gherkin
Feature: Atomic State Store JSON Repository
  Scenario: Persisting IngestionState atomically to state.json
    Given a JsonStateRepository targeting a temporary state file
    When an IngestionState with entry "doc_100" is saved
    Then the state file should exist on disk
    And loading the repository should restore entry "doc_100"
```

Write [tests/step_defs/test_06_json_state.py](../../../tests/step_defs/test_06_json_state.py) binding steps to [06_json_state.feature](../../../tests/features/06_json_state.feature).

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_06_json_state.py`
Expected: FAIL with ModuleNotFoundError.

- [ ] **Step 3: Implement `JsonStateRepository`**

Implement `JsonStateRepository` in [src/notebooklm/adapters/json_state.py](../../../src/notebookbridge/adapters/json_state.py) using atomic temp file write and `os.replace`.

- [ ] **Step 4: Run verification tools to verify it passes**

Run: `uv run pytest tests/step_defs/test_06_json_state.py`
Run: `uv run ty check`
Run: `uv run ruff check .`
Expected: All pass cleanly.

- [ ] **Step 5: Commit**

```bash
git add tests/features/06_json_state.feature tests/step_defs/test_06_json_state.py src/notebooklm/adapters/json_state.py
git commit -m "feat(adapters): add JsonStateRepository with atomic writes and BDD persistence tests"
```

---

### Task 7: CLI Entrypoint Stubs & Suite Verification (`src/notebooklm/cli.py`)

**Files:**
- Create: [tests/features/07_cli.feature](../../../tests/features/07_cli.feature)
- Create: [tests/step_defs/test_07_cli.py](../../../tests/step_defs/test_07_cli.py)
- Create: `src/notebooklm/cli.py`
- Modify: [src/notebooklm/__init__.py](../../../src/notebooklm/__init__.py)

**Interfaces:**
- Consumes: `PreflightValidator`, `ConsolidationService`, `JsonStateRepository`
- Produces: `main(args: list[str] | None = None) -> int`

- [ ] **Step 1: Write the failing Gherkin feature file and BDD step definitions**

Write [tests/features/07_cli.feature](../../../tests/features/07_cli.feature):

```gherkin
Feature: NotebookLM CLI Dispatcher
  Scenario: Executing the CLI help command
    Given the CLI arguments ["--help"]
    When main() is executed
    Then the return exit code should be 0
```

Write [tests/step_defs/test_07_cli.py](../../../tests/step_defs/test_07_cli.py) binding steps to [07_cli.feature](../../../tests/features/07_cli.feature).

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_07_cli.py`
Expected: FAIL with ModuleNotFoundError.

- [ ] **Step 3: Implement CLI dispatcher in `src/notebooklm/cli.py`**

Implement `main()` in `src/notebooklm/cli.py` using `argparse`. Update [src/notebooklm/__init__.py](../../../src/notebooklm/__init__.py) to export `main`.

- [ ] **Step 4: Run full test suite and quality gates**

Run: `uv run pytest`
Run: `uv run ty check`
Run: `uv run ruff check .`
Run: `uv run ruff format --check .`
Expected: All Gherkin BDD tests pass with >= 80% coverage and zero linting/typing warnings.

- [ ] **Step 5: Commit**

```bash
git add tests/features/07_cli.feature tests/step_defs/test_07_cli.py src/notebooklm/cli.py src/notebooklm/__init__.py
git commit -m "feat(cli): add CLI dispatcher, BDD CLI tests, and complete Layer 0 integration"
```

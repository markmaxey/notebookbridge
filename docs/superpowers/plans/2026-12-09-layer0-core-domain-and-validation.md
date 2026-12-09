# Layer 0: Core Domain Models, Consolidation & Validation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build the Layer 0 foundational core domain models, state management, document consolidation service, pre-flight validator, ethical crawler policy, and atomic JSON state store for `notebooklm`.

**Architecture:** A clean Layered Domain-Driven Design (DDD) architecture in `src/notebooklm/` (`domain/`, `services/`, `adapters/`) where domain models are 100% pure standard library objects, services implement core domain operations, and infrastructure adapters manage persistence via atomic file writes.

**Tech Stack:** Python 3.11+, `uv`, `ty` (static type checking), `ruff` (linting & formatting), `pytest` / `pytest-cov` (>= 80% coverage).

**Spec:** `docs/superpowers/specs/2026-12-09-egm-comprehensive-module-architecture.md`

## Global Constraints

- Python version floor: `>= 3.11`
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
- Create: `src/notebooklm/domain/exceptions.py`
- Create: `src/notebooklm/domain/models.py`
- Create: `tests/test_domain_models.py`

**Interfaces:**
- Produces: `DomainError`, `ValidationError`, `ConsolidationError`, `StateError`, `ContentHash`, `ContextMetadata`, `GatedRegistrationProfile`, `SourceDocument`, `ConsolidatedSource`, `Notebook`

- [ ] **Step 1: Write the failing tests for domain models and value objects**

Write tests covering immutability of `ContentHash` and `GatedRegistrationProfile`, metadata properties, document word count estimation, and dataclass initialization in `tests/test_domain_models.py`.

```python
import pytest
from notebooklm.domain.models import ContentHash, GatedRegistrationProfile, SourceDocument, ConsolidatedSource, Notebook
from notebooklm.domain.exceptions import ValidationError

def test_content_hash_creation():
    ch = ContentHash.from_payload("hello world")
    assert len(ch.hash_value) == 64
    assert ch.hash_value == ContentHash.from_payload("hello world").hash_value

def test_gated_registration_profile_validation():
    profile = GatedRegistrationProfile(name="Mark Maxey", email="markmaxey@verizon.net")
    assert profile.email == "markmaxey@verizon.net"
    with pytest.raises(ValidationError):
        GatedRegistrationProfile(name="Invalid", email="not-an-email")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_domain_models.py`
Expected: FAIL with ModuleNotFoundError or AttributeError.

- [ ] **Step 3: Implement domain exceptions and core models**

Create `src/notebooklm/domain/exceptions.py` and `src/notebooklm/domain/models.py` with zero third-party dependencies (`dataclasses`, `typing`, `hashlib`, `re`, `datetime`).

- [ ] **Step 4: Run verification tools to verify it passes**

Run: `uv run pytest tests/test_domain_models.py`
Run: `uv run ty check`
Run: `uv run ruff check .`
Expected: All pass cleanly.

- [ ] **Step 5: Commit**

```bash
git add src/notebooklm/domain/exceptions.py src/notebooklm/domain/models.py tests/test_domain_models.py
git commit -m "feat(domain): add core models, value objects, and exception hierarchy"
```

---

### Task 2: Ingestion State Aggregate & Repository Protocol (`src/notebooklm/domain/state.py`)

**Files:**
- Create: `src/notebooklm/domain/state.py`
- Create: `tests/test_domain_state.py`

**Interfaces:**
- Consumes: `ContentHash` from `notebooklm.domain.models`
- Produces: `StateEntry`, `IngestionState`, `StateRepository` (typing.Protocol)

- [ ] **Step 1: Write the failing tests for IngestionState**

```python
from notebooklm.domain.models import ContentHash
from notebooklm.domain.state import IngestionState, StateEntry

def test_ingestion_state_tracking():
    state = IngestionState()
    ch = ContentHash.from_payload("test content")
    state.update_entry("doc_1", ch, "nlm_source_123")
    assert state.has_entry("doc_1")
    assert state.is_synced("doc_1", ch)
    assert not state.is_synced("doc_1", ContentHash.from_payload("modified"))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_domain_state.py`
Expected: FAIL with ModuleNotFoundError.

- [ ] **Step 3: Implement `IngestionState` dataclass and `StateRepository` protocol**

Create `src/notebooklm/domain/state.py` defining `StateEntry`, `IngestionState`, and `StateRepository(typing.Protocol)`.

- [ ] **Step 4: Run verification tools to verify it passes**

Run: `uv run pytest tests/test_domain_state.py`
Run: `uv run ty check`
Run: `uv run ruff check .`
Expected: All pass cleanly.

- [ ] **Step 5: Commit**

```bash
git add src/notebooklm/domain/state.py tests/test_domain_state.py
git commit -m "feat(domain): add IngestionState aggregate root and StateRepository protocol"
```

---

### Task 3: Consolidation Domain Service (`src/notebooklm/services/consolidation.py`)

**Files:**
- Create: `src/notebooklm/services/consolidation.py`
- Create: `tests/test_consolidation_service.py`

**Interfaces:**
- Consumes: `SourceDocument`, `ConsolidatedSource`, `ContentHash` from `notebooklm.domain.models`
- Produces: `ConsolidationService`

- [ ] **Step 1: Write the failing tests for ConsolidationService**

Test document bundling, word count estimation caps (max 500,000 words per bundle), metadata header injection, and composite SHA-256 hash generation.

```python
from notebooklm.domain.models import SourceDocument, ContextMetadata
from notebooklm.services.consolidation import ConsolidationService

def test_consolidation_service_bundling():
    doc1 = SourceDocument(source_id="d1", title="Doc 1", content="Hello world content", metadata=ContextMetadata(source_url="http://a.com"))
    doc2 = SourceDocument(source_id="d2", title="Doc 2", content="Second document content", metadata=ContextMetadata(source_url="http://b.com"))

    service = ConsolidationService(max_words=500000)
    bundles = service.consolidate([doc1, doc2], target_notebook="Bible")
    assert len(bundles) == 1
    assert bundles[0].notebook_id == "Bible"
    assert "Doc 1" in bundles[0].content
    assert "Doc 2" in bundles[0].content
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_consolidation_service.py`
Expected: FAIL with ModuleNotFoundError.

- [ ] **Step 3: Implement `ConsolidationService`**

Implement `ConsolidationService` in `src/notebooklm/services/consolidation.py` with configurable `max_words` limit (default 500,000).

- [ ] **Step 4: Run verification tools to verify it passes**

Run: `uv run pytest tests/test_consolidation_service.py`
Run: `uv run ty check`
Run: `uv run ruff check .`
Expected: All pass cleanly.

- [ ] **Step 5: Commit**

```bash
git add src/notebooklm/services/consolidation.py tests/test_consolidation_service.py
git commit -m "feat(services): add ConsolidationService for document bundling and composite hashing"
```

---

### Task 4: Pre-Flight Health & PII Validator (`src/notebooklm/services/validation.py`)

**Files:**
- Create: `src/notebooklm/services/validation.py`
- Create: `tests/test_validation_service.py`

**Interfaces:**
- Consumes: `GatedRegistrationProfile` from `notebooklm.domain.models`
- Produces: `ValidationResult`, `PreflightValidator`

- [ ] **Step 1: Write failing tests for PreflightValidator**

Test disk space checking, network probe, Playwright binary availability, and PII email format verification (`markmaxey@verizon.net`, `tammymaxey@verizon.net`).

```python
from notebooklm.domain.models import GatedRegistrationProfile
from notebooklm.services.validation import PreflightValidator, ValidationResult

def test_preflight_validator_pii_check():
    validator = PreflightValidator(min_disk_space_gb=1.0)
    profile = GatedRegistrationProfile(name="Mark Maxey", email="markmaxey@verizon.net")
    res = validator.validate_profile(profile)
    assert res.is_valid
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_validation_service.py`
Expected: FAIL with ModuleNotFoundError.

- [ ] **Step 3: Implement `PreflightValidator`**

Implement `PreflightValidator` in `src/notebooklm/services/validation.py` using `shutil.disk_usage` and standard socket probe.

- [ ] **Step 4: Run verification tools to verify it passes**

Run: `uv run pytest tests/test_validation_service.py`
Run: `uv run ty check`
Run: `uv run ruff check .`
Expected: All pass cleanly.

- [ ] **Step 5: Commit**

```bash
git add src/notebooklm/services/validation.py tests/test_validation_service.py
git commit -m "feat(services): add PreflightValidator for system readiness and PII validation"
```

---

### Task 5: Ethical Crawling & Rate Throttling Policy (`src/notebooklm/services/policy.py`)

**Files:**
- Create: `src/notebooklm/services/policy.py`
- Create: `tests/test_policy_service.py`

**Interfaces:**
- Produces: `EthicalCrawlingPolicy`

- [ ] **Step 1: Write failing tests for EthicalCrawlingPolicy**

Test `robots.txt` directive parsing, crawl delay extraction, and fallback default policy.

```python
from notebooklm.services.policy import EthicalCrawlingPolicy

def test_ethical_crawling_policy_delay():
    policy = EthicalCrawlingPolicy(user_agent="NotebookLMBot/1.0", default_delay_seconds=2.0)
    assert policy.get_crawl_delay("http://example.com") >= 2.0
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_policy_service.py`
Expected: FAIL with ModuleNotFoundError.

- [ ] **Step 3: Implement `EthicalCrawlingPolicy`**

Implement `EthicalCrawlingPolicy` in `src/notebooklm/services/policy.py` using `urllib.robotparser.RobotFileParser`.

- [ ] **Step 4: Run verification tools to verify it passes**

Run: `uv run pytest tests/test_policy_service.py`
Run: `uv run ty check`
Run: `uv run ruff check .`
Expected: All pass cleanly.

- [ ] **Step 5: Commit**

```bash
git add src/notebooklm/services/policy.py tests/test_policy_service.py
git commit -m "feat(services): add EthicalCrawlingPolicy for robots.txt parsing and rate throttling"
```

---

### Task 6: Atomic State Store JSON Repository (`src/notebooklm/adapters/json_state.py`)

**Files:**
- Create: `src/notebooklm/adapters/json_state.py`
- Create: `tests/test_json_state_repository.py`

**Interfaces:**
- Consumes: `IngestionState`, `StateRepository` from `notebooklm.domain.state`
- Produces: `JsonStateRepository`

- [ ] **Step 1: Write failing tests for JsonStateRepository**

Test loading non-existent state file (returns default empty state), loading valid state, saving state via atomic temp file rename (`state.json.tmp` -> `state.json`), and recovering from corrupted JSON files.

```python
from pathlib import Path
from notebooklm.domain.state import IngestionState
from notebooklm.adapters.json_state import JsonStateRepository

def test_atomic_json_state_persistence(tmp_path: Path):
    state_file = tmp_path / "state.json"
    repo = JsonStateRepository(state_file)

    state = repo.load()
    assert len(state.entries) == 0

    state.update_entry("source_1", ContentHash.from_payload("test"), "nlm_123")
    repo.save(state)

    assert state_file.exists()
    loaded_state = repo.load()
    assert loaded_state.has_entry("source_1")
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_json_state_repository.py`
Expected: FAIL with ModuleNotFoundError.

- [ ] **Step 3: Implement `JsonStateRepository`**

Implement `JsonStateRepository` in `src/notebooklm/adapters/json_state.py` using atomic `tempfile.NamedTemporaryFile` + `os.replace`.

- [ ] **Step 4: Run verification tools to verify it passes**

Run: `uv run pytest tests/test_json_state_repository.py`
Run: `uv run ty check`
Run: `uv run ruff check .`
Expected: All pass cleanly.

- [ ] **Step 5: Commit**

```bash
git add src/notebooklm/adapters/json_state.py tests/test_json_state_repository.py
git commit -m "feat(adapters): add JsonStateRepository with atomic temp file state saving"
```

---

### Task 7: CLI Entrypoint Stubs & Suite Verification (`src/notebooklm/cli.py`)

**Files:**
- Create: `src/notebooklm/cli.py`
- Modify: `src/notebooklm/__init__.py`
- Create: `tests/test_cli.py`

**Interfaces:**
- Consumes: `PreflightValidator`, `ConsolidationService`, `JsonStateRepository`
- Produces: `main(args: list[str] | None = None) -> int`

- [ ] **Step 1: Write failing CLI entrypoint tests**

Test `--help`, `test-health`, and `sync-state` subcommands.

```python
from notebooklm.cli import main

def test_cli_help(capsys):
    assert main(["--help"]) == 0
    captured = capsys.readouterr()
    assert "NotebookLM" in captured.out
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_cli.py`
Expected: FAIL with ModuleNotFoundError.

- [ ] **Step 3: Implement CLI dispatcher in `src/notebooklm/cli.py`**

Implement `main()` in `src/notebooklm/cli.py` using `argparse`. Update `src/notebooklm/__init__.py` to export `main`.

- [ ] **Step 4: Run full test suite and quality gates**

Run: `uv run pytest`
Run: `uv run ty check`
Run: `uv run ruff check .`
Run: `uv run ruff format --check .`
Expected: All tests pass with >= 80% coverage and zero linting/typing warnings.

- [ ] **Step 5: Commit**

```bash
git add src/notebooklm/cli.py src/notebooklm/__init__.py tests/test_cli.py
git commit -m "feat(cli): add main CLI dispatcher and complete Layer 0 integration"
```

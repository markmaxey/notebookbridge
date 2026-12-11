# EGM Design Spec: Layered DDD Module Architecture & Layer 0 Baseline

**Date:** 2026-12-09
**Status:** Draft / Under Review
**Author:** AI Architecture & Engineering Team

---

## 1. Intent & Context

The **NotebookLM Ingestion Software Factory** requires a clean, maintainable, and decoupled codebase to support reliable document extraction, content consolidation, state management, web scraping, and UI automation.

Following the **Elephant Goldfish Model (EGM)** framework and **ADR 0009 (WSJF Feature Prioritization Matrix)**, this spec establishes the initial module architecture for `src/notebooklm/` using a **Layered Domain-Driven Design (DDD)** structure. It focuses immediately on **Layer 0 (Foundational Core Domain Models, Consolidation & Validation Services, and State Storage)** as specified in the WSJF roadmap.

---

## 2. Goals, Non-Goals & Anti-Goals

### Goals
- **Explicit DDD Layering**: Enforce clear boundaries between `domain/` (pure business models & value objects), `services/` (domain operations & validation), and `adapters/` (infrastructure and state persistence).
- **Layer 0 Baseline Contracts**: Define concrete schemas and interfaces for:
  1. `ConsolidationService` & `JsonStateRepository` ([state.json](state.json) idempotency store).
  2. `PreflightValidator` (system readiness & PII format validation).
  3. `EthicalCrawlingPolicy` ([robots.txt](robots.txt) directives & polite rate throttling).
- **Toolchain & Quality Compliance**: Adhere strictly to modern Python standards (`uv`, `src/` layout, Python 3.11+, typing via `ty check`, `ruff` linting/formatting, and `pytest`).

### Non-Goals
- Implementation of Layer 1 Playwright UI automation adapters in this design spec (deferred to Layer 1 EGM design).
- Implementation of Layer 2 Multi-format parsers, Desktop GUI, Tesseract OCR, or IMAP adapters (deferred to Layer 2 specs).

### Anti-Goals
- Importing external runtime infrastructure dependencies (e.g., Playwright, PyTesseract, Tkinter/PyQt) inside `domain/` modules.
- Monolithic single-file package structures.
- Unpinned dependencies, legacy [setup.py](setup.py)/[requirements.txt](requirements.txt), or untyped interfaces.

---

## 3. Evaluated Approaches & Decision

During the brainstorming phase, three architectural layouts were evaluated:

1. **Option 1: Layered DDD Architecture (`domain/`, `services/`, `adapters/`) — SELECTED**
   - Pure domain models isolated from infrastructure. Highly testable, zero third-party dependencies in core models, perfect alignment with [GLOSSARY.md](GLOSSARY.md) concepts.
2. **Option 2: Feature-Sliced Package Structure (`consolidation/`, `validation/`, `crawling/`)**
   - High co-location per feature, but risks circular dependencies across shared domain entities (`SourceDocument`, `ContentHash`).
3. **Option 3: Flat Module Structure (`src/notebooklm/*.py`)**
   - Simple initially, but degrades rapidly as Layer 1–3 components are introduced.

**Decision:** Option 1 (Layered DDD Architecture) was selected by human partner approval.

---

## 4. Module Layout & Architecture

The `src/notebooklm/` directory will be structured as follows:

```
src/notebooklm/
├── __init__.py
├── py.typed
├── domain/
│   ├── __init__.py
│   ├── models.py      # Core entities & value objects (Notebook, SourceDocument, ConsolidatedSource, ContentHash, ContextMetadata, GatedRegistrationProfile)
│   └── state.py       # IngestionState aggregate root & StateRepository Protocol
├── services/
│   ├── __init__.py
│   ├── consolidation.py  # ConsolidationService (packaging documents into consolidated sources with SHA-256 hashing)
│   ├── validation.py     # PreflightValidator (disk space, network, Playwright binary, PII format validation)
│   └── policy.py         # EthicalCrawlingPolicy (robots.txt parser & rate limiter)
├── adapters/
│   ├── __init__.py
│   └── json_state.py     # JsonStateRepository (atomic state.json persistence and recovery)
└── cli.py             # Main CLI entry point dispatcher
```

---

## 5. Detailed Component Specifications (Layer 0)

### 5.1 Domain Layer (`src/notebooklm/domain/`)
- `ContentHash` (Value Object): Frozen dataclass wrapping SHA-256 hash string calculated from source document payload.
- `ContextMetadata` (Value Object): Metadata retaining source URI, title, author, creation date, breadcrumbs, and parent document hierarchy.
- `GatedRegistrationProfile` (Value Object): Configuration holding user credentials and contact information for gated downloads (primary: Mark Maxey `user@example.com`, secondary: Tammy Maxey `user2@example.com`).
- `SourceDocument` (Entity): Represents an extracted document item before consolidation. Contains `source_id`, `title`, `content`, `metadata`, `content_hash`.
- `ConsolidatedSource` (Entity / Aggregate): Represents a bundled Markdown document containing multiple `SourceDocument`s, enforcing word count caps (~500,000 words max) and tracking composite `content_hash`.
- `Notebook` (Aggregate Root): Represents a target NotebookLM workspace topic collection (`Bible`, `Kingdom Investing`, `Me`).
- `IngestionState` (Aggregate Root): Persisted record tracking mapped source IDs, payload hashes, NotebookLM source IDs, and last sync timestamps.
- `StateRepository` (Protocol/Interface): Abstract protocol for loading and saving `IngestionState`.

### 5.2 Service Layer (`src/notebooklm/services/`)
- `ConsolidationService`:
  - Groups `SourceDocument` items into `ConsolidatedSource` bundles without splitting individual document boundaries.
  - Generates consolidated Markdown formatting with clear header breaks and embedded metadata.
  - Computes composite SHA-256 hashes for idempotency checks.
- `PreflightValidator`:
  - Validates environmental conditions before run: sufficient disk space (>1GB free), network connectivity, presence of Playwright browser binaries, and valid email format for gated profiles.
- `EthicalCrawlingPolicy`:
  - Parses [robots.txt](robots.txt) for target hostnames.
  - Enforces `crawl_delay_seconds` throttling and polite User-Agent headers.

### 5.3 Adapter Layer (`src/notebooklm/adapters/`)
- `JsonStateRepository`:
  - Implements `StateRepository` protocol.
  - Reads/writes [state.json](state.json) atomically using temporary file rename to prevent corruption during unexpected process interruptions.
  - Performs schema validation and provides fallback default initialization if [state.json](state.json) is missing or corrupted.

---

## 6. Constraints & Quality Gates

All implementation code produced from this specification must satisfy the following automated verification requirements:

1. **Type Checking:** `uv run ty check` must pass with zero errors.
2. **Linting & Formatting:** `uv run ruff check .` and `uv run ruff format --check .` must pass cleanly.
3. **Test Coverage:** `uv run pytest` must achieve **>= 80% line and branch coverage** across `src/notebooklm/`.
4. **No Third-Party Domain Dependencies:** `src/notebooklm/domain/` must only import standard library modules (`dataclasses`, `typing`, `pathlib`, `enum`, `datetime`, `hashlib`).

---

## 7. What's Left to the Builder

- Internal helper function naming within `ConsolidationService` and `PreflightValidator`.
- Specific custom exception hierarchy in [src/notebooklm/domain/exceptions.py](src/notebookbridge/domain/exceptions.py) (e.g. `ConsolidationError`, `ValidationError`, `StateStoreError`).
- CLI argument definitions in [src/notebooklm/cli.py](src/notebooklm/cli.py) using standard `argparse`.

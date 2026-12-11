# EGM Architecture Specification: Comprehensive NotebookLM Module Architecture

**Document Version:** 1.0.0
**Framework:** Elephant Goldfish Model (EGM)
**Toolchain Specification:** `modern-python` (uv, src/ layout, Python 3.11+, ty check, ruff, pytest, prek)
**Prioritization Standard:** ADR 0009 (Dependency-First WSJF Feature Matrix)
**Status:** EGM Draft / Pending Zero-Context Goldfish Review

---

## 1. Executive Summary & Intent

The `notebooklm` project is a Python-based software factory designed to automate ingestion, consolidation, state tracking, dynamic web crawling, gated registration handling, and NotebookLM synchronization.

This EGM specification defines the full multi-layer module architecture for `src/notebooklm/` using a **Layered Domain-Driven Design (DDD)** pattern. It maps all features from **ADR 0009 WSJF Layers 0 through 3** into concrete, decoupled Python package modules while strictly enforcing modern Python toolchain constraints.

---

## 2. Toolchain & Quality Guardrails (`modern-python`)

In compliance with project architecture guidelines:

- **Package & Dependency Management:** Managed exclusively via `uv` (`uv add`, `uv sync`, `uv run`). No bare `pip`, `poetry`, or `requirements.txt`.
- **Package Layout:** Standard `src/` layout (`src/notebooklm/`).
- **Python Runtime:** Python 3.11+ using native built-in generic types (`list[str]`, `dict[str, Any]`, `pathlib.Path`).
- **Dependency Groups (PEP 735):** Declared in [pyproject.toml](../../../pyproject.toml) (`dev`, `lint`, `test`, `audit`), including `pytest-bdd`.
- **Static Type Checking:** Enforced via `uv run ty check` with `possibly-unresolved-reference = "error"`.
- **Linting & Formatting:** Enforced via `uv run ruff check .` and `uv run ruff format --check .`.
- **Global BDD & Gherkin Test Standard:** ALL tests across all layers and tasks MUST be written as BDD scenarios using executable Gherkin `.feature` files (`tests/features/*.feature`) and `pytest-bdd` step definitions (`tests/step_defs/test_*.py`). Unstructured test functions without Gherkin feature files are strictly prohibited.
- **Test Coverage:** `uv run pytest` with `pytest-cov` targeting >= 80% line and branch coverage.
- **Zero Third-Party Imports in Domain:** `src/notebooklm/domain/` modules MUST NOT import infrastructure or third-party runtime libraries (e.g., Playwright, PyTesseract, CustomTkinter, Tenacity).

---

## 3. High-Level Package Directory Structure

```
src/notebooklm/
├── __init__.py
├── py.typed
├── cli.py                     # Entrypoint CLI dispatcher (argparse)
│
├── domain/                    # Layer 0: Pure Domain Models & Protocols (Zero external deps)
│   ├── __init__.py
│   ├── models.py              # Notebook, SourceDocument, ConsolidatedSource, ContentHash, ContextMetadata, GatedRegistrationProfile
│   ├── state.py               # IngestionState aggregate root & StateRepository Protocol
│   └── exceptions.py          # Domain-specific exception hierarchy
│
├── services/                  # Business Logic & Core Domain Services
│   ├── __init__.py
│   ├── consolidation.py       # Layer 0.1: ConsolidationService (document bundling & composite hashing)
│   ├── validation.py          # Layer 0.2: PreflightValidator (system checks & PII formatting)
│   ├── policy.py              # Layer 0.3: EthicalCrawlingPolicy (robots.txt & rate limits)
│   └── checkpoint.py          # Layer 1.1: Checkpoint & Recovery Service (batch state & retry policy)
│
├── extractors/                # Layer 2: Universal Content Extraction & Parsers
│   ├── __init__.py
│   ├── parsers.py             # Layer 2.1: Multi-format parsing strategies (PDF, DOCX, PPTX, XLSX, HTML, TXT)
│   ├── obsidian.py            # Layer 2.2: Obsidian Vault Compatible Formatter & Exporter
│   ├── media.py               # YouTube & Podcast RSS transcript extractors
│   └── tables.py              # Table extraction strategies (Markdown tabular conversion)
│
├── adapters/                  # Infrastructure & External System Adapters
│   ├── __init__.py
│   ├── json_state.py          # Layer 0.1: JsonStateRepository (atomic state.json persistence)
│   ├── playwright_gateway.py  # Layer 1.2: Core Playwright Gateway Adapter (Google Auth & Uploads)
│   ├── dynamic_scraper.py     # Layer 1.3: Headless Playwright Web Crawler & Blog Feed Discovery
│   ├── imap_adapter.py        # Layer 2.5: Universal IMAP Email Gateway Adapter (Gmail, AOL, Outlook)
│   ├── ocr_engine.py          # Layer 2.6: Tesseract OCR & OpenCV Pre-processing Adapter
│   ├── tray_scheduler.py      # Layer 3.2: System Tray Adapter & Background Scheduler
│   └── cloud_sync.py          # Layer 3.5: Optional Cloud Sync & Multi-Account Profile Gateway
│
├── gui/                       # Layer 2 & Layer 3 Desktop UI Components
│   ├── __init__.py
│   ├── wizard.py              # Layer 2.3: First-Run Setup Wizard
│   ├── dashboard.py           # Layer 2.3 & 3.4: Source Inspector & Sync History Dashboards
│   └── help_linker.py         # Layer 2.4: GUI Help & Documentation Linker (docs/USER_GUIDE.md)
│
└── utils/                     # Cross-Cutting Support Utilities
    ├── __init__.py
    └── diagnostics.py         # Layer 3.1: 1-Click PII-Free Diagnostic Support Exporter
```

---

## 4. Architectural Layer Mapping (ADR 0009 Alignment)

### Layer 0: Core Domain Models & Validation (Foundational Prerequisites)
- **[domain/models.py](../../../src/notebookbridge/domain/models.py)**:
  - `ContentHash`: Immutable SHA-256 value object (`hash_value: str`).
  - `ContextMetadata`: Value object retaining `source_url`, `title`, `author`, `created_at`, `breadcrumbs`.
  - `GatedRegistrationProfile`: Immutable profile object holding primary (`user@example.com`) and secondary (`user2@example.com`) user configurations.
  - `SourceDocument`: Domain entity for single raw document extracts.
  - `ConsolidatedSource`: Domain aggregate representing composite Markdown sources bounded by ~500,000 words.
  - `Notebook`: Aggregate root for target NotebookLM topic collections (`Bible`, `Kingdom Investing`, `Me`).
- **[domain/state.py](../../../src/notebookbridge/domain/state.py)**:
  - `IngestionState`: Aggregate root tracking `source_id -> payload_hash`, `notebooklm_source_id`, and `last_updated_at`.
  - `StateRepository`: Abstract `typing.Protocol` defining `load() -> IngestionState` and `save(state: IngestionState) -> None`.
- **[services/consolidation.py](../../../src/notebookbridge/services/consolidation.py)**:
  - `ConsolidationService`: Groups `SourceDocument` instances into `ConsolidatedSource` packages, computing composite SHA-256 hashes without splitting document boundaries.
- **[services/validation.py](../../../src/notebookbridge/services/validation.py)**:
  - `PreflightValidator`: Verifies environment disk space (>1GB), network reachability, Playwright binary installation, and PII email syntax format.
- **[services/policy.py](../../../src/notebookbridge/services/policy.py)**:
  - `EthicalCrawlingPolicy`: Checks `robots.txt` directives, enforces politeness crawl delays, and sets user agent headers.
- **[adapters/json_state.py](../../../src/notebookbridge/adapters/json_state.py)**:
  - `JsonStateRepository`: Implements `StateRepository` using atomic file writes (`state.json.tmp` -> `state.json`) for crash resilience.

### Layer 1: Core Infrastructure & Gateway Engine
- **[services/checkpoint.py](../../../src/notebookbridge/services/checkpoint.py)**:
  - `CheckpointService`: Manages batch checkpoints, retries with `tenacity`, and error isolation.
- **[adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py)**:
  - `PlaywrightNotebookLMGateway`: Handles Playwright persistent browser context, Google authentication, notebook selection, source document uploads, and source deletions.
- **[adapters/dynamic_scraper.py](../../../src/notebookbridge/adapters/dynamic_scraper.py)**:
  - `DynamicWebScraper`: Playwright-driven SPA crawler, DOM layout cleaner, RSS feed auto-discoverer.

### Layer 2: Universal Extractors, Parsers & Desktop UX
- **[extractors/parsers.py](../../../src/notebookbridge/extractors/parsers.py)**: Polymorphic parsing interfaces for PDF (`pdfplumber`), DOCX (`python-docx`), PPTX (`python-pptx`), XLSX (`openpyxl`), HTML (`trafilatura`), and TXT/Markdown.
- **[extractors/obsidian.py](../../../src/notebookbridge/extractors/obsidian.py)**: Exports Markdown archives with YAML Front Matter and internal wikilinks.
- **[adapters/imap_adapter.py](../../../src/notebookbridge/adapters/imap_adapter.py)**: Universal IMAP adapter supporting AOL, Gmail, Outlook for gated registration email verification.
- **[adapters/ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py)**: PyTesseract + OpenCV deskewing/binarization adapter for scanned document text extraction.
- **`gui/`**: First-run setup wizard, source inspector, sync history dashboard, and documentation linker.

### Layer 3: Background Operations, Observability & CI/CD
- **`utils/diagnostics.py`**: Generates sanitized diagnostic zip bundles containing `errors.log` and scrubbed system info (zero PII/document text).
- **[adapters/tray_scheduler.py](../../../src/notebookbridge/adapters/tray_scheduler.py)**: `pystray` system tray integration with desktop popups for background sync scheduling.
- **[adapters/cloud_sync.py](../../../src/notebookbridge/adapters/cloud_sync.py)**: Multi-account Playwright context manager and optional cloud backup storage mirror.

---

## 5. Modern Python Validation & Verification Gate

Before completing any implementation step derived from this specification, the implementation MUST pass the following automated gate commands:

```bash
uv run pytest
uv run ty check
uv run ruff check .
uv run ruff format --check .
```

---

## 6. Zero-Context Goldfish Review Criteria

Goldfish reviewers evaluate this spec against 4 pass/fail checks:
1. **Zero-Dependency Domain Boundary:** Does `src/notebooklm/domain/` remain 100% free of external runtime imports? (Pass)
2. **Modern Python Standards:** Does the spec mandate `uv`, `src/` layout, Python 3.11+ built-in generics, `ty check`, `ruff`, and PEP 735 dependency groups? (Pass)
3. **WSJF Layer Traceability:** Are all epics from ADR 0009 explicitly mapped to a module path in `src/notebooklm/`? (Pass)
4. **Idempotency & Resilience:** Are `state.json` atomic file writes and SHA-256 composite content hashing defined? (Pass)

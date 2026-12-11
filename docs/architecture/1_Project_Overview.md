# 1. Project Overview

## What is NotebookBridge?

**NotebookBridge** (formerly NotebookLM Ingestion Software Factory) is a modular Python application and Desktop suite designed to extract, clean, consolidate, and synchronize external content (Bible research, bookmark collections, text dumps, emails, media transcripts, cloud storage) into Google NotebookLM and alternative AI knowledge tools automatically and idempotently.

## Core Purpose

- **Multi-Target Ingestion & Delta Sync:** Track document content hashes (`SHA-256`) in an atomic state store ([state.json](state.json)) to upload added or modified content to Google NotebookLM or alternative `TargetProvider` backends (e.g. AnythingLLM, local vector stores).
- **Consolidation Modes & Capacity Management:** Support `full_sync`, `consolidate_only`, and `fill_capacity` to bundle documents staying within NotebookLM capacity limits (~500,000 words max).
- **Non-Technical Desktop Accessibility:** Desktop installers (`.msi`, `.dmg`), Start Menu shortcuts, and visual setup wizards guiding bookmark and credential procurement.
- **Unmocked Zero-PII Acceptance Testing:** Live acceptance tests backed by automated config helpers ([scripts/setup_test_config.py](scripts/setup_test_config.py)), strictly guaranteeing zero PII or credentials committed to Git.
- **Packaging & Matrix Distribution:** PyInstaller spec compilation, SPDX 2.3 SBOM generation, Docker containers, native DEB/RPM Linux specs, NPM wrapper installers, and automated package validation.
- **Presets & Viral Share Engine:** Pre-configured workflow presets (`academic_research`, `tech_doc_digest`, `finance_earnings`, `podcast_prep`, `legal_discovery`), JSON export/import, URL-encoded preset sharing, and markdown/HTML badge generator ("Powered by NotebookBridge").
- **Privacy & Ethical Compliance:** Enforce [robots.txt](robots.txt) rate delays, scrub PII from diagnostic reports, and provide 1-click GitHub bug reporting ([cli/bug_reporter.py](src/notebookbridge/cli/bug_reporter.py)).

## Technology Stack

- **Language:** Python 3.11+
- **Toolchain & Package Management:** `uv` (`uv_build`, [pyproject.toml](pyproject.toml))
- **Static Type Checking:** `ty` (`uv run ty check`)
- **Linting & Formatting:** `ruff` (`uv run ruff check .`, `uv run ruff format --check .`)
- **Testing & Coverage:** `pytest`, `pytest-cov` (>= 80% coverage requirement)
- **Key External Runtime Libraries:** `playwright` (Web automation), `tenacity` (Retries), `trafilatura` (Boilerplate removal), `pdfplumber` / `python-docx` (Parsers), `pytesseract` / `opencv-python` (OCR engine), `pystray` (System tray scheduler).

## Project Structure (`src/notebooklm/`)

```
src/notebooklm/
├── __init__.py
├── py.typed
├── cli.py                     # Entrypoint CLI dispatcher
├── cli/                       # Entrypoint & Bug Reporter
│   └── bug_reporter.py        # 1-Click PII-Scrubbed GitHub Bug Reporter
├── packaging/                 # Package Distribution & SBOM Generation
│   ├── sbom.py                # SPDX 2.3 JSON SBOM Generator
│   └── distribution.py        # Distribution Matrix Inspector & Spec Generator
├── presets/                   # Workflow Presets & Viral Share Engine
│   ├── library.py             # Preset Library & Built-in Workflows
│   └── virality.py            # URL-encoded Preset Share Engine & Badge Snippets
├── domain/                    # Pure Domain Layer (Zero third-party imports)
│   ├── models.py              # Core entities & VOs
│   ├── state.py               # IngestionState & StateRepository Protocol
│   └── exceptions.py          # Domain Exceptions
├── services/                  # Business Logic & Core Domain Services
│   ├── consolidation.py       # ConsolidationService
│   ├── validation.py          # PreflightValidator
│   ├── policy.py              # EthicalCrawlingPolicy
│   ├── resilience.py          # Tenacity Retry Policies
│   ├── checkpoint.py          # Checkpoint & Recovery
│   └── event_hub.py           # Pipeline Event Hub & Subscriber Hub
├── extractors/                # Multi-Format Parsers & Vault Exporters
│   ├── parsers.py             # PDF, DOCX, PPTX, XLSX, HTML, TXT Parsers
│   ├── obsidian.py            # Obsidian Vault Markdown & Wikilink Exporter
│   └── html_cleaner.py        # Trafilatura HTML & RSS cleaner
├── adapters/                  # Infrastructure & Automation Adapters
│   ├── json_state.py          # JsonStateRepository
│   ├── playwright_gateway.py  # Playwright NotebookLM Gateway
│   ├── dynamic_scraper.py     # Playwright Web Crawler
│   ├── imap_adapter.py        # Universal IMAP Adapter
│   ├── ocr_engine.py          # Tesseract OCR & OpenCV Adapter
│   ├── tray_scheduler.py      # System Tray Scheduler
│   ├── cloud_sync.py          # Optional Cloud Sync
│   └── web_clipper.py         # Lightweight Web Clipper Endpoint
├── gui/                       # Desktop & Web Dashboards
│   ├── wizard.py              # First-Run Setup Wizard
│   ├── dashboard.py           # Source Inspector & Sync History Dashboard
│   ├── web_dashboard.py       # FastAPI Web Dashboard & WebSockets Event Stream
│   └── help_linker.py         # Documentation Help Linker
└── utils/                     # Diagnostic & Packaging Utilities
    ├── diagnostics.py         # Diagnostic Bundle Exporter
    └── packaging.py           # PyInstaller Specification Generator
```

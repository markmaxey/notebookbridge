# 1. Project Overview

## What is NotebookLM Ingestion Software Factory?

The **NotebookLM Ingestion Software Factory** (`notebooklm`) is a modular Python package designed to extract, clean, consolidate, and synchronize external content (Bible research, bookmark collections, text dumps, emails, media transcripts) into Google NotebookLM workspaces automatically and idempotently.

## Core Purpose

- **Idempotent Ingestion & Delta Sync:** Track document content hashes (`SHA-256`) in an atomic state store (`state.json`) to upload only added or modified content.
- **Source Consolidation:** Bundle individual documents into composite Markdown files staying within NotebookLM per-source word limits (~500,000 words max).
- **Zero-Touch Automation:** Handle Google authentication, dynamic web crawling, gated site registration, and IMAP email verification.
- **Privacy & Ethical Compliance:** Enforce `robots.txt` rate delays and sanitize PII from diagnostic reports (`markmaxey@verizon.net`, `tammymaxey@verizon.net`).

## Technology Stack

- **Language:** Python 3.11+
- **Toolchain & Package Management:** `uv` (`uv_build`, `pyproject.toml`)
- **Static Type Checking:** `ty` (`uv run ty check`)
- **Linting & Formatting:** `ruff` (`uv run ruff check .`, `uv run ruff format --check .`)
- **Testing & Coverage:** `pytest`, `pytest-cov` (>= 80% coverage requirement)
- **Key External Runtime Libraries:** `playwright` (Web automation), `tenacity` (Retries), `trafilatura` (Boilerplate removal), `pdfplumber` / `python-docx` (Parsers), `pytesseract` / `opencv-python` (OCR engine), `pystray` (System tray scheduler).

## Project Structure (`src/notebooklm/`)

```
src/notebooklm/
├── __init__.py
├── py.typed
├── cli.py                     # Entrypoint CLI dispatcher [Planned - Stage 1]
├── domain/                    # Pure Domain Layer (Zero third-party imports)
│   ├── models.py              # Core entities & VOs [Planned - Stage 1]
│   ├── state.py               # IngestionState & StateRepository Protocol [Planned - Stage 1]
│   └── exceptions.py          # Domain Exceptions [Planned - Stage 1]
├── services/                  # Business Logic & Core Domain Services
│   ├── consolidation.py       # ConsolidationService [Planned - Stage 1]
│   ├── validation.py          # PreflightValidator [Planned - Stage 1]
│   ├── policy.py              # EthicalCrawlingPolicy [Planned - Stage 1]
│   └── checkpoint.py          # Checkpoint & Recovery [Planned - Stage 1]
├── extractors/                # Multi-Format Parsers & Vault Exporters [Planned - Stage 1]
├── adapters/                  # Infrastructure & Automation Adapters
│   ├── json_state.py          # JsonStateRepository [Planned - Stage 1]
│   ├── playwright_gateway.py  # Playwright NotebookLM Gateway [Planned - Stage 1]
│   ├── dynamic_scraper.py     # Playwright Web Crawler [Planned - Stage 1]
│   ├── imap_adapter.py        # Universal IMAP Adapter [Planned - Stage 1]
│   ├── ocr_engine.py          # Tesseract OCR & OpenCV Adapter [Planned - Stage 1]
│   ├── tray_scheduler.py      # System Tray Scheduler [Planned - Stage 1]
│   └── cloud_sync.py          # Optional Cloud Sync [Planned - Stage 1]
├── gui/                       # Desktop GUI Wizard & Dashboards [Planned - Stage 1]
└── utils/                     # Diagnostic Bundle Exporter [Planned - Stage 1]
```

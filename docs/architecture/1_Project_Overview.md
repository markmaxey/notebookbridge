# 1. Project Overview

## What is NotebookLM Ingestion Software Factory?

The **NotebookLM Ingestion Software Factory** (`notebooklm`) is a modular Python package designed to extract, clean, consolidate, and synchronize external content (Bible research, bookmark collections, text dumps, emails, media transcripts) into Google NotebookLM workspaces automatically and idempotently.

## Core Purpose

- **Idempotent Ingestion & Delta Sync:** Track document content hashes (`SHA-256`) in an atomic state store (`state.json`) to upload only added or modified content.
- **Source Consolidation:** Bundle individual documents into composite Markdown files staying within NotebookLM per-source word limits (~500,000 words max).
- **Zero-Touch Automation:** Handle Google authentication, dynamic web crawling, gated site registration, and IMAP email verification.
- **Privacy & Ethical Compliance:** Enforce `robots.txt` rate delays and sanitize PII from diagnostic reports (`user@example.com`, `user2@example.com`).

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
├── cli.py                     # Entrypoint CLI dispatcher
├── domain/                    # Pure Domain Layer (Zero third-party imports)
│   ├── models.py              # Core entities & VOs
│   ├── state.py               # IngestionState & StateRepository Protocol
│   ├── vector.py              # DocumentChunk, VectorEmbedding, SearchResult & VectorStoreProtocol
│   └── exceptions.py          # Domain Exceptions
├── services/                  # Business Logic & Core Domain Services
│   ├── consolidation.py       # ConsolidationService
│   ├── validation.py          # PreflightValidator
│   ├── policy.py              # EthicalCrawlingPolicy
│   ├── resilience.py          # Tenacity Retry Policies
│   ├── checkpoint.py          # Checkpoint & Recovery
│   ├── vector_search.py       # VectorSearchEngine (Semantic Search)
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
│   ├── web_clipper.py         # Lightweight Web Clipper Endpoint
│   └── vector_store.py        # InMemoryVectorStore (Cosine Similarity & Metadata Filter)
├── gui/                       # Desktop & Web Dashboards
│   ├── wizard.py              # First-Run Setup Wizard
│   ├── dashboard.py           # Source Inspector & Sync History Dashboard
│   ├── web_dashboard.py       # FastAPI Web Dashboard & WebSockets Event Stream
│   └── help_linker.py         # Documentation Help Linker
└── utils/                     # Diagnostic & Packaging Utilities
    ├── diagnostics.py         # Diagnostic Bundle Exporter
    └── packaging.py           # PyInstaller Specification Generator
```

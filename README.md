# NotebookLM Ingestion Software Factory

[![Release](https://img.shields.io/badge/version-1.0.0-blue.svg)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Build Status](https://img.shields.io/github/actions/workflow/status/markmaxey/notebooklm-ingest/ci-cd.yml)](https://github.com/markmaxey/notebooklm-ingest/actions)

An automated, fault-tolerant, idempotent software factory for populating Google NotebookLM notebooks from local directories, browser bookmark HTML files, dynamic JavaScript web pages, universal IMAP emails (Gmail, AOL, Outlook, Yahoo), YouTube/Podcast transcripts, and multi-format documents (PDF, DOCX, PPTX, XLSX, HTML, images).

---

## ⚡ Key Features (v1.0.0)

- **$0.00 Gemini Token Cost**: Runs via local Playwright web automation on your machine—incurs zero token fees on your Google account.
- **Universal Input Extraction**:
  - Local directory trees scanned recursively for documents (PDF, DOCX, PPTX, XLSX, HTML, TXT, MD).
  - Chrome / Firefox browser bookmark export HTML files.
  - Dynamic JavaScript web pages with RSS/Atom blog feed auto-detection.
  - Universal IMAP email servers (Gmail, AOL, Outlook, Yahoo) for sent emails and gated site confirmation link handling.
  - YouTube audio closed-captions and podcast RSS feed transcripts.
- **High-Fidelity Tesseract OCR Engine**: Extracts text from scanned documents and images using `pytesseract` (`tessdata_best`) with OpenCV grayscale, adaptive thresholding, and deskew pre-processing.
- **Smart Boilerplate Cleaner**: Strips cookie consent notices, sidebars, headers, footers, and advertising boilerplate via `trafilatura` and BeautifulSoup4.
- **Fault-Tolerant & Idempotent**: Atomic state checkpoints (`state.json`), exponential backoff retries (`tenacity`), circuit breakers, and an isolated `errors.log` quarantine ensure crashed runs resume cleanly.
- **Obsidian & Logseq Vault Vault Export**: Generates structured, local Markdown archives (`~/NotebookLM_Archives/`) formatted with YAML front matter, sanitized filenames, and Obsidian `[[wikilinks]]`.
- **100% PII Safe & Local-First**: Personal details remain local on your device; example templates (`examples/`) use placeholders (`YOUR_NAME`, `YOUR_EMAIL`), and support diagnostic logs are automatically scrubbed.
- **Cross-Platform Executables**: Standalone binaries for Windows (`.exe`), macOS (`.dmg`), and Linux built via PyInstaller and CI/CD pipelines.

---

## 🏗️ Architecture Overview

The system is structured as a layered, modular architecture:

```
                  ┌─────────────────────────────────────┐
                  │    Desktop GUI  /  CLI Entrypoint   │
                  └──────────────────┬──────────────────┘
                                     │
         ┌───────────────────────────┼───────────────────────────┐
         ▼                           ▼                           ▼
┌──────────────────┐       ┌──────────────────┐       ┌──────────────────┐
│ Services & Rules │       │ Extractor Suite  │       │ System Adapters  │
│  - Consolidation │       │  - Document Parse│       │  - Playwright    │
│  - Policy Engine │       │  - HTML Cleaner  │       │  - OCR (OpenCV)  │
│  - Resilience    │       │  - Tables/Media  │       │  - IMAP Email    │
│  - Validation    │       │  - Obsidian Expt │       │  - Web Clipper   │
└────────┬─────────┘       └────────┬─────────┘       └────────┬─────────┘
         │                          │                          │
         └──────────────────────────┼──────────────────────────┘
                                    ▼
                  ┌─────────────────────────────────────┐
                  │  Core Domain & State (state.json)   │
                  └─────────────────────────────────────┘
```

Detailed architectural documentation, C4 diagrams, and 4+1 View Models are located under [`docs/architecture/`](docs/architecture/).

---

## 📖 Documentation Quick Links

- [User Guide & Setup Manual](docs/USER_GUIDE.md)
- [Changelog (v1.0.0)](CHANGELOG.md)
- [Domain Glossary & Concepts](GLOSSARY.md)
- [C4 & 4+1 Architectural Views](docs/architecture/)
- [Architectural Decision Records (ADRs)](docs/adr/)

---

## 📦 Installation & Setup

### Standalone Executables (Non-Technical Users)
Download the latest v1.0.0 executable for your OS from [GitHub Releases](https://github.com/markmaxey/notebooklm-ingest/releases):
- **Windows**: `notebooklm-ingest-windows-x64.exe`
- **macOS**: `notebooklm-ingest-macos.dmg`
- **Linux**: `notebooklm-ingest-linux-x64`

### Source Installation (`uv` Package Manager)

For developers building from source, this project uses [`uv`](https://github.com/astral-sh/uv) for fast, reproducible dependency management:

```bash
# Clone repository
git clone https://github.com/markmaxey/notebooklm-ingest.git
cd notebooklm-ingest

# Sync all dependency groups (dev, test, lint, audit)
uv sync --all-groups

# Install Playwright browser engines
uv run playwright install

# Run verification suite
uv run pytest
uv run ty check
uv run ruff check .
```

---

## 🖥️ Desktop GUI User Guide

Launch the Desktop GUI via CLI or double-clicking the standalone executable:

```bash
uv run notebooklm wizard
```

### Key GUI Features:
1. **Interactive Setup Wizard**: Step-by-step creation of your local `config.json` configuration profile with PII safety warnings.
2. **Pre-Flight System Check**: One-click verification of network reachability, Playwright browser readiness, Tesseract OCR binaries, IMAP credentials, and available storage space.
3. **Source Inspector**: Live preview of scanned text documents, word counts, token estimation, and header metadata prior to synchronization.
4. **System Tray Integration**: Run background synchronization jobs minimized to your operating system taskbar/menu bar.
5. **Support Bundle Exporter**: One-click generation of sanitized diagnostic archives (`diagnostics.zip`).

---

## 💻 Command-Line Interface (CLI) Usage

The `notebooklm` CLI provides comprehensive automation capabilities:

### Ingestion Pipelines
```bash
# Execute full ingestion sync
uv run notebooklm sync --config config.json --notebook research_vault

# Dry-run inspection (parses and cleans sources without writing to state/uploading)
uv run notebooklm sync --config config.json --dry-run
```

### Component Testing & Diagnostics
```bash
# Test Playwright browser automation and NotebookLM auth
uv run notebooklm test auth

# Test gated registration forms and IMAP email verification
uv run notebooklm test gated --url "https://example.com/whitepaper"

# Test IMAP email provider connection (gmail, aol, outlook, yahoo)
uv run notebooklm test imap --provider gmail

# Export anonymized support bundle
uv run notebooklm export-diagnostics --output diagnostics.zip
```

---

## 🚀 Production Deployment & Workflows

### Scheduled Background Sync
Integrate with system schedulers (Cron, Windows Task Scheduler, or System Tray mode):
```bash
# Cron entry for daily background ingestion at 02:00 AM
0 2 * * * cd /path/to/notebooklm-ingest && uv run notebooklm sync --config config.json >> ~/ingest.log 2>&1
```

### Knowledge Vault Integration
All processed files are exported to `~/NotebookLM_Archives/` in clean Markdown format with YAML front matter. Open `~/NotebookLM_Archives/` directly in **Obsidian** or **Logseq** as a local vault to browse wikilinked source documents.

---

## 🛠️ Support & Troubleshooting

If you encounter issues:
1. Run `uv run notebooklm export-diagnostics` (or click **Generate Support Bundle** in the GUI).
2. Attach the generated PII-scrubbed `diagnostics.zip` when opening an issue on [GitHub Issues](https://github.com/markmaxey/notebooklm-ingest/issues).

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).

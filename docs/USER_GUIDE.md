# NotebookBridge: Universal Knowledge Ingestion Software Factory — User Guide & Setup Manual (v3.3.0)

Welcome to the **NotebookBridge: Universal Knowledge Ingestion Software Factory** (v3.3.0). This manual provides end-to-end instructions for installing, configuring, operating, and automating production ingestion pipelines for Google NotebookLM, AnythingLLM, Local RAG vector stores, and custom target providers.

---

## 📋 Table of Contents
1. [Overview & Key Features](#-overview--key-features)
2. [Architecture Overview & Component Boundaries](#-architecture-overview--component-boundaries)
3. [Installation Guide](#-installation-guide)
   - [Windows Standalone Executable](#windows-standalone-executable)
   - [macOS Standalone Binary / DMG](#macos-standalone-binary--dmg)
   - [Linux Standalone Binary](#linux-standalone-binary)
   - [Python Source Installation (uv)](#python-source-installation-uv)
4. [First-Run Setup Wizard & Configuration](#-first-run-setup-wizard--configuration)
   - [Configuring Profiles & PII Safety](#configuring-profiles--pii-safety)
   - [Connecting Email Providers (Gmail, AOL, Outlook, Yahoo)](#connecting-email-providers)
   - [Configuring Input Sources](#configuring-input-sources)
5. [Desktop GUI User Guide](#-desktop-gui-user-guide)
   - [Pre-Flight System Check](#pre-flight-system-check)
   - [Source Inspector & Token Estimator](#source-inspector--token-estimator)
   - [System Tray Scheduler](#system-tray-scheduler)
6. [Command-Line Interface (CLI) Guide](#-command-line-interface-cli-guide)
   - [Full Ingestion Sync](#full-ingestion-sync)
   - [Dry-Run Inspection](#dry-run-inspection)
   - [Diagnostic & Subsystem Testing](#diagnostic--subsystem-testing)
7. [Production Deployment & Scheduling](#-production-deployment--scheduling)
   - [Cron & Task Scheduler Integration](#cron--task-scheduler-integration)
   - [Multi-Notebook Pipelines](#multi-notebook-pipelines)
8. [Obsidian & Logseq Vault Export](#-obsidian--logseq-vault-export)
9. [Security, Privacy & Legal Compliance](#-security-privacy--legal-compliance)
10. [Troubleshooting & Support Bundle Exporter](#-troubleshooting--support-bundle-exporter)

---

## 🚀 Overview & Key Features

The NotebookLM Ingestion Software Factory is an automated, fault-tolerant, idempotent pipeline for populating Google NotebookLM notebooks from diverse input sources.

### Core v3.3.0 Capabilities:
- **$0.00 Gemini Token Cost**: Uses local Playwright browser automation on your desktop—no API token costs on your Google account.
- **Universal Input Extractors**:
  - **Local Directory Trees**: Recursively parses PDF, DOCX, PPTX, XLSX, HTML, TXT, and MD files.
  - **Browser Bookmarks**: Ingests Chrome and Firefox `bookmarks.html` exports.
  - **Dynamic Web Scraper**: Renders JavaScript/CSS pages via Playwright and auto-detects RSS/Atom blog feeds.
  - **Universal IMAP Email**: Connects to Gmail, AOL, Outlook, and Yahoo for Sent emails and automated gated registration links.
  - **Media Transcripts**: Extracts YouTube closed-caption transcripts and RSS podcast show notes/transcripts.
- **Tesseract OCR + OpenCV Engine**: High-fidelity text extraction from images and embedded document figures using `pytesseract` (`tessdata_best`) with grayscale, adaptive thresholding, and deskew pre-processing.
- **Boilerplate Reduction**: Strips cookie banners, sidebars, headers, footers, and ads using `trafilatura` and `beautifulsoup4`.
- **Fault-Tolerant Checkpoints**: Saves atomic progress states (`state.json`) and retries failed web requests using exponential backoff (`tenacity`) and circuit breakers.
- **Obsidian & Logseq Compatible**: Formats output Markdown files with YAML front matter, sanitized filenames, and Obsidian `[[wikilinks]]`.

---

## 🏗️ Architecture Overview & Component Boundaries

The software factory follows a clean modular architecture:

1. **Core Domain Layer (`notebooklm.domain`)**:
   - Entities (`SourceDocument`, `ConsolidatedSource`, `IngestionConfig`, `IMAPConfig`, `GatedAuthConfig`, `SourceType`).
   - State Manager (`state.json`) for atomic progress checkpoints and crash recovery.
   - Domain Exception hierarchy (`NotebookLMError`, `OCREngineUnavailableError`, etc.).
2. **Extractor Suite (`notebooklm.extractors`)**:
   - Document Parsers ([parsers.py](../src/notebookbridge/extractors/parsers.py)), Boilerplate Cleaner ([html_cleaner.py](../src/notebookbridge/extractors/html_cleaner.py)), Table Extractor ([tables.py](../src/notebookbridge/extractors/tables.py)), Media Transcripts ([media.py](../src/notebookbridge/extractors/media.py)), and Obsidian Exporter ([obsidian.py](../src/notebookbridge/extractors/obsidian.py)).
3. **Adapters & System Services (`notebooklm.adapters`, `notebooklm.services`)**:
   - Playwright Web Gateway, OCR Engine, IMAP Email Adapter, Web Clipper HTTP Server, Consolidation Service, Policy Engine (`robots.txt`, crawl delays, PII scrubbing), and Resilience retries.
4. **Presentation & Interface (`notebooklm.gui`, `notebooklm.cli`)**:
   - Desktop GUI Dashboard, First-Run Setup Wizard, System Tray Scheduler, and CLI subcommands.

Detailed C4 diagrams and 4+1 View Models are maintained in `docs/architecture/`.

---

## 📦 Installation Guide

### Windows Standalone Executable
1. Download `notebooklm-ingest-windows-x64.exe` from [GitHub Releases](https://github.com/markmaxey/notebooklm-ingest/releases).
2. Double-click `notebooklm-ingest-windows-x64.exe` to launch the Desktop GUI.
   *(All runtime dependencies, Playwright drivers, and OCR engines are pre-bundled).*

### macOS Standalone Binary / DMG
1. Download `notebooklm-ingest-macos.dmg` from [GitHub Releases](https://github.com/markmaxey/notebooklm-ingest/releases).
2. Open the DMG image and drag `NotebookLM Ingest` to your `Applications` folder.

### Linux Standalone Binary
1. Download `notebooklm-ingest-linux-x64` from [GitHub Releases](https://github.com/markmaxey/notebooklm-ingest/releases).
2. Mark executable and run:
   ```bash
   chmod +x notebooklm-ingest-linux-x64
   ./notebooklm-ingest-linux-x64
   ```

### Python Source Installation (uv)
For developers running from source, install dependencies using `uv`:

```bash
# Clone repository
git clone https://github.com/markmaxey/notebooklm-ingest.git
cd notebooklm-ingest

# Synchronize dependencies with uv
uv sync --all-groups

# Install Playwright browser engines
uv run playwright install

# Verify setup
uv run pytest
uv run ty check
uv run ruff check .
```

---

## 📱 🖥️ Universal Cross-Platform GUI (iOS, Android, Windows & macOS)

Launch the Universal GUI by double-clicking the standalone `notebooklm.exe` or `notebookbridge` executable on Windows/macOS, or run via CLI:

```bash
# Launch Universal GUI via CLI
uv run notebooklm gui

# Or launch dedicated GUI script
uv run notebooklm-gui
```

### Universal GUI Feature Matrix:
- **Adaptive Cross-Platform Shell**: Automatically switches between a multi-column side drawer on Desktop (Windows/macOS) and a touch-optimized bottom navigation bar on Mobile (iOS/Android).
- **Interactive Source Discovery & Checklist Matrix**: Discovers candidate sources, calculates estimated word counts, and provides category filter chips (`[All]`, `[Web]`, `[PDF]`, `[Media]`, `[Email]`), search bar, individual item checkboxes, Select/Deselect All batch toggles, and content preview modal dialogs.
- **Settings & Parameter Overrides Manager**: Visual form fields to customize user configuration parameters (`max_words`, `state_dir`, `downloads_dir`, PII scrubbing rules, crawl depth, rate limits) with a 1-click **Reset to Defaults** button.
- **Live Asynchronous Progress Monitor**: Displays a real-time 0–100% progress bar, stage notifications (*"Scanning files..."*, *"Scrubbing PII..."*, *"Ingestion complete"*), and a dual-mode engine switcher (`LOCAL_ENGINE` vs `REMOTE_SERVER`).

---

## ⚙️ First-Run Setup Wizard & Configuration

Launch the setup wizard from the Desktop / Universal GUI or CLI:
```bash
uv run notebooklm gui
```

### Configuring Profiles & PII Safety
The wizard creates a local `config.json` profile:
- **Primary Name**: `Mark Maxey`
- **Primary Email**: `user@example.com`
- **Secondary Email**: `user2@example.com`

> **PII Protection**: Your credentials and personal info remain strictly local in your private `config.json`. When exporting configurations for template sharing, all PII fields are sanitized with placeholders (`YOUR_NAME`, `YOUR_EMAIL`).

---

### Connecting Email Providers

#### 🟢 Gmail (`imap.gmail.com`:993)
1. Enable 2-Step Verification in your [Google Security Settings](https://myaccount.google.com/security).
2. Create an **App Password** (Select App: *Custom* -> `NotebookLM Ingest`).
3. In the Setup Wizard, select provider **Gmail**, enter your email, and paste the 16-character App Password.

#### 🟡 AOL Email (`imap.aol.com`:993)
1. Log into your AOL Account Security page.
2. Generate an **AOL App Password**.
3. In the Setup Wizard, select provider **AOL** and enter your credentials.

#### 🔵 Outlook / Office 365 (`outlook.office365.com`:993)
1. Ensure IMAP access is enabled in Outlook settings.
2. Enter your Outlook credentials or App Password.

---

### Configuring Input Sources

You can add four primary source types:
1. **Local File Folders**: Specify local directories (e.g., `C:\Documents\Research` or `/home/user/Notes`). Scanned recursively.
2. **Browser Bookmarks**: Select export `.html` files from Chrome or Firefox.
3. **Seed URLs / Web Scraper**: Provide website URLs. Playwright renders dynamic JavaScript content and auto-detects RSS feeds.
4. **Podcast & Media Feeds**: Provide YouTube video URLs or podcast RSS feeds for transcript extraction.

---

## 🖥️ Desktop GUI User Guide

Launch the Desktop GUI:
```bash
uv run notebooklm
```

### Pre-Flight System Check
Click **Run Pre-Flight Check** to verify environment readiness before syncing:
- ✅ Network & Google NotebookLM reachability
- ✅ Playwright browser engine initialization
- ✅ Tesseract OCR & OpenCV library status
- ✅ IMAP server login validation
- ✅ Local storage space availability

### Source Inspector & Token Estimator
Preview all parsed files before uploading:
- Inspect cleaned body text and stripped boilerplate.
- View document metadata, word counts, and estimated Gemini token counts.

### System Tray Scheduler
Enable **Run in System Tray** to minimize the GUI into your OS taskbar. The application runs scheduled background syncs silently without interrupting your workflow.

---

## 💻 Command-Line Interface (CLI) Guide

### Full Ingestion Sync
```bash
# Execute sync with a specific profile and notebook target
uv run notebooklm sync --config config.json --notebook research_vault
```

### Dry-Run Inspection
```bash
# Parse, clean, and estimate token counts without saving checkpoints or uploading
uv run notebooklm sync --config config.json --dry-run
```

### Diagnostic & Subsystem Testing
```bash
# Test Playwright browser automation & NotebookLM authentication
uv run notebooklm test auth

# Test gated registration forms and automated email confirmation link handling
uv run notebooklm test gated --url "https://example.com/gated-paper"

# Test IMAP connection for an email provider
uv run notebooklm test imap --provider gmail

# Export sanitized diagnostic bundle
uv run notebooklm export-diagnostics --output diagnostics.zip
```

---

## 🚀 Production Deployment & Scheduling

### Cron & Task Scheduler Integration
To run automated daily ingestion on Linux/macOS, add a crontab entry:

```bash
# Run daily at 02:00 AM
0 2 * * * cd /home/user/notebooklm-ingest && uv run notebooklm sync --config config.json >> ~/ingest.log 2>&1
```

For Windows, set up a Scheduled Task executing `notebooklm-ingest-windows-x64.exe sync --config config.json`.

### Multi-Notebook Pipelines
Maintain separate configuration files for different research projects:
```bash
uv run notebooklm sync --config configs/tech_research.json --notebook tech_ai
uv run notebooklm sync --config configs/history_project.json --notebook history_docs
```

---

## 📁 Obsidian & Logseq Vault Export

All extracted and cleaned documents are automatically saved to your local archive folder (`~/NotebookLM_Archives/`).

### Opening in Obsidian or Logseq:
1. Open **Obsidian** or **Logseq**.
2. Select **Open folder as vault**.
3. Choose `~/NotebookLM_Archives/`.
4. Browse fully formatted Markdown files complete with YAML Front Matter metadata, source URLs, tag structures, and `[[Source Title]]` wikilinks!

---

## ⚖️ Security, Privacy & Legal Compliance

- **Local-First Privacy**: All credentials, raw document text, and personal data remain strictly on your machine.
- **PII Scrubbing**: Diagnostic exporters run `sanitize_pii()` to scrub email addresses, authorization tokens, passwords, and file paths.
- **Robots.txt Enforcement**: Web scrapers parse and respect site `robots.txt` directives.
- **Polite Crawl Delays**: Throttles web requests with a default 1.5-second crawl delay.
- **Fair Use Compliance (17 U.S.C. § 107)**: Designed for personal research, study, and knowledge synthesis.

---

## 🛠️ Troubleshooting & Support Bundle Exporter

If an error occurs during execution:
1. Open the Desktop GUI and click **Generate Support Bundle** (or run `uv run notebooklm export-diagnostics`).
2. The tool creates a PII-scrubbed `diagnostics.zip` file containing sanitized `errors.log` entries and system environment details.
3. Attach `diagnostics.zip` when creating an issue at [GitHub Issues](https://github.com/markmaxey/notebooklm-ingest/issues).

---

*Thank you for using NotebookBridge: Universal Knowledge Ingestion Software Factory v3.3.0!*

# NotebookBridge: Universal Knowledge Ingestion Software Factory

[![Release](https://img.shields.io/badge/version-3.7.1-blue.svg)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Build Status](https://img.shields.io/github/actions/workflow/status/markmaxey/notebookbridge/ci.yml)](https://github.com/markmaxey/notebookbridge/actions)

**Turn scattered files, links, podcasts, emails, and bookmarks into clean, AI-ready knowledge—without copy-paste chaos or `$` API bills.**

NotebookBridge **complements—and never duplicates or proxies—**[Google NotebookLM](https://notebooklm.google.com), **[Obsidian](https://obsidian.md) / [Logseq](https://logseq.com)**, **[AnythingLLM](https://anythingllm.com)**, and **LocalRAG**. Those tools shine once your sources are clean and inside them; NotebookBridge bridges the messy gap *before* and *around* them at **$0.00 LLM token cost**.

**Run it your way:** Standalone Desktop GUI (**Windows**, **macOS**, **Linux**), **Web/Browser UI** (`--web` & `WebDashboard`), **Headless Browser** automation, and full **CLI**.

> **🚀 Get Started in 2 Minutes:**
>
> - **Desktop App Users:** [GUI Quick Start Guide](docs/QUICKSTART_GUI.md) — native standalone desktop window (Windows `.exe`, macOS `.dmg`, Linux `.deb`/`.rpm`, WSL `--web` fallback).
> - **CLI & Automation Users:** [CLI Quick Start Guide](docs/QUICKSTART_CLI.md) — `uv` setup, headless pipelines, and scheduled sync.
> - **Full Architecture & Use-Case Map:** [User Guide](docs/USER_GUIDE.md) · [Use-Case Traceability](docs/USE_CASE_TRACEABILITY.md) · [ADR 16](docs/adr/0016-use-case-driven-desktop-gui-and-cli-parity.md)

### Why You'll Love NotebookBridge

- **Stop fighting source limits & messy exports:** Automatically strip web ads/menus, deduplicate repeated paragraphs, transcribe videos/podcasts locally, and pack hundreds of documents into size-safe Markdown bundles.
- **Keep total control on disk first:** Every notebook stays cleanly isolated on your hard drive (`notebooks/<notebook>/`)—sync to **zero** targets (local disk only), **one**, or **multiple** destinations at once.
- **Shrink & combine existing notebooks safely:** Rescue bloated notebooks hitting source limits or unify overlapping research notebooks without losing unique facts.

### 3 Core Use Cases

1. **Import, Process & Export** — Gather from local folders, websites, bookmarks, cloud drives, YouTube/podcasts, email, similar-resource discovery, or existing notebooks → clean & pack onto isolated per-notebook disk storage → export to **0, 1, or N** destinations.
2. **Compact a Notebook** — Pull an existing NotebookLM notebook onto disk, preview word/bundle savings, and either **replace extractable sources in-place (with confirmation + backup)** or **create a new compacted notebook**.
3. **Merge Notebooks** — Extract 2+ existing notebooks onto disk, deduplicate overlapping material, and output a unified notebook and/or local Obsidian/cloud archive.

*(Setup, Activity Logs, and Diagnostics stay cleanly tucked inside a single `Settings & Tools` menu—see [Use-Case Traceability](docs/USE_CASE_TRACEABILITY.md).)*

### At a Glance: Import → Process → Export

- **Import:** Local docs (`PDF`, `DOCX`, `PPTX`, `XLSX`, `HTML`, `MD`) + offline OCR (`pytesseract` + `Pillow`); dynamic JS web crawls ([Playwright](https://playwright.dev)) & RSS; browser bookmarks checklist; [Google Drive](https://drive.google.com), [Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage), & [Dropbox](https://www.dropbox.com); YouTube (videos/playlists) & Podcasts (episodes/shows); IMAP email; *Discover Similar Resources*; and 1+ existing NotebookLM notebooks.
- **Process:** Boilerplate scrubbing (`trafilatura`, `beautifulsoup4`), table extraction, SHA-256 delta idempotency (`state.json`), content-loss-guarded redundancy pruning, semantic clustering, word-capped bundle packing, and OS-scheduled diff checks (`notebookbridge watch`).
- **Export:** **Keep on Disk Only** (0 remote targets), **Google NotebookLM**, **Obsidian / Logseq Vault** (YAML front matter & `[[wikilinks]]`), **AnythingLLM / LocalRAG**, and **Cloud Storage Backup** (Google Drive, Dropbox, OneDrive).

---

## Table of Contents

- [Key Features (v3.7.1)](#-key-features-v371)
- [Architecture Overview](#-architecture-overview)
- [Documentation Quick Links](#-documentation-quick-links)
- [Repository Navigation](#-repository-navigation)
- [Installation & Setup](#-installation--setup)
- [Workflows by Functional Affinity (GUI & CLI)](#-workflows-by-functional-affinity-gui--cli)
- [3rd-Party Dependencies & Consuming Target Tools](#-3rd-party-dependencies--consuming-target-tools)
- [Support & Troubleshooting](#-support--troubleshooting)
- [Changelog (v3.7.1)](#-changelog-v371)
- [License](#-license)

---

## ⚡ Key Features (v3.7.1)

> *Note: Per [ADR 16](docs/adr/0016-use-case-driven-desktop-gui-and-cli-parity.md), the `v3.7.1` 6-workspace layout below is actively transitioning in Capability 32 to the streamlined 3-Use-Case (`Import, Process & Export`, `Compact a Notebook`, `Merge Notebooks`) + `Settings & Tools` desktop window.*

NotebookBridge currently exposes six functional workspaces matching [`WorkspaceName`](src/notebookbridge/gui/state.py):

1. **Setup & Presets** *(Setup, Accounts, Bookmarks & Presets)*: Guided setup wizard, browser bookmark import, preset library with `ViralityShareEngine` share-link decoding, encrypted credential vault, and multi-account browser session auth (`notebookbridge auth`).
2. **Sources & Discovery** *(Source Discovery, Crawling, Email, Cloud & Media)*: Interactive source checklist, recursive local document parsing (PDF, DOCX, PPTX, XLSX, HTML, TXT, MD), [Playwright](https://playwright.dev) web crawling & RSS auto-detection, universal IMAP email & gated link verification, cloud directory scrapers, `pytesseract` + `Pillow` OCR, and `$0.00` media transcription (`faster-whisper` optional STT or NotebookLM native media passthrough).
3. **Process & Targets** *(Cleaning, Pruning, Clustering, Compaction & Multi-Target Sync)*: Boilerplate removal (`trafilatura`, `beautifulsoup4`), semantic clustering, content-loss-guarded pruning, single/multi-notebook compaction, webhook relay, and pluggable `TargetProvider` delivery to **Google NotebookLM**, **AnythingLLM**, **LocalRAG**, and **Obsidian**.
4. **Audio Studio** *(Audio Studio & Citation Lineage)*: Programmatic NotebookLM Audio Overview generation with host focus prompts, local MP3/WAV + transcript downloads, and source citation lineage verification.
5. **Monitor & Extract** *(Monitoring, Checkpoints, System Tray & Local Extraction)*: Real-time `LOCAL_ENGINE` / `REMOTE_SERVER` progress monitor, [FastAPI](https://fastapi.tiangolo.com) `WebDashboard` (`notebookbridge web-dashboard`), session checkpoint recovery (`session_checkpoint.json`), system tray scheduler, and local Markdown extraction (`notebookbridge extract-notebook`).
6. **State, Settings & Diagnostics** *(State Inspection, Config Portability, Auth & Diagnostics)*: Atomic state repository (`state.json`, `notebookbridge sync-state`), PII-scrubbed configuration export/import, environment preflight checks (`notebookbridge test-health`), interactive browser auth (`notebookbridge auth`), `HelpLinker` guide modal, anonymized `diagnostics.zip` bundles, and 1-click GitHub bug reports (`notebookbridge bug-report`).

- **$0.00 Gemini Token Cost**: Operates via local Playwright browser automation and optional local STT without paid cloud LLM or transcription APIs.
- **Package Distribution Matrix**: Native executables (`.exe`, `.dmg`), [Docker](https://www.docker.com)/Podman containers (`ghcr.io`), `.deb`/`.rpm` Linux packages, Python wheels (`.whl`), and transitive [SPDX](https://spdx.dev) 2.3 JSON SBOM metadata (`sbom.spdx.json` published as a GitHub Release asset).

---

## 🏗️ Architecture Overview

The system separates domain rules, extractors, adapters, and presentation interfaces under [src/notebookbridge/](src/notebookbridge/):

```
                  ┌──────────────────────────────────────────┐
                  │  Universal GUI (Flet) / CLI Dispatcher   │
                  │  6 Affinity Workspaces · 9 Subcommands   │
                  └────────────────────┬─────────────────────┘
                                       │
         ┌─────────────────────────────┼─────────────────────────────┐
         ▼                             ▼                             ▼
┌──────────────────┐         ┌──────────────────┐         ┌──────────────────┐
│ Services & Rules │         │ Extractor Suite  │         │ System Adapters  │
│  - Consolidation │         │  - Document Parse│         │  - Target Engine │
│  - Policy Engine │         │  - HTML Cleaner  │         │  - Playwright    │
│  - Resilience    │         │  - Tables/Media  │         │  - OCR (Pillow)  │
│  - Validation    │         │  - Obsidian Expt │         │  - IMAP Email    │
└────────┬─────────┘         └────────┬─────────┘         └────────┬─────────┘
         │                            │                            │
         └────────────────────────────┼────────────────────────────┘
                                      ▼
                  ┌──────────────────────────────────────────┐
                  │    Core Domain & State (`state.json`)    │
                  └────────────────────┬─────────────────────┘
                                       │
         ┌─────────────────────────────┼─────────────────────────────┐
         ▼                             ▼                             ▼
┌──────────────────┐         ┌──────────────────┐         ┌──────────────────┐
│ Google NotebookLM│         │   AnythingLLM    │         │LocalRAG /Obsidian│
└──────────────────┘         └──────────────────┘         └──────────────────┘
```

Detailed architectural documentation, C4 diagrams, and 4+1 View Models live under [docs/architecture/](docs/architecture/).

---

## 📖 Documentation Quick Links

- [GUI Quick Start Guide (Desktop Executables & WSL)](docs/QUICKSTART_GUI.md)
- [CLI Quick Start Guide (uv & Headless Automation)](docs/QUICKSTART_CLI.md)
- [User Guide & Setup Manual](docs/USER_GUIDE.md)
- [Acceptance Testing Scope & Execution Guide](docs/ACCEPTANCE_TESTING.md)
- [Changelog (v3.7.1)](CHANGELOG.md)
- [Domain Glossary & Concepts](GLOSSARY.md)
- [C4 & 4+1 Architectural Views](docs/architecture/1_Project_Overview.md)
- [Architectural Decision Records (ADRs)](docs/adr/0009-wsjf-feature-prioritization-matrix.md)

---

## 🗂️ Repository Navigation

The repository is organized into the following functional directories:

- [.github/README.md](.github/README.md): CI/CD workflows, issue templates, and [GitHub Actions](https://github.com/features/actions) automation.
- [docs/README.md](docs/README.md): Project architecture diagrams, user manuals, and specifications.
- [packaging/README.md](packaging/README.md): Package manifests and distribution specs (`.deb`, `.rpm`, `.whl`, [PyInstaller](https://pyinstaller.org)).
- [scripts/README.md](scripts/README.md): Developer tooling, validation gates, and packaging utilities.
- [src/README.md](src/README.md): Core application source tree, adapters, CLI dispatcher, and Universal GUI.
- [tests/README.md](tests/README.md): BDD Gherkin feature files, step definitions, and E2E test suites.

---

## 📦 Installation & Setup

### Quick Start Package Installation Matrix

Choose your preferred installation method:

| Platform / Method | Package Type | Quick Installation Command |
| :--- | :--- | :--- |
| **APT (Debian / Ubuntu)** | `.deb` Package | `sudo apt install ./notebookbridge_3.7.1-1_all.deb` |
| **YUM / DNF (RHEL / Fedora / Rocky)** | `.rpm` Package | `sudo dnf localinstall notebookbridge-3.7.1-1.x86_64.rpm` (or `sudo yum localinstall ...`) |
| **Pip Wheel (Python PyPI)** | `.whl` Wheel | `pip install notebookbridge-3.7.1-py3-none-any.whl` (or `pipx install ...`) |
| **Docker Container** | OCI Container | `docker run --rm -it ghcr.io/markmaxey/notebookbridge:latest --help` |
| **Podman Container** | OCI Container | `podman run --rm -it ghcr.io/markmaxey/notebookbridge:latest --help` |

#### Detailed Installation Commands

##### A. Installing via APT (Debian, Ubuntu, Linux Mint)
Download the `.deb` release package from [GitHub Releases](https://github.com/markmaxey/notebookbridge/releases) and install via `apt`:
```bash
sudo apt update
sudo apt install ./notebookbridge_3.7.1-1_all.deb
```

##### B. Installing via YUM / DNF (RHEL, Fedora, Rocky Linux, AlmaLinux)
Download the `.rpm` release package from [GitHub Releases](https://github.com/markmaxey/notebookbridge/releases) and install via `dnf` or `yum`:
```bash
sudo dnf localinstall notebookbridge-3.7.1-1.x86_64.rpm
# Or on older YUM systems:
# sudo yum localinstall notebookbridge-3.7.1-1.x86_64.rpm
```

##### C. Installing Python Wheel via Pip or Pipx
Download the Python `.whl` wheel file from [GitHub Releases](https://github.com/markmaxey/notebookbridge/releases) or build with `uv build`:
```bash
# Direct pip installation into active Python environment:
pip install notebookbridge-3.7.1-py3-none-any.whl

# Or isolated application installation via pipx:
pipx install notebookbridge-3.7.1-py3-none-any.whl
```

##### D. Running via Docker or Podman
Run NotebookBridge in an isolated container without local Python dependencies:
```bash
# Docker:
docker run --rm -it ghcr.io/markmaxey/notebookbridge:latest --help

# Podman:
podman run --rm -it ghcr.io/markmaxey/notebookbridge:latest --help
```

##### E. Verifying Published Package Availability
Verify published package assets (`.deb`, `.rpm`, `.whl`, binaries, Docker image) on GitHub Releases and GHCR without downloading full payload binaries:
```bash
# Run automated pytest verification probe:
NOTEBOOKLM_CHECK_PUBLISHED=true uv run pytest tests/e2e/smoke/test_published_packages_probe.py -v --no-cov

# Or run standalone CLI probe script:
uv run python scripts/verify_published_packages.py --tag v3.7.1
```

### Standalone Executables & Packages (Non-Technical Users)
Download the latest v3.7.1 executable or package for your OS from [GitHub Releases](https://github.com/markmaxey/notebookbridge/releases):
- **Windows**: `notebookbridge-windows-x64.exe`
- **macOS**: `notebookbridge-macos.dmg`
- **Linux**: `notebookbridge-linux-x64` / `.deb` / `.rpm`

### Source Installation (`uv` Package Manager)

For developers building from source, this project uses [`uv`](https://github.com/astral-sh/uv) for fast, reproducible dependency management defined in [pyproject.toml](pyproject.toml):

```bash
# Clone repository
git clone https://github.com/markmaxey/notebookbridge.git
cd notebookbridge

# Sync all dependency groups (dev, test, lint, audit)
uv sync --all-groups

# Optional: install local $0.00 faster-whisper STT fallback extra
uv sync --all-groups --extra stt

# Install Playwright browser engines
uv run playwright install chromium

# Run complete local verification suite (100% offline pre-commit quality gate)
./scripts/validate_all.sh

# Run complete verification suite including opt-in live acceptance tests & canary probes
./scripts/validate_all.sh --live
```

---

## 🧭 Workflows by Functional Affinity (GUI & CLI)

NotebookBridge exposes **6 Universal GUI Workspaces** (defined in [`WorkspaceName`](src/notebookbridge/gui/state.py)) and **13 CLI subcommands** (defined in [src/notebookbridge/cli/\_\_init\_\_.py](src/notebookbridge/cli/__init__.py)):

| Functional Affinity / GUI Workspace | GUI Tabs | Matching CLI Subcommands |
| :--- | :--- | :--- |
| **1. Setup & Presets** | `Setup Wizard`, `Bookmarks & Presets`, `Team Vault & Accounts` | `notebookbridge setup`, `notebookbridge gui`, `notebookbridge-gui`, `notebookbridge auth` |
| **2. Sources & Discovery** | `Source Checklist`, `Local & Cloud`, `Web Crawl & IMAP`, `Media & Recommender` | `notebookbridge recommend`, `notebookbridge gui --web` / `--mobile` |
| **3. Process & Targets** | `Clean, Prune & Cluster`, `Compact & Merge`, `Targets & Webhooks` | `notebookbridge consolidate`, `notebookbridge merge` |
| **4. Audio Studio** | `Studio Generator`, `Citation Lineage` | `notebookbridge auth`, `notebookbridge gui` |
| **5. Monitor & Extract** | `Live Monitor & Tray`, `Notebook Extractor` | `notebookbridge web-dashboard`, `notebookbridge extract-notebook`, `notebookbridge backup`, `notebookbridge watch` |
| **6. State, Settings & Diagnostics** | `State Inspector`, `Settings & Overrides`, `Preflight & Diagnostics` | `notebookbridge test-health`, `notebookbridge sync-state`, `notebookbridge bug-report`, `notebookbridge auth` |

### 1. Setup & Presets
Configure user profiles (`config.json`), import Chrome/Firefox bookmarks, decode shared presets (`ViralityShareEngine`), manage encrypted credentials, and authenticate your browser session once.

- **GUI Path**: Open **Setup & Presets** (`Setup Wizard`, `Bookmarks & Presets`, `Team Vault & Accounts`). Paste a share link into **Import Shared Preset URL** and click **Import Share Link**, or click **Authenticate NotebookLM** in diagnostics.
- **CLI Examples**:
```bash
# Initialize zero-PII config.json setup, inspect safely, or non-destructively reset
uv run notebookbridge setup --zero-pii --default-target disk_only
uv run notebookbridge setup --show
uv run notebookbridge setup --reset

# Launch Desktop Universal GUI (or double-click standalone binary)
uv run notebookbridge gui
uv run notebookbridge-gui

# Authenticate Google NotebookLM browser session once into persistent profile
uv run notebookbridge auth --user-data-dir ~/.config/notebooklm/playwright --timeout 120
```

### 2. Sources & Discovery
Scan local folders, scrape Google Drive/OneDrive/Dropbox directories, crawl dynamic JavaScript pages & RSS feeds, pull IMAP emails (`Gmail`, `AOL`, `Outlook`, `Yahoo`), run `pytesseract` + `Pillow` OCR on scanned images, and extract YouTube/podcast transcripts.

- **GUI Path**: Open **Sources & Discovery** (`Source Checklist`, `Local & Cloud`, `Web Crawl & IMAP`, `Media & Recommender`). Use **Browse Scan Dir** (`FilePicker`), filter candidates by `[All]`, `[Web]`, `[PDF]`, `[Media]`, or `[Email]`, and optionally enable **NotebookLM Native Media Passthrough**.
- **CLI Examples**:
```bash
# Discover and rank related web resources for a topic or source file
uv run notebookbridge recommend --topic "algorithmic bias" --max-results 5 --json

# Serve the Universal GUI over HTTP/WebSocket for browser or mobile preview
uv run notebookbridge gui --web --no-browser --host 127.0.0.1 --port 8550
uv run notebookbridge gui --mobile
```

### 3. Process & Targets
Strip HTML boilerplate (`trafilatura`, `beautifulsoup4`), prune redundancies guarded by `ContentLossGuardrail`, cluster topics, compact into word-capped bundles, and dispatch to **Google NotebookLM**, **AnythingLLM**, **LocalRAG**, or **Obsidian**.

- **GUI Path**: Open **Process & Targets** (`Clean, Prune & Cluster`, `Compact & Merge`, `Targets & Webhooks`), preview dry-run compaction, and select your target backend (`NotebookLM`, `AnythingLLM`, `LocalRAG`, or `Obsidian`).
- **CLI Examples**:
```bash
# Consolidate source document JSON payloads and bookmarks into isolated per-notebook outputs
uv run notebookbridge consolidate \
  --notebook-name research_vault \
  --max-words 500000 \
  --source-file sources_batch.json \
  --bookmarks bookmarks.html \
  --to-disk \
  --to-obsidian \
  --backup-dir ./backups

# Merge 2+ existing notebook directories into a new destination notebook
uv run notebookbridge merge \
  --source ./notebooks/alpha \
  --source ./notebooks/beta \
  --dest "Merged Study" \
  --to-disk
```

### 4. Audio Studio
Generate NotebookLM Audio Overviews with custom host focus prompts, download MP3/WAV audio and transcripts locally, and verify source citation lineage.

- **GUI Path**: Ensure a saved browser session exists via `notebookbridge auth`, then open **Audio Studio** (`Studio Generator`, `Citation Lineage`) to trigger generation and inspect verified citations.
- **CLI Example**:
```bash
# Ensure interactive NotebookLM session cookies exist before Audio Studio runs
uv run notebookbridge auth --timeout 120
uv run notebookbridge gui
```

### 5. Monitor & Extract
Monitor asynchronous ingestion (`LOCAL_ENGINE` or `REMOTE_SERVER`), resume checkpoints (`session_checkpoint.json`), run scheduled background tasks via System Tray, and export clean Obsidian-ready Markdown vaults (`~/NotebookLM_Archives/`).

- **GUI Path**: Open **Monitor & Extract** (`Live Monitor & Tray`, `Notebook Extractor`). Click **Launch WebDashboard** for live telemetry, or choose **Browse Export Dir** to extract compacted Markdown notes with YAML front matter and `[[wikilinks]]`.
- **CLI Examples**:
```bash
# Launch standalone FastAPI WebDashboard monitoring & remote-ingest server
uv run notebookbridge web-dashboard --host 127.0.0.1 --port 8000

# Extract notebook sources into local Markdown files with optional compaction
uv run notebookbridge extract-notebook \
  --notebook research_vault \
  --output-dir ./extracted_sources \
  --compact \
  --max-words 500000

# Back up a notebook into isolated notebooks/<notebook_slug>/ storage (and optional Obsidian vault)
uv run notebookbridge backup \
  --notebook research_vault \
  --source-dir ./notebooks/research_vault \
  --backup-dir ./backups \
  --to-obsidian

# Monitor scheduled sources and generate What's New change summaries
uv run notebookbridge watch \
  --add https://example.com/docs \
  --title "Documentation Updates" \
  --interval 3600 \
  --run-once \
  --summarize
```

### 6. State, Settings & Diagnostics
Inspect `state.json` records and token counts (`Inspect` modal), export/import PII-scrubbed configuration files, verify disk/environment readiness, view contextual documentation (`HelpLinker`), and create scrubbed bug reports (`diagnostics.zip`).

- **GUI Path**: Open **State, Settings & Diagnostics** (`State Inspector`, `Settings & Overrides`, `Preflight & Diagnostics`). Run preflight checks, inspect state token counts, export `diagnostics.zip`, or click **View Help**.
- **CLI Examples**:
```bash
# Verify environment preflight health and minimum free disk threshold
uv run notebookbridge test-health --path . --min-disk-gb 1.0

# Inspect or register idempotent state entries in state.json
uv run notebookbridge sync-state --state-file state.json
uv run notebookbridge sync-state \
  --state-file state.json \
  --source-id doc-001 \
  --content-hash e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 \
  --notebooklm-id nlm_doc_001

# Generate a 1-click PII-scrubbed Markdown bug report & pre-filled GitHub issue URL
uv run notebookbridge bug-report \
  --message "NotebookLM upload timed out" \
  --out bug_report.md
```

---

## 🧩 3rd-Party Dependencies & Consuming Target Tools

### Key Runtime & Optional Dependencies ([pyproject.toml](pyproject.toml))

| Package | Role in NotebookBridge |
| :--- | :--- |
| `flet` / `flet-desktop` / `flet-web` | Native desktop, web, and mobile Universal GUI |
| `playwright` | Dynamic JavaScript web crawling & `$0.00` Google NotebookLM browser automation |
| `fastapi` / `uvicorn` / `websockets` | `WebDashboard` telemetry API, WebSocket stream, and `REMOTE_SERVER` ingest dispatch |
| `httpx` | HTTP client for remote dashboard dispatch, webhook relay, and downloads |
| `trafilatura` / `beautifulsoup4` | HTML boilerplate removal, article extraction, and bookmark parsing |
| `pdfplumber` / `python-docx` / `python-pptx` / `openpyxl` | Multi-format document and table parsing |
| `pytesseract` / `pillow` | OCR text extraction from images and scanned PDFs using `Pillow` image preprocessing (grayscale, contrast enhancement, binarization/thresholding) |
| `cryptography` | Encrypted credential vault and HMAC webhook signing |
| `tenacity` / `pyyaml` / `pysocks` | Exponential backoff retries, YAML front matter generation, and proxy transport |
| `pyinstaller` | Native single-file executable packaging for Windows (`.exe`), macOS (`.dmg`), and Linux binaries |
| `faster-whisper` *(optional `[stt]` extra)* | `$0.00` local audio/video Speech-to-Text fallback when native captions are unavailable |

### Supported Consuming Target Platforms

- **Google NotebookLM**: Automated browser ingestion, Audio Overview studio generation, citation verification, and native media passthrough (`$0.00` API cost).
- **AnythingLLM**: Workspace document upload and sync via REST API (`TargetProvider`).
- **LocalRAG**: Local vector store ingestion endpoint (`TargetProvider`).
- **Obsidian / Logseq**: Local Markdown vault export (`~/NotebookLM_Archives/`) with YAML front matter and `[[wikilinks]]`.

---

## 🛠️ Support & Troubleshooting

If you encounter issues:
1. Run `uv run notebookbridge test-health` to verify environment and disk readiness.
2. Open **State, Settings & Diagnostics** in the GUI and click **Export Diagnostics Bundle** (or run `uv run notebookbridge bug-report --message "..." --out bug_report.md`).
3. Attach the generated PII-scrubbed `diagnostics.zip` or `bug_report.md` when opening an issue on [GitHub Issues](https://github.com/markmaxey/notebookbridge/issues).

---

## 📋 Changelog (v3.7.1)

See [CHANGELOG.md](CHANGELOG.md) for full release history and milestone notes across all releases.

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).

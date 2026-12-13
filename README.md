# NotebookBridge: Universal Knowledge Ingestion Software Factory

[![Release](https://img.shields.io/badge/version-3.2.0-blue.svg)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Build Status](https://img.shields.io/github/actions/workflow/status/markmaxey/notebookbridge/ci.yml)](https://github.com/markmaxey/notebookbridge/actions)

An automated, fault-tolerant, idempotent software factory for populating Google NotebookLM, AnythingLLM, Local RAG vector stores, and multi-target AI knowledge bases from local directories, browser bookmark HTML files, dynamic JavaScript web pages, universal IMAP emails (Gmail, AOL, Outlook, Yahoo), YouTube/Podcast transcripts, cloud storage (Google Drive, OneDrive, Dropbox), and multi-format documents (PDF, DOCX, PPTX, XLSX, HTML, images).

---

## ⚡ Key Features (v3.2.0)

- **Pluggable Multi-Target AI Support**: Seamlessly ingest content into Google NotebookLM, AnythingLLM, Local RAG, or custom target platforms via the extensible `TargetProvider` protocol.
- **$0.00 Gemini Token Cost**: Runs via local Playwright web automation on your machine—incurs zero token fees on your Google account.
- **Audio Overview & Multimodal Studio Generation (v2.3.0 / v2.8.0)**: Programmatically trigger NotebookLM Audio Overview generation with host focus prompts, local audio downloads (MP3/WAV), and source citation graph verification.
- **Universal Input Extraction & Cloud Storage Scrapers**:
  - Local directory trees scanned recursively for documents (PDF, DOCX, PPTX, XLSX, HTML, TXT, MD).
  - Cloud storage directory scraping for Google Drive, OneDrive, and Dropbox.
  - Chrome / Firefox browser bookmark export HTML files with visual setup wizard.
  - Dynamic JavaScript web pages with RSS/Atom blog feed auto-detection and recursive URL link crawling.
  - Universal IMAP email servers (Gmail, AOL, Outlook, Yahoo) for sent emails, multipart attachments, and gated site confirmation link handling.
  - YouTube audio closed-captions and podcast RSS feed transcripts.
- **High-Fidelity Tesseract OCR Engine**: Extracts text from scanned documents and images using `pytesseract` (`tessdata_best`) with OpenCV grayscale, adaptive thresholding, and deskew pre-processing.
- **Smart Boilerplate & Logical Redundancy Cleaner**: Strips cookie consent notices, sidebars, headers, footers, and repeated paragraph clutter via `trafilatura` and BeautifulSoup4.
- **Fault-Tolerant & Idempotent**: Atomic state checkpoints (`state.json`), exponential backoff retries (`tenacity`), circuit breakers, and an isolated `errors.log` quarantine ensure crashed runs resume cleanly.
- **Obsidian & Logseq Vault Export**: Generates structured, local Markdown archives (`~/NotebookLM_Archives/`) formatted with YAML front matter, sanitized filenames, and Obsidian `[[wikilinks]]`.
- **100% PII Safe & Local-First**: Personal details remain local on your device; 1-click anonymized GitHub bug reporting URL generator with scrubbed support bundles (`diagnostics.zip`).
- **Package Distribution Matrix**: Native executables (`.exe`, `.dmg`), Docker containers (`ghcr.io`), `.deb`/`.rpm` Linux packages, Python wheels (`.whl`), and SPDX 2.3 JSON SBOM metadata (`sbom.spdx.json` published as a GitHub Release asset).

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
│  - Consolidation │       │  - Document Parse│       │  - Target Engine │
│  - Policy Engine │       │  - HTML Cleaner  │       │  - Playwright    │
│  - Resilience    │       │  - Tables/Media  │       │  - OCR (OpenCV)  │
│  - Validation    │       │  - Obsidian Expt │       │  - IMAP Email    │
└────────┬─────────┘       └────────┬─────────┘       └────────┬─────────┘
         │                          │                          │
         └──────────────────────────┼──────────────────────────┘
                                    ▼
                  ┌─────────────────────────────────────┐
                  │  Core Domain & State (state.json)   │
                  └──────────────────┬──────────────────┘
                                     │
         ┌───────────────────────────┼───────────────────────────┐
         ▼                           ▼                           ▼
┌──────────────────┐       ┌──────────────────┐       ┌──────────────────┐
│ Google NotebookLM│       │   AnythingLLM    │       │ Custom Provider  │
└──────────────────┘       └──────────────────┘       └──────────────────┘
```

Detailed architectural documentation, C4 diagrams, and 4+1 View Models are located under `docs/architecture/`.

---

## 📖 Documentation Quick Links

- [User Guide & Setup Manual](docs/USER_GUIDE.md)
- [Acceptance Testing Scope & Execution Guide](docs/ACCEPTANCE_TESTING.md)
- [Changelog (v3.2.0)](CHANGELOG.md)
- [Domain Glossary & Concepts](GLOSSARY.md)
- `C4 & 4+1 Architectural Views`
- `Architectural Decision Records (ADRs)`

---

## 📦 Installation & Setup

### Quick Start Package Installation Matrix

Choose your preferred installation method:

| Platform / Method | Package Type | Quick Installation Command |
| :--- | :--- | :--- |
| **APT (Debian / Ubuntu)** | `.deb` Package | `sudo apt install ./notebookbridge_3.2.0-1_all.deb` |
| **YUM / DNF (RHEL / Fedora / Rocky)** | `.rpm` Package | `sudo dnf localinstall notebookbridge-3.2.0-1.x86_64.rpm` (or `sudo yum localinstall ...`) |
| **Pip Wheel (Python PyPI)** | `.whl` Wheel | `pip install notebookbridge-3.2.0-py3-none-any.whl` (or `pipx install ...`) |
| **Docker Container** | OCI Container | `docker run --rm -it ghcr.io/markmaxey/notebookbridge:latest --help` |
| **Podman Container** | OCI Container | `podman run --rm -it ghcr.io/markmaxey/notebookbridge:latest --help` |

#### Detailed Installation Commands

##### A. Installing via APT (Debian, Ubuntu, Linux Mint)
Download the `.deb` release package from [GitHub Releases](https://github.com/markmaxey/notebookbridge/releases) and install via `apt`:
```bash
sudo apt update
sudo apt install ./notebookbridge_3.2.0-1_all.deb
```

##### B. Installing via YUM / DNF (RHEL, Fedora, Rocky Linux, AlmaLinux)
Download the `.rpm` release package from [GitHub Releases](https://github.com/markmaxey/notebookbridge/releases) and install via `dnf` or `yum`:
```bash
sudo dnf localinstall notebookbridge-3.2.0-1.x86_64.rpm
# Or on older YUM systems:
# sudo yum localinstall notebookbridge-3.2.0-1.x86_64.rpm
```

##### C. Installing Python Wheel via Pip or Pipx
Download the Python `.whl` wheel file from [GitHub Releases](https://github.com/markmaxey/notebookbridge/releases) or build with `uv build`:
```bash
# Direct pip installation into active Python environment:
pip install notebookbridge-3.2.0-py3-none-any.whl

# Or isolated application installation via pipx:
pipx install notebookbridge-3.2.0-py3-none-any.whl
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
Verify published package assets (.deb, .rpm, .whl, binaries, Docker image) on GitHub Releases and GHCR without downloading full payload binaries:
```bash
# Run automated pytest verification probe:
NOTEBOOKLM_CHECK_PUBLISHED=true uv run pytest tests/e2e/smoke/test_published_packages_probe.py -v --no-cov

# Or run standalone CLI probe script:
uv run python scripts/verify_published_packages.py --tag v3.2.0
```

---

### Standalone Executables & Packages (Non-Technical Users)
Download the latest v3.2.0 executable or package for your OS from [GitHub Releases](https://github.com/markmaxey/notebookbridge/releases):
- **Windows**: `notebookbridge-windows-x64.exe`
- **macOS**: `notebookbridge-macos.dmg`
- **Linux**: `notebookbridge-linux-x64` / `.deb` / `.rpm`

### Source Installation (`uv` Package Manager)

For developers building from source, this project uses [`uv`](https://github.com/astral-sh/uv) for fast, reproducible dependency management:

```bash
# Clone repository
git clone https://github.com/markmaxey/notebookbridge.git
cd notebookbridge

# Sync all dependency groups (dev, test, lint, audit)
uv sync --all-groups

# Install Playwright browser engines
uv run playwright install

# Run complete local verification suite (100% offline pre-commit quality gate)
./scripts/validate_all.sh

# Run complete verification suite including opt-in live acceptance tests & canary probes
./scripts/validate_all.sh --live
```

---

## 📱 🖥️ Universal Cross-Platform GUI User Guide (iOS, Android, Windows & macOS)

Launch the Universal GUI by double-clicking the standalone binary executable on Windows/macOS or via CLI:

```bash
# Launch Universal GUI via CLI
uv run notebooklm gui

# Or launch dedicated GUI script
uv run notebooklm-gui
```

### Key Universal GUI Features:
1. **Adaptive Cross-Platform Navigation**: Renders a multi-column side drawer on Desktop (Windows/macOS) and a touch-optimized bottom navigation bar on Mobile (iOS/Android).
2. **Interactive Source Discovery & Checklist Matrix**: Scans candidate sources (web pages, RSS feed entries, browser bookmarks, media playlists, local files) and displays a checked list with word count estimates, category filter chips (`[All]`, `[Web]`, `[PDF]`, `[Media]`, `[Email]`), search bar, individual checkboxes, Select/Deselect All batch toggles, and source content preview modals.
3. **Settings & Default Parameter Overrides Editor**: Visual form controls allowing users to view and override all default settings (`max_words`, `state_dir`, `downloads_dir`, PII scrubbing rules, rate limits) with a 1-click **Reset to Defaults** button.
4. **Live Asynchronous Progress Monitor**: Real-time 0–100% progress bar, stage status notifications (*"Scanning files..."*, *"Scrubbing PII..."*, *"Ingestion complete"*), and dual-mode runtime execution switcher (`LOCAL_ENGINE` vs `REMOTE_SERVER` connection).
5. **Pre-Flight System Health & Diagnostics**: 1-click pre-flight verification, diagnostic bundle exporter (`diagnostics.zip`), and 1-click PII-scrubbed bug reporter.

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
# Test Playwright browser automation and target auth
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
0 2 * * * cd /path/to/notebookbridge && uv run notebooklm sync --config config.json >> ~/ingest.log 2>&1
```

### Knowledge Vault Integration
All processed files are exported to `~/NotebookLM_Archives/` in clean Markdown format with YAML front matter. Open `~/NotebookLM_Archives/` directly in **Obsidian** or **Logseq** as a local vault to browse wikilinked source documents.

---

## 🛠️ Support & Troubleshooting

If you encounter issues:
1. Run `uv run notebooklm export-diagnostics` (or click **Generate Support Bundle** in the GUI).
2. Attach the generated PII-scrubbed `diagnostics.zip` when opening an issue on [GitHub Issues](https://github.com/markmaxey/notebookbridge/issues).

---

## 📄 License

This project is licensed under the [MIT License](LICENSE).

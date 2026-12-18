# NotebookBridge: Universal Knowledge Ingestion Software Factory — User Guide & Setup Manual (v3.9.0)

Welcome to the **NotebookBridge: Universal Knowledge Ingestion Software Factory** (v3.9.0). This manual provides end-to-end instructions for installing, configuring, operating, and automating production ingestion pipelines for **[Google NotebookLM](https://notebooklm.google.com)**, **[AnythingLLM](https://anythingllm.com)**, **LocalRAG** vector stores, and **[Obsidian](https://obsidian.md) / [Logseq](https://logseq.com)** Markdown vaults.

---

## Table of Contents
1. [Overview & Core v3.9.0 Capabilities](#overview--core-v390-capabilities)
2. [Installation Guide](#installation-guide)
3. [Architecture Overview & Package Boundaries](#architecture-overview--package-boundaries)
4. [Add & Sync Sources](#add--sync-sources)
   - [Gated Authentication & Browser Session Setup (`gated-auth`)](#gated-authentication--browser-session-setup)
5. [Source Library](#source-library)
6. [Compact a Notebook](#compact-a-notebook)
7. [Merge Notebooks](#merge-notebooks)
8. [Settings & Tools](#settings--tools)
8. [5. Monitor & Extract](#5-monitor--extract)
   - [Obsidian & Logseq Vault Export (`obsidian-vault-export`)](#obsidian--logseq-vault-export)
9. [6. State, Settings & Diagnostics](#6-state-settings--diagnostics)
   - [State Storage & State Inspector (`state-storage`)](#state-storage--state-inspector)
   - [Source Library Management & Sync Ledger](#source-library-management--sync-ledger)
   - [Troubleshooting Sync Errors & Support Bundles (`troubleshooting-sync`)](#troubleshooting-sync-errors--support-bundles)
   - [Preflight Health Checks & Auth Diagnostics (`preflight-health-checks`)](#preflight-health-checks--auth-diagnostics)
10. [3rd-Party Dependencies & Consuming Target Tools](#3rd-party-dependencies--consuming-target-tools)
11. [Security, Privacy & Legal Compliance](#security-privacy--legal-compliance)

---

## Overview & Core v3.9.0 Capabilities

NotebookBridge is an automated, fault-tolerant, idempotent pipeline that aligns every CLI command and Universal [Flet](https://flet.dev) GUI workspace around **6 functional affinities** defined in [`WorkspaceName`](../src/notebookbridge/gui/state.py):

1. **Setup & Presets** — Guided first-run setup, Chrome/Firefox bookmarks import, preset selection, and interactive NotebookLM browser authentication (`notebookbridge auth`).
2. **Sources & Discovery** — Source checklist matrix, local directory parsing (PDF, DOCX, PPTX, XLSX, HTML, TXT, MD), cloud scrapers ([Google Drive](https://drive.google.com), OneDrive, [Dropbox](https://www.dropbox.com)), [Playwright](https://playwright.dev) JS web crawling & RSS auto-detection, universal IMAP email (`Gmail`, `AOL`, `Outlook`, `Yahoo`), `pytesseract` + `Pillow` OCR, and `$0.00` audio/video transcripts.
3. **Process & Targets** — `trafilatura` + `beautifulsoup4` boilerplate cleanup, content-loss-guarded pruning, semantic clustering, word-capped compaction (`notebookbridge consolidate`), webhooks, and multi-target delivery to **Google NotebookLM**, **AnythingLLM**, **LocalRAG**, and **Obsidian**.
4. **Audio Studio** — Programmatic NotebookLM Audio Overview generation, local MP3/WAV + transcript downloads, and citation lineage verification.
5. **Monitor & Extract** — Live `LOCAL_ENGINE` / `REMOTE_SERVER` progress monitoring, [FastAPI](https://fastapi.tiangolo.com) `WebDashboard` (`notebookbridge web-dashboard`), checkpoint recovery (`session_checkpoint.json`), system tray scheduling, local Markdown extraction (`notebookbridge extract-notebook`), and scheduled source monitoring (`notebookbridge watch`).
6. **State, Settings & Diagnostics** — Atomic state inspection (`state.json`, `notebookbridge sync-state`), PII-scrubbed config export/import, preflight checks (`notebookbridge test-health notebookbridge gui`), `HelpLinker` guide modal, anonymized `diagnostics.zip`, and 1-click GitHub bug reports (`notebookbridge bug-report`).

- **$0.00 Gemini & STT API Cost**: Runs via local Playwright browser automation and optional local `faster-whisper` transcription (or NotebookLM native media passthrough) without paid cloud APIs.

---

## Installation Guide

### Windows, macOS & Linux Packages / Standalone Executables
Download the latest release assets from [GitHub Releases](https://github.com/markmaxey/notebookbridge/releases):
- **Debian / Ubuntu (`.deb`)**: `sudo apt install ./notebookbridge_3.9.0-1_all.deb`
- **RHEL / Fedora / Rocky (`.rpm`)**: `sudo dnf localinstall notebookbridge-3.9.0-1.x86_64.rpm`
- **Python Wheel (`.whl`)**: `pip install notebookbridge-3.9.0-py3-none-any.whl`
- **[Docker](https://www.docker.com) / Podman**: `docker run --rm -it ghcr.io/markmaxey/notebookbridge:latest --help`
- **Windows / macOS / Linux Executables**: `notebookbridge-windows-x64.exe`, `notebookbridge-macos.dmg`, `notebookbridge-linux-x64`

### Python Source Installation (`uv`)
For developers running from source, manage dependencies exclusively with `uv` ([../pyproject.toml](../pyproject.toml)):

```bash
# Clone repository
git clone https://github.com/markmaxey/notebookbridge.git
cd notebookbridge

# Synchronize dependencies with uv
uv sync --all-groups

# Optional: install $0.00 local faster-whisper STT fallback
uv sync --all-groups --extra stt

# Install Playwright Chromium browser engine
uv run playwright install chromium

# Verify full offline pre-commit suite
./scripts/validate_all.sh
```

---

## Architecture Overview & Package Boundaries

All package modules live under [../src/notebookbridge/](../src/notebookbridge/):

1. **Core Domain Layer (`notebookbridge.domain`)**:
   - Entities (`SourceDocument`, `ConsolidatedSource`, `IngestionConfig`, `IMAPConfig`, `GatedAuthConfig`, `SourceType`) in [models.py](../src/notebookbridge/domain/models.py) and [state.py](../src/notebookbridge/domain/state.py).
   - State Manager (`state.json`) for atomic checkpoints and crash recovery.
   - Domain Exception hierarchy in [exceptions.py](../src/notebookbridge/domain/exceptions.py).
2. **Extractor Suite (`notebookbridge.extractors`)**:
   - Document Parsers ([parsers.py](../src/notebookbridge/extractors/parsers.py)), HTML Cleaner ([html_cleaner.py](../src/notebookbridge/extractors/html_cleaner.py)), Boilerplate Filter ([boilerplate_filter.py](../src/notebookbridge/extractors/boilerplate_filter.py)), Table Extractor ([tables.py](../src/notebookbridge/extractors/tables.py)), Media Transcripts ([media.py](../src/notebookbridge/extractors/media.py)), and Obsidian Exporter ([obsidian.py](../src/notebookbridge/extractors/obsidian.py)).
3. **Adapters & System Services (`notebookbridge.adapters`, `notebookbridge.services`)**:
   - Playwright Web Gateway ([playwright_gateway.py](../src/notebookbridge/adapters/playwright_gateway.py)), [Tesseract](https://github.com/tesseract-ocr/tesseract) + `Pillow` OCR Engine ([ocr_engine.py](../src/notebookbridge/adapters/ocr_engine.py)), IMAP Email Adapter ([imap_adapter.py](../src/notebookbridge/adapters/imap_adapter.py)), Atomic State Repository ([atomic_json_state.py](../src/notebookbridge/adapters/atomic_json_state.py)), Consolidation Service ([consolidation.py](../src/notebookbridge/services/consolidation.py)), and Preflight Validator ([validation.py](../src/notebookbridge/services/validation.py)).
4. **Presentation & Interface (`notebookbridge.gui`, `notebookbridge.cli`)**:
   - Universal 6-Workspace Flet GUI ([universal_app.py](../src/notebookbridge/gui/universal_app.py)), Help Linker ([help_linker.py](../src/notebookbridge/gui/help_linker.py)), and CLI Dispatcher ([__init__.py](../src/notebookbridge/cli/__init__.py)).

Detailed C4 diagrams and 4+1 View Models are maintained in [C4 & 4+1 Architecture Docs](architecture/1_Project_Overview.md).

---

<a id="update-notebook"></a>
## Add & Sync Sources

**GUI Destination:** `Add & Sync Sources` ([add_sync_wizard.py](../src/notebookbridge/gui/views/add_sync_wizard.py))

NotebookBridge organizes ingestion into a **3-screen standalone wizard** with persistent `Back` / `Next` sticky footers:
1. **Screen 1 — Choose Sources:** Select local files/folders, web URLs/crawls, browser bookmarks, interactive **Cloud Drives** (`Google Drive`, `Dropbox`, `OneDrive` recursive folder browser), YouTube/podcasts, IMAP email, or existing connected target notebooks.
2. **Screen 2 — Clean, Compact & Inspect:** Deduplicate paragraphs, remove web boilerplate, click **Build & Verify Bundles** (deterministic lossless round-trip verification), and inspect compacted Markdown before advancing.
3. **Screen 3 — Choose Destinations & Sync:** Pick a target-agnostic **Source Library Destination Folder** (no `notebooks/<slug>/` lock-in and no default `"Active Notebook"`), choose 0, 1, or N targets (`Google NotebookLM`, `Obsidian`, `AnythingLLM`, `Local RAG`, `Cloud Storage Backup`), run the **Pre-Update Metadata Audit**, and sync. See [Target Import & Export Guide](TARGET_IMPORT_EXPORT_GUIDE.md) for target-specific push & pull workflows.

### Launching the Universal GUI & Setup Wizard
Launch the cross-platform Flet GUI on Desktop, Web, or Mobile viewports, or initialize zero-PII `config.json` setup directly from the CLI:

```bash
# Initialize zero-PII config.json setup, inspect safely, or non-destructively reset
uv run notebookbridge setup --zero-pii
uv run notebookbridge setup --show
uv run notebookbridge setup --reset

# Launch Desktop Universal GUI
uv run notebookbridge gui

# Launch via dedicated GUI entrypoint script
uv run notebookbridge-gui

# Launch in web browser or mobile form-factor simulation
uv run notebookbridge gui --web --host 127.0.0.1 --port 8550
uv run notebookbridge gui --mobile
```

### Profiles, Bookmarks & Shared Presets
- **Setup Wizard tab**: Configure primary/secondary registration names and emails stored locally in `config.json`. Exported preset templates scrub PII (`YOUR_NAME`, `YOUR_EMAIL`).
- **Bookmarks & Presets tab**: Import Chrome/Firefox `bookmarks.html` exports and select curated pipeline presets.
- **Accounts tab**: Manage multiple NotebookLM and cloud sync profiles.

<a id="gated-auth"></a>

### Gated Authentication & Browser Session Setup

NotebookBridge handles two forms of authentication without storing plaintext passwords in source code:

#### 1. Persistent Google NotebookLM Browser Auth (`notebookbridge auth`)
Authenticate once into a persistent Chromium user data directory (`~/.config/notebooklm/playwright`):

```bash
# Interactive browser sign-in (opens Chromium window for Google login / 2FA)
uv run notebookbridge auth --user-data-dir ~/.config/notebooklm/playwright --timeout 120
```

You can also trigger interactive sign-in directly inside the GUI by opening **Settings & Tools** → **Connections & Auth** (for Google NotebookLM, Google Drive, Dropbox, OneDrive, AnythingLLM, and Obsidian) or **Diagnostics & Bug Report**.

#### 2. Gated Whitepaper & IMAP Confirmation Links
When web discovery encounters a registration wall, `GatedAuthConfig` submits your non-sensitive registration profile and polls your configured IMAP mailbox (`imap.gmail.com:993`, `imap.aol.com:993`, `outlook.office365.com:993`, `imap.mail.yahoo.com:993`) using an App Password to confirm the verification link automatically.

---

## Source Library

**GUI Destination:** `Source Library` ([source_library.py](../src/notebookbridge/gui/views/source_library.py))

The **Source Library** provides a target-agnostic catalog of all uncompacted local Markdown sources organized by Library Folder (tracked in `sync_ledger.json`), featuring real-time filtering, content previews, **Pull from Target** (bidirectional `notebookbridge pull` from Google NotebookLM, Obsidian, AnythingLLM, or Local RAG), and **Add to Wizard** staging.

---

## Compact a Notebook

**GUI Destination:** `Compact a Notebook` ([compact_notebook.py](../src/notebookbridge/gui/views/compact_notebook.py))

### GUI Discovery Workflow
1. **Local & Cloud tab**: Click **Browse Scan Dir** (`FilePicker`) to select a local folder (recursively parses PDF, DOCX, PPTX, XLSX, HTML, TXT, MD, plus scanned images via `pytesseract` + `Pillow`), or configure Google Drive / OneDrive / Dropbox directory scraping.
2. **Web Crawl & IMAP tab**: Enter seed URLs for Playwright dynamic JS rendering and RSS/Atom feed auto-detection, or fetch Sent emails & attachments from Gmail, AOL, Outlook, or Yahoo IMAP folders.
3. **Media & Recommender tab**: Paste YouTube URLs or podcast RSS feeds. Native captions are extracted as Tier 1; when captions are missing, enable **NotebookLM Native Media Passthrough** or install the `[stt]` extra (`faster-whisper`) for `$0.00` local transcription.
4. **Source Checklist tab**: Filter discovered candidates by `[All]`, `[Web]`, `[PDF]`, `[Media]`, or `[Email]`, inspect word count estimates, toggle checkboxes, and batch-select sources for processing.

### CLI Discovery Note
Use `notebookbridge recommend` to discover and rank web resources from a topic, local source file, or seed URLs, or configure full GUI discovery in `Sources & Discovery` (`uv run notebookbridge gui --web --no-browser`):

```bash
uv run notebookbridge recommend --topic "algorithmic bias" --max-results 5 --json
```

---

## Merge Notebooks

**GUI Destination:** `Merge Notebooks` ([merge_notebooks.py](../src/notebookbridge/gui/views/merge_notebooks.py))

### GUI Processing & Multi-Target Sync
- **Clean, Prune & Cluster tab**: Run `BoilerplateFilter` (`trafilatura` + `beautifulsoup4`), `SourcePruningEngine` guarded by `ContentLossGuardrail`, and `SemanticClusteringEngine`.
- **Compact & Merge tab**: Preview dry-run compaction and enforce `max_words` limits (default `500,000` words per NotebookLM source bundle).
- **Targets & Webhooks tab**: Select your consuming target (`Google NotebookLM`, `AnythingLLM`, `Local RAG`, or `Obsidian`), inspect changes in **Preview & Confirm**, and configure optional HMAC-signed webhook notifications.

### CLI Consolidation Example (`notebookbridge consolidate`)
Run headless document consolidation from any JSON array of source payloads (`[{"id": "...", "title": "...", "content": "..."}]`), optionally chaining browser bookmarks and isolated multi-target outputs, or merge 2+ existing Library Folders with `notebookbridge merge`:

```bash
uv run notebookbridge consolidate \
  --notebook-name research_vault \
  --max-words 500000 \
  --source-file sources_batch.json \
  --bookmarks bookmarks.html \
  --to-disk \
  --to-obsidian \
  --backup-dir ./backups

# Merge 2+ existing Library Folders into a new destination notebook
uv run notebookbridge merge \
  --source ./source_library/alpha \
  --source ./source_library/beta \
  --dest "Merged Study" \
  --to-disk
```

---

## Settings & Tools

**GUI Integration:** `Audio Studio` workspace (retired/headless) but `AudioStudioService` and media ingestion remain fully active in `UC-1: Import, Process & Export`.
**Tabs:** `Studio Generator` · `Citation Lineage`

### GUI Audio Overview & Citation Verification
1. Ensure you have an authenticated session (`uv run notebookbridge auth`).
2. Open **Audio Studio** → **Studio Generator**, configure host focus prompt, target length (positive integer minutes), and tone, then click **Generate Audio Overview** to trigger NotebookLM studio creation and download `.mp3` + `_transcript.json` locally.
3. Open **Citation Lineage** to verify that generated claims trace back to ingested source documents.

```bash
# Authenticate session first, then launch GUI for Audio Studio generation
uv run notebookbridge auth --timeout 120
uv run notebookbridge gui
```

---

## 5. Monitor & Extract

**GUI Destination:** `Source Library` ([source_library.py](../src/notebookbridge/gui/views/source_library.py))

### Live Execution, WebDashboard & System Tray
- **Runtime Mode Switcher**: Run pipelines directly in `LOCAL_ENGINE` mode or dispatch jobs over HTTP to a running `WebDashboard` (`POST /api/v1/jobs/ingest`) in `REMOTE_SERVER` mode.
- **Checkpoints & Tray**: Resume interrupted runs from `session_checkpoint.json` or enable `TrayScheduler` background execution.
- **Launch WebDashboard**: Click **Launch WebDashboard** in the GUI or start the standalone FastAPI telemetry server via CLI:

```bash
# Serve the FastAPI WebDashboard monitoring and remote-ingest server
uv run notebookbridge web-dashboard --host 127.0.0.1 --port 8000 --no-browser
```

<a id="obsidian-vault-export"></a>

### Obsidian & Logseq Vault Export

All extracted and compacted documents can be exported to a local Markdown archive folder (default `~/NotebookLM_Archives/` or `./extracted_sources`) formatted with YAML front matter, sanitized filenames, and `[[Source Title]]` wikilinks.

#### Opening in Obsidian or Logseq (GUI)
1. Open **Monitor & Extract** → **Notebook Extractor**, click **Browse Export Dir** (`FilePicker`), toggle compaction if desired, and click **Extract Notebook**.
2. Open **Obsidian** or **Logseq**, choose **Open folder as vault**, and select your export folder.

#### Extracting via CLI (`notebookbridge extract-notebook` & `notebookbridge backup`)
```bash
uv run notebookbridge extract-notebook \
  --notebook research_vault \
  --output-dir ~/NotebookLM_Archives/research_vault \
  --compact \
  --max-words 500000

# Back up a Library Folder into target-agnostic source_library/<folder>/ storage (and optional Obsidian vault)
uv run notebookbridge backup \
  --notebook research_vault \
  --source-dir ./source_library/research_vault \
  --backup-dir ./backups \
  --to-obsidian
```

#### Monitoring Scheduled Watchlists via CLI (`notebookbridge watch`)
```bash
uv run notebookbridge watch \
  --add https://example.com/docs \
  --title "Documentation Updates" \
  --interval 3600 \
  --run-once \
  --summarize
```

---

## 6. State, Settings & Diagnostics

**GUI Destination:** `Settings & Tools` ([settings_tools.py](../src/notebookbridge/gui/views/settings_tools.py))

<a id="state-storage"></a>

### State Storage & State Inspector

NotebookBridge tracks every ingested document idempotently using SHA-256 `ContentHash` digests inside an atomic JSON repository (`state.json`, managed by [`AtomicJsonStateRepository`](../src/notebookbridge/adapters/atomic_json_state.py)).

#### Inspecting & Retrying State in the GUI
- Open **State, Settings & Diagnostics** → **State Inspector** to filter synced/failed sources, click **Inspect** to view `char_count`, `word_count`, `estimated_tokens`, `content_hash`, and `content_preview`, retry failed entries, or click **Browse History Export** to save sync history JSON.
- Open **Settings & Overrides** to adjust `max_words`, `state_dir`, `downloads_dir`, and export/import PII-scrubbed `config.json` files using **Browse Export Config** / **Browse Import Config**.

#### Inspecting & Updating State via CLI (`notebookbridge sync-state`)
```bash
# Inspect current entries in state.json
uv run notebookbridge sync-state --state-file state.json

# Register or update an idempotent source record in state.json
uv run notebookbridge sync-state \
  --state-file state.json \
  --source-id doc-001 \
  --content-hash e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 \
  --notebooklm-id nlm_doc_001
```

### Source Library Management & Sync Ledger

NotebookBridge manages local source documents in an uncompacted, YAML-indexed Source Library backed by a content-addressed blob store (`.library/blobs/`), with multi-notebook sync state tracked in `sync_ledger.json`.

#### Managing Source Library via CLI (`notebookbridge library`)

```bash
# List and filter source library documents by text query, location, type, or notebook
uv run notebookbridge library list --query "distributed" --type markdown
uv run notebookbridge library list --notebook "Research Vault" --json

# Selectively prune sources from a notebook, re-packing composite bundles losslessly
uv run notebookbridge library prune --notebook "Research Vault" --source-id doc-001 doc-002

# Safely delete local sources and vacuum unreferenced CAS blobs (optionally remove remote)
uv run notebookbridge library delete --source-id doc-001 --remove-remote

# Reconcile interrupted pending deletions and vacuum orphaned CAS blobs
uv run notebookbridge library reconcile --notebook "Research Vault"

# Pull remote sources from a target into a Library Folder with 3-way conflict handling
uv run notebookbridge pull --target obsidian --source "Research Vault" --folder pulled/obsidian --conflict-policy keep_both --auto-fix-metadata
```

<a id="troubleshooting-sync"></a>
<a id="bug-report"></a>

### Troubleshooting Sync Errors & Support Bundles

Every GUI workspace renders a persistent global error banner powered by [`FriendlyErrorTranslator`](../src/notebookbridge/gui/state.py) (with **Dismiss**, **Technical Details**, and 1-click **`Create GitHub Issue`** pre-filled issue submission) that scrubs PII before displaying guidance.

#### Common Recovery Steps
1. **Unauthenticated Session**: Run `uv run notebookbridge auth` or click **Authenticate NotebookLM** in **Preflight & Diagnostics**.
2. **Content Loss Guardrail Blocked**: Review pruned entity counts in **Process & Targets** or adjust pruning sensitivity.
3. **Export Support Bundle (`diagnostics.zip`)**: Click **Export Diagnostics Bundle** in **Preflight & Diagnostics** to generate a PII-redacted `diagnostics.zip` containing sanitized `errors.log` entries and environment metadata.

#### Generating a PII-Scrubbed Bug Report via CLI (`notebookbridge bug-report`)
```bash
uv run notebookbridge bug-report \
  --message "NotebookLM upload timed out on PDF batch" \
  --out bug_report.md
```
Attach the generated `bug_report.md` or `diagnostics.zip` when opening an issue at [GitHub Issues](https://github.com/markmaxey/notebookbridge/issues).

<a id="preflight-health-checks"></a>
<a id="health-check"></a>

### Preflight Health Checks & Auth Diagnostics

Before executing large ingestion batches, verify environment health, free disk space, and browser authentication status.

#### Running Preflight & Auth in the GUI
Open **State, Settings & Diagnostics** → **Preflight & Diagnostics** and click:
- **Run Preflight Check**: Verifies writable directories, disk space, Playwright readiness, and OCR dependencies.
- **Authenticate NotebookLM**: Opens an interactive Chromium window (`headless=False`) to refresh Google NotebookLM session cookies.
- **View Help** / **Open Help in Browser**: Launches this section via [`HelpLinker`](../src/notebookbridge/gui/help_linker.py).

#### Running Preflight, Health & Auth via CLI (`notebookbridge health`, `notebookbridge test-health` & `notebookbridge auth`)
```bash
# Run unified system preflight health and disk checks (ASCII summary or JSON)
uv run notebookbridge health
uv run notebookbridge health --json --workspace-dir ~/NotebookBridge

# Check environment readiness and enforce at least 1.0 GB free disk space
uv run notebookbridge test-health --path . --min-disk-gb 1.0

# Refresh persistent Google NotebookLM browser session cookies
uv run notebookbridge auth --user-data-dir ~/.config/notebooklm/playwright --timeout 120
```

---

## 3rd-Party Dependencies & Consuming Target Tools

### Runtime & Optional Dependencies ([../pyproject.toml](../pyproject.toml))

| Dependency | Purpose |
| :--- | :--- |
| `flet` / `flet-desktop` / `flet-web` | Native desktop, web, and mobile Universal GUI |
| `playwright` | Dynamic JavaScript web scraping & `$0.00` Google NotebookLM browser automation |
| `fastapi` / `uvicorn` / `websockets` | `WebDashboard` monitoring server, WebSocket telemetry, and `REMOTE_SERVER` dispatch |
| `httpx` | Remote ingestion client, webhook delivery, and media download requests |
| `trafilatura` / `beautifulsoup4` | HTML boilerplate removal and bookmark parsing |
| `pdfplumber` / `python-docx` / `python-pptx` / `openpyxl` | Multi-format document and table parsing |
| `pytesseract` / `pillow` | OCR text recognition from images using `Pillow` grayscale, contrast enhancement, and binarization/thresholding preprocessing |
| `cryptography` | Encrypted credential vault and HMAC webhook signing |
| `tenacity` / `pyyaml` / `pysocks` | Resilient retries, Obsidian YAML front matter, and proxy support |
| `platformdirs` | OS-standard configuration and data directory resolution |
| `pyinstaller` | Native single-file executable packaging for Windows (`.exe`), macOS (`.dmg`), and Linux distributions |
| `faster-whisper` *(optional `[stt]` extra)* | `$0.00` local audio/video Speech-to-Text fallback |

### Consuming Target Platforms
- **Google NotebookLM**: Automated Playwright web upload, Audio Studio generation, citation verification, and native media passthrough.
- **AnythingLLM**: Workspace document ingestion via REST API.
- **LocalRAG**: Local vector database ingestion endpoint.
- **Obsidian / Logseq**: Structured Markdown vault export (`~/NotebookLM_Archives/`) with YAML front matter and `[[wikilinks]]`.

---

## Security, Privacy & Legal Compliance

- **Local-First Privacy**: Credentials, raw document text, and session cookies remain strictly on your machine.
- **PII Scrubbing**: `sanitize_pii()` scrubs email addresses, authorization tokens, passwords, and home paths before saving diagnostic bundles or GitHub bug reports.
- **Robots.txt & Polite Crawl Delays**: Web crawlers obey site `robots.txt` directives and enforce a default polite crawl delay.
- **Fair Use Compliance (17 U.S.C. § 107)**: Designed for personal research, study, and knowledge synthesis.

*Thank you for using NotebookBridge: Universal Knowledge Ingestion Software Factory v3.9.0!*

# NotebookBridge CLI: Developer & Automation Quick Start Guide

Welcome to the command-line interface (CLI) for **NotebookBridge**. This guide is designed for developers, system administrators, and automation pipelines looking to run headless, scriptable knowledge ingestion into **[Google NotebookLM](https://notebooklm.google.com)**, **[AnythingLLM](https://anythingllm.com)**, **LocalRAG**, and **[Obsidian](https://obsidian.md) / [Logseq](https://logseq.com)**.

For full CLI flow sequence diagrams and use case definitions, refer to **[USE_CASES_CLI.md](USE_CASES_CLI.md)** and **[USE_CASE_TRACEABILITY.md](USE_CASE_TRACEABILITY.md)**. If you prefer a visual walkthrough, see **[QUICKSTART_GUI.md](QUICKSTART_GUI.md)**.

---

## Table of Contents

- [1. Installation & Environment Setup (uv)](#1-installation--environment-setup-uv)
- [2. One-Time Browser Session Authentication (auth)](#2-one-time-browser-session-authentication-auth)
- [3. CLI Subcommand Reference](#3-cli-subcommand-reference)
- [4. Automated Watchlist Monitoring & Diff Summaries (watch)](#4-automated-watchlist-monitoring--diff-summaries-watch)
- [5. Headless Automation & Cron Pipeline Example](#5-headless-automation--cron-pipeline-example)
- [6. Next Steps & Detailed Documentation](#6-next-steps--detailed-documentation)

---

## 1. Installation & Environment Setup (uv)

NotebookBridge uses **[uv](https://docs.astral.sh/uv/)** for fast, deterministic dependency resolution defined in [../pyproject.toml](../pyproject.toml):

```bash
# Clone the repository
git clone https://github.com/markmaxey/notebookbridge.git
cd notebookbridge

# Synchronize all dependency groups (dev, test, lint, audit)
uv sync --all-groups

# Optional: install local speech-to-text fallback with faster-whisper
uv sync --all-groups --extra stt

# Install Playwright browser engine for NotebookLM automation
uv run playwright install chromium

# Verify local health and environment readiness
uv run notebookbridge test-health --path . --min-disk-gb 1.0
```

---

## 2. One-Time Browser Session Authentication (auth)

Google NotebookLM requires authenticated Google Account credentials. NotebookBridge manages this via automated **[Playwright](https://playwright.dev)** browser sessions without storing plaintext Google passwords:

```bash
# Launch interactive browser to authenticate with Google NotebookLM
uv run notebookbridge auth --timeout 120
```

After logging in through the interactive browser window, your authenticated session tokens are preserved in your local user data directory for subsequent unattended, headless CLI runs.

---

## 3. CLI Subcommand Reference

NotebookBridge provides 16 CLI subcommands implemented in [../src/notebookbridge/cli/\_\_init\_\_.py](../src/notebookbridge/cli/__init__.py):

### A. Preflight Health Verification (`test-health`)
Verify disk capacity, environment readiness, and necessary binaries before initiating batch jobs:
```bash
uv run notebookbridge test-health --path . --min-disk-gb 1.0
```

### B. Zero-PII Setup & Configuration (`setup`)
Initialize, safely inspect, update, or non-destructively reset `config.json` (preserving `state.json` and `notebooks/`):
```bash
uv run notebookbridge setup --zero-pii
uv run notebookbridge setup --show
uv run notebookbridge setup --reset
```

### C. Context-Aware Resource Recommendations (`recommend`)
Discover and rank related web resources from a topic prompt, local source file, or seed URLs:
```bash
uv run notebookbridge recommend --topic "algorithmic bias" --max-results 5 --json
```

### D. Document Consolidation & Compaction (`consolidate`)
Consolidate raw document JSON payloads and browser bookmarks into word-capped bundles with optional chained exports:
```bash
uv run notebookbridge consolidate \
  --notebook-name research_vault \
  --max-words 500000 \
  --source-file sources_batch.json \
  --bookmarks bookmarks.html \
  --to-disk \
  --to-obsidian \
  --backup-dir ./backups
```

### E. Multi-Notebook Merge (`merge`)
Deduplicate and merge 2+ existing notebook directories or JSON files into a destination notebook with collision and unextractable guards:
```bash
uv run notebookbridge merge \
  --source ./notebooks/alpha \
  --source ./notebooks/beta \
  --dest "Merged Study" \
  --to-disk
```

### F. Per-Notebook Isolated Backup (`backup`)
Back up local notebook sources into isolated `notebooks/<notebook_slug>/` storage and optional Obsidian vault output:
```bash
uv run notebookbridge backup \
  --notebook research_vault \
  --source-dir ./notebooks/research_vault \
  --backup-dir ./backups \
  --to-obsidian
```

### G. Markdown Vault Extraction (`extract-notebook`)
Extract ingested notebooks into structured local Markdown files formatted with front matter and wikilinks:
```bash
uv run notebookbridge extract-notebook \
  --notebook research_vault \
  --output-dir ./extracted_sources \
  --compact \
  --max-words 500000
```

### H. Idempotent State Management (`sync-state`)
Inspect or update mutation checkpoints in `state.json`:
```bash
# Display summary of tracked state entries
uv run notebookbridge sync-state --state-file state.json

# Record or verify an ingested document mutation
uv run notebookbridge sync-state \
  --state-file state.json \
  --source-id doc-001 \
  --content-hash e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 \
  --notebooklm-id nlm_doc_001
```

### I. Telemetry Server (`web-dashboard`)
Launch the standalone **[FastAPI](https://fastapi.tiangolo.com)** WebDashboard and REST ingestion service:
```bash
uv run notebookbridge web-dashboard --host 127.0.0.1 --port 8000
```

### J. Desktop GUI Dispatch (`gui`)
Launch the desktop application or serve the web GUI:
```bash
# Desktop GUI
uv run notebookbridge gui

# Headless web server preview
uv run notebookbridge gui --web --no-browser --host 127.0.0.1 --port 8550
```

### K. Diagnostics & Bug Reporting (`bug-report`)
Generate a PII-scrubbed diagnostic Markdown report and pre-filled GitHub issue URL:
```bash
uv run notebookbridge bug-report \
  --message "Ingestion timed out during large PDF upload" \
  --out bug_report.md
```

### L. Unified System Health Checks (`health`)
Run preflight environment checks and inspect storage and network readiness:
```bash
uv run notebookbridge health
uv run notebookbridge health --json --workspace-dir ~/NotebookBridge
```

### M. Source Library Management (`library`)
Query uncompacted source documents, losslessly prune remote notebooks, delete local sources, and reconcile pending cleanup:
```bash
# List and filter sources
uv run notebookbridge library list --query "distributed" --type markdown
uv run notebookbridge library list --notebook "Research Vault" --json

# Prune sources from a remote notebook and repack bundles losslessly
uv run notebookbridge library prune --notebook "Research Vault" --source-id doc-001 doc-002

# Delete local sources and vacuum unreferenced CAS blobs
uv run notebookbridge library delete --source-id doc-001 --remove-remote

# Reconcile interrupted deletions and vacuum orphaned CAS blobs
uv run notebookbridge library reconcile --notebook "Research Vault"
```

### N. Bidirectional Target Pull (`pull`)
Pull sources from [Google NotebookLM](https://notebooklm.google.com), [Obsidian](https://obsidian.md), [AnythingLLM](https://anythingllm.com), or Local RAG into a chosen Library Folder with 3-way conflict detection:
```bash
# Preview remote pull and 3-way conflict status
uv run notebookbridge pull --target notebooklm --source nb_123 --folder pulled/nlm --dry-run

# Pull from Obsidian vault with conflict resolution and metadata repair
uv run notebookbridge pull --target obsidian --source research_vault --folder pulled/obsidian --conflict-policy keep_both --auto-fix-metadata
```

---

## 4. Automated Watchlist Monitoring & Diff Summaries (watch)

The `watch` subcommand monitors web documentation, RSS feeds, and dynamic URLs for content changes, analyzes diffs, and pushes What's New change summaries into your notebooks:

```bash
# Register a target URL into the watchlist
uv run notebookbridge watch \
  --add https://example.com/docs \
  --title "Product Documentation" \
  --interval 3600 \
  --notebook research_vault

# List all configured watchlist sources
uv run notebookbridge watch --list

# Run an immediate monitoring cycle and generate What's New summaries
uv run notebookbridge watch --run-once --summarize

# Install an operating system background sync schedule (crontab / launchd / schtasks)
uv run notebookbridge watch --install-schedule --schedule-frequency daily

# Check status of the background OS schedule
uv run notebookbridge watch --schedule-status

# Remove a background schedule
uv run notebookbridge watch --uninstall-schedule
```

---

## 5. Headless Automation & Cron Pipeline Example

Below is a complete bash script demonstrating an unattended daily ingestion and monitoring pipeline:

```bash
#!/usr/bin/env bash
set -euo pipefail

cd /opt/notebookbridge

# 1. Run preflight health check
uv run notebookbridge test-health --path . --min-disk-gb 2.0

# 2. Check for updates on monitored documentation sources
uv run notebookbridge watch --run-once --summarize

# 3. Consolidate freshly parsed documents
if [ -f "./sources_batch.json" ]; then
  uv run notebookbridge consolidate \
    --notebook-name production_knowledge \
    --max-words 500000 \
    --source-file ./sources_batch.json
fi

# 4. Extract archive for backup
uv run notebookbridge extract-notebook \
  --notebook production_knowledge \
  --output-dir /var/backups/notebook_markdown \
  --compact
```

---

## 6. Next Steps & Detailed Documentation

- **[USE_CASES_CLI.md](USE_CASES_CLI.md)**: Full [Mermaid](https://mermaid.js.org) sequence diagrams and UC-1/UC-2/UC-3/ST-1..ST-3 CLI flows.
- **[USE_CASE_TRACEABILITY.md](USE_CASE_TRACEABILITY.md)**: Traceability matrix mapping CLI commands to core use cases.
- **[QUICKSTART_GUI.md](QUICKSTART_GUI.md)**: Visual walkthrough for desktop application users.
- **[USER_GUIDE.md](USER_GUIDE.md)**: Complete manual covering all CLI flags, GUI workspaces, and configuration options.
- **[ACCEPTANCE_TESTING.md](ACCEPTANCE_TESTING.md)**: Zero-PII acceptance testing scope and validation instructions.
- **[../README.md](../README.md)**: Main architecture overview and repository navigation.
- **[../CHANGELOG.md](../CHANGELOG.md)**: Release notes and version history.

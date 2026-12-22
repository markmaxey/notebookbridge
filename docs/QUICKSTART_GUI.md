# NotebookBridge Universal GUI: Quick Start Guide

Welcome to the **[Flet](https://flet.dev)**-powered Universal GUI for **NotebookBridge**. This guide walks desktop and non-technical users through downloading, installing, launching, and completing their first ingestion workflow into **[Google NotebookLM](https://notebooklm.google.com)**, **[AnythingLLM](https://anythingllm.com)**, **LocalRAG**, and **[Obsidian](https://obsidian.md) / [Logseq](https://logseq.com)**.

---

## Table of Contents

- [1. Standalone Downloads & Installation](#1-standalone-downloads--installation)
- [2. WSL & Headless Web Fallback (--web)](#2-wsl--headless-web-fallback---web)
- [3. First-Run Guided Walkthrough](#3-first-run-guided-walkthrough)
- [4. Three Primary Use Cases & Settings Overview](#4-three-primary-use-cases--settings-overview)
- [5. Next Steps & Detailed Documentation](#5-next-steps--detailed-documentation)

---

## 1. Standalone Downloads & Installation

NotebookBridge provides single-file standalone executables compiled via **[PyInstaller](https://pyinstaller.org)**, native Linux packages, and disk images on GitHub Releases. Choose the release asset matching your operating system:

| Platform | Package Format | Recommended File | Installation / Launch Instructions |
| :--- | :--- | :--- | :--- |
| **Windows 10 / 11 (x64)** | `.exe` Executable | `notebookbridge-windows-x64.exe` | Double-click to launch the GUI (no Python required). |
| **macOS (Apple Silicon & Intel)** | `.dmg` Disk Image | `notebookbridge-macos.dmg` | Open the `.dmg`, drag `NotebookBridge.app` to Applications, and launch. |
| **Debian / Ubuntu / Linux Mint** | `.deb` Package | `notebookbridge_3.12.0-1_all.deb` | `sudo apt install ./notebookbridge_3.12.0-1_all.deb` |
| **RHEL / Fedora / Rocky Linux** | `.rpm` Package | `notebookbridge-3.12.0-1.x86_64.rpm` | `sudo dnf localinstall notebookbridge-3.12.0-1.x86_64.rpm` |
| **Generic Linux (x86_64)** | Standalone Binary | `notebookbridge-linux-x64` | `chmod +x ./notebookbridge-linux-x64 && ./notebookbridge-linux-x64` |

---

## 2. WSL & Headless Web Fallback (--web)

If you are running inside Windows Subsystem for Linux (WSL / WSL2), an SSH terminal, or a headless Linux server without a native Wayland/X11 display server, pass the `--web` flag to serve the GUI locally in your web browser:

```bash
# Serve Universal GUI locally over HTTP/WebSocket
notebookbridge gui --web --no-browser --host 127.0.0.1 --port 8550
```

Once running, open your preferred web browser to `http://127.0.0.1:8550` to interact with the full desktop interface.

---

## 3. First-Run Guided Walkthrough

Follow this 5-minute visual walkthrough to complete your first ingestion cycle:

### Step 1: Launch the Universal GUI
Launch the standalone desktop application (`flet-desktop`) by double-clicking your downloaded executable or executing:
```bash
notebookbridge gui
```

### Step 2: Minimal Global Setup & One-Time Auth (`Settings & Tools`)
1. On initial launch without a saved `config.json`, **Settings & Tools -> Setup & Preferences** opens automatically.
2. Enter your optional **Profile Name** (no email required upfront), review your workspace/downloads directories, and click **Complete Setup**.
3. When exporting to **Google NotebookLM**, click **Authenticate NotebookLM** in **Diagnostics & Bug Report** (or run `notebookbridge auth`) to capture persistent browser cookies once via **[Playwright](https://playwright.dev)**.

### Step 3: Select Your Input Sources (`UC-1: Import, Process & Export`)
1. Select **Import, Process & Export** in the persistent left navigation rail.
2. In **Step 1: Import**:
   - Click **Files & Folders** and **Browse...** to select PDFs, slide decks, spreadsheets, or Markdown notes.
   - Or choose **Web & Crawl**, **IMAP Email**, **Cloud Storage** (**[Google Drive](https://drive.google.com)**, **[Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage)**, **[Dropbox](https://www.dropbox.com)**), **Bookmarks**, or **YouTube & Podcasts**.
   - Image text is extracted using **[Tesseract](https://github.com/tesseract-ocr/tesseract)** with **[Pillow](https://python-pillow.org)** preprocessing, and uncaptioned media supports optional **[faster-whisper](https://github.com/SYSTRAN/faster-whisper)** transcription.

### Step 4: Preview Cleaning, Deduplication & Target Export
1. In **Step 2: Process**, configure boilerplate stripping, pruning guardrails, and max-word bundling (e.g., 500,000 words per notebook).
2. In **Step 3: Export**, select your destination(s):
   - **Local Disk** (isolated under `notebooks/<notebook_slug>/`)
   - **Obsidian** (export Markdown files with YAML front matter and `[[wikilinks]]`)
   - **Google NotebookLM** (direct browser automation upload)
   - **AnythingLLM** (workspace REST API delivery)
   - **LocalRAG** (local vector store ingest)

### Step 5: Execute & Monitor Progress
1. Click **Run Import, Process & Export**.
2. Observe live stage progress in the unified bottom status bar or open **Settings & Tools -> Activity Log & Metrics** (including **[FastAPI](https://fastapi.tiangolo.com)** `WebDashboard` telemetry).
3. Completed sources and mutations are recorded idempotently in per-notebook `state.json`.

---

## 4. Three Primary Use Cases & Settings Overview

NotebookBridge organizes its desktop interface into 3 Primary Use Cases plus **Settings & Tools** aligned with [`UseCaseDestination`](../src/notebookbridge/gui/state.py):

1. **Import, Process & Export**: 3-step ingestion wizard supporting local files, web crawlers, IMAP email, cloud folders, bookmark checklists, YouTube/podcast media, boilerplate stripping, deduplication, and multi-target export.
2. **Compact a Notebook**: Shrink oversized notebooks via dry-run word-count preview, unextractable source warnings, and confirmed in-place replacement (with automatic backup) or new-notebook creation.
3. **Merge Notebooks**: Combine two or more existing notebooks with duplicate removal, collision guards, and optional target export.
4. **Settings & Tools**: Minimal `config.json` Setup & Preferences (with non-destructive Delete & Recreate), Activity Log & Metrics (`WebDashboard` + System Tray), and Diagnostics & Bug Report (preflight health checks, PII-scrubbed ZIP archive, 1-click GitHub issue URL).

---

## 5. Next Steps & Detailed Documentation

- **[USE_CASES_GUI.md](USE_CASES_GUI.md)**: Diagrammed walkthrough of every GUI use case and `Settings & Tools` view.
- **[QUICKSTART_CLI.md](QUICKSTART_CLI.md)**: Developer quick start for terminal users, headless automation, and `uv`.
- **[USER_GUIDE.md](USER_GUIDE.md)**: Comprehensive reference manual covering all workflows, settings, and integrations.
- **[ACCEPTANCE_TESTING.md](ACCEPTANCE_TESTING.md)**: Offline and live smoke verification procedures.
- **[../README.md](../README.md)**: Project overview, architectural diagrams, and repository navigation.
- **[../CHANGELOG.md](../CHANGELOG.md)**: Release notes and version history.

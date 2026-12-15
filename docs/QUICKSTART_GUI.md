# NotebookBridge Universal GUI: Quick Start Guide

Welcome to the **[Flet](https://flet.dev)**-powered Universal GUI for **NotebookBridge**. This guide walks desktop and non-technical users through downloading, installing, launching, and completing their first ingestion workflow into **[Google NotebookLM](https://notebooklm.google.com)**, **[AnythingLLM](https://anythingllm.com)**, **LocalRAG**, and **[Obsidian](https://obsidian.md) / [Logseq](https://logseq.com)**.

---

## Table of Contents

- [1. Standalone Downloads & Installation](#1-standalone-downloads--installation)
- [2. WSL & Headless Web Fallback (--web)](#2-wsl--headless-web-fallback---web)
- [3. First-Run Guided Walkthrough](#3-first-run-guided-walkthrough)
- [4. Six Affinity Workspaces Overview](#4-six-affinity-workspaces-overview)
- [5. Next Steps & Detailed Documentation](#5-next-steps--detailed-documentation)

---

## 1. Standalone Downloads & Installation

NotebookBridge provides single-file standalone executables compiled via **[PyInstaller](https://pyinstaller.org)**, native Linux packages, and disk images on GitHub Releases. Choose the release asset matching your operating system:

| Platform | Package Format | Recommended File | Installation / Launch Instructions |
| :--- | :--- | :--- | :--- |
| **Windows 10 / 11 (x64)** | `.exe` Executable | `notebookbridge-windows-x64.exe` | Double-click to launch the GUI (no Python required). |
| **macOS (Apple Silicon & Intel)** | `.dmg` Disk Image | `notebookbridge-macos.dmg` | Open the `.dmg`, drag `NotebookBridge.app` to Applications, and launch. |
| **Debian / Ubuntu / Linux Mint** | `.deb` Package | `notebookbridge_3.7.1-1_all.deb` | `sudo apt install ./notebookbridge_3.7.1-1_all.deb` |
| **RHEL / Fedora / Rocky Linux** | `.rpm` Package | `notebookbridge-3.7.1-1.x86_64.rpm` | `sudo dnf localinstall notebookbridge-3.7.1-1.x86_64.rpm` |
| **Generic Linux (x86_64)** | Standalone Binary | `notebookbridge-linux-x64` | `chmod +x ./notebookbridge-linux-x64 && ./notebookbridge-linux-x64` |

---

## 2. WSL & Headless Web Fallback (--web)

If you are running inside Windows Subsystem for Linux (WSL / WSL2), an SSH terminal, or a headless Linux server without a native Wayland/X11 display server, pass the `--web` flag to serve the GUI locally in your web browser:

```bash
# Serve Universal GUI locally over HTTP/WebSocket
notebookbridge gui --web --no-browser --host 127.0.0.1 --port 8550
```

Once running, open your preferred web browser to `http://127.0.0.1:8550` to interact with the full 6-workspace desktop interface.

---

## 3. First-Run Guided Walkthrough

Follow this 5-minute visual walkthrough to complete your first ingestion cycle:

### Step 1: Launch the Universal GUI
Launch the application by double-clicking your downloaded executable or executing:
```bash
notebookbridge gui
```

### Step 2: One-Time Google NotebookLM Authentication
1. Navigate to the **Setup & Presets** workspace (first icon in the left navigation rail).
2. Click **Authenticate NotebookLM** (or open **Preflight & Diagnostics** in **State, Settings & Diagnostics**).
3. A managed **[Playwright](https://playwright.dev)** browser window opens. Log in to your Google Account once.
4. Your authenticated session cookies are saved securely to your local user data profile for future automated, unattended runs.

### Step 3: Select Your Input Sources
1. Switch to the **Sources & Discovery** workspace.
2. In the **Local & Cloud** or **Source Checklist** tabs:
   - Click **Browse Scan Dir** to select a folder containing PDFs, slide decks, spreadsheets, or Markdown notes.
   - Or paste web URLs into **Web Crawl & IMAP** for dynamic JavaScript extraction.
   - Supported cloud adapters also allow pulling from **[Google Drive](https://drive.google.com)**, **[Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage)**, and **[Dropbox](https://www.dropbox.com)**.
   - Image text is automatically extracted using **[Tesseract](https://github.com/tesseract-ocr/tesseract)** with **[Pillow](https://python-pillow.org)** preprocessing.

### Step 4: Preview Cleaning & Compaction
1. Switch to the **Process & Targets** workspace.
2. Review the **Clean, Prune & Cluster** tab to observe automated boilerplate removal.
3. In **Compact & Merge**, verify that large document sets are consolidated into word-budget bundles (e.g., 500,000 words per notebook).
4. In **Targets & Webhooks**, select your destination:
   - **Google NotebookLM** (direct browser automation upload)
   - **AnythingLLM** (workspace REST API delivery)
   - **LocalRAG** (local vector store ingest)
   - **Obsidian** (export Markdown files with front matter and wikilinks)

### Step 5: Start Ingestion & Monitor Progress
1. Click **Start Ingestion Pipeline**.
2. Switch to the **Monitor & Extract** workspace to observe live progress counters, active document stages, and checkpoint state.
3. Completed sources and mutations are recorded idempotently in `state.json`.

---

## 4. Six Affinity Workspaces Overview

NotebookBridge organizes its features into 6 workspaces aligned with [`WorkspaceName`](../src/notebookbridge/gui/state.py):

1. **Setup & Presets**: Guided setup wizard, Chrome/Firefox bookmark import, share-link preset decoding, credential vault, and interactive session auth.
2. **Sources & Discovery**: Local document scanning (PDF, DOCX, PPTX, XLSX, HTML, images), cloud scrapers, dynamic web crawlers, IMAP email sync, OCR, and optional audio transcription using **[faster-whisper](https://github.com/SYSTRAN/faster-whisper)**.
3. **Process & Targets**: HTML boilerplate stripping, content-loss-guarded pruning, semantic clustering, notebook compaction, and multi-target delivery.
4. **Audio Studio**: Programmatic NotebookLM Audio Overview generation with host focus prompts, local MP3/WAV + transcript downloads, and citation lineage tracking.
5. **Monitor & Extract**: Real-time progress monitoring, **[FastAPI](https://fastapi.tiangolo.com)** WebDashboard telemetry, session checkpoint recovery (`session_checkpoint.json`), system tray scheduling, and local Markdown extraction.
6. **State, Settings & Diagnostics**: Atomic state inspection (`state.json`), PII-scrubbed config export/import, preflight health verification, contextual help modal, and 1-click bug reporting.

---

## 5. Next Steps & Detailed Documentation

- **[QUICKSTART_CLI.md](QUICKSTART_CLI.md)**: Developer quick start for terminal users, headless automation, and `uv`.
- **[USER_GUIDE.md](USER_GUIDE.md)**: Comprehensive reference manual covering all workspaces, settings, and workflows.
- **[ACCEPTANCE_TESTING.md](ACCEPTANCE_TESTING.md)**: Offline and live smoke verification procedures.
- **[../README.md](../README.md)**: Project overview, architectural diagrams, and repository navigation.
- **[../CHANGELOG.md](../CHANGELOG.md)**: Release notes and version history.

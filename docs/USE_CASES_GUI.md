# NotebookBridge Desktop GUI Use-Case Guide

This guide walks through every workflow in the standalone [Flet](https://flet.dev) desktop application (`notebookbridge-gui` / `notebookbridge gui`), structured around **3 Primary Use Cases** (`UC-1`–`UC-3`) and the **`Settings & Tools`** menu (`ST-1`–`ST-3`) defined in [ADR 16](adr/0016-use-case-driven-desktop-gui-and-cli-parity.md).

## Table of Contents

- [1. Desktop Window Launch & Navigation Overview](#1-desktop-window-launch--navigation-overview)
- [2. Add & Sync Sources (3-Screen Wizard)](#2-add--sync-sources-3-screen-wizard)
- [3. Source Library](#3-source-library)
- [4. Compact a Notebook](#4-compact-a-notebook)
- [5. Merge Notebooks](#5-merge-notebooks)
- [6. Settings & Tools (Preferences, Activity, Diagnostics)](#6-settings--tools-preferences-activity-diagnostics)

---

## 1. Desktop Window Launch & Navigation Overview

Launching `notebookbridge-gui` opens a native standalone desktop window via `flet-desktop` (`--web` is used only in headless/WSL environments or when explicitly requested). On launch, the app opens directly into **Add & Sync Sources** (Destination 1).

```mermaid
flowchart TB
    Launch["Launch notebookbridge-gui"] --> Shell["Standalone Desktop Window<br/>(Persistent Sidebar NavigationRail)"]

    subgraph PrimarySidebar["5 Primary Destinations"]
        D1["Add & Sync Sources"]
        D2["Source Library"]
        D3["Compact a Notebook"]
        D4["Merge Notebooks"]
        D5["Settings & Tools"]
    end

    subgraph FooterMenu["Sidebar Footer"]
        Badge["Active Profile Badge<br/>(Anonymous or Named)"]
    end

    Shell --> PrimarySidebar
    Shell --> FooterMenu
```

| Destination / Tool | Navigation Entry | Key Controls & Options | Canonical Feature Spec |
| :--- | :--- | :--- | :--- |
| **Add & Sync Sources** | Sidebar: *Add & Sync Sources* | 3-screen wizard (Sources, Clean/Compact/Verify, Library Folder & Multi-Target Sync), Max Words, Deduplication, Auto-Update Schedule | [uc_import_process_export_e2e.feature](../tests/features/e2e/uc_import_process_export_e2e.feature) |
| **Source Library** | Sidebar: *Source Library* | Cross-notebook source search, date/type filtering, staging management, and selection into Add & Sync Sources | [gui_theme_and_navigation.feature](../tests/features/setup_presets/gui_theme_and_navigation.feature) |
| **Compact a Notebook** | Sidebar: *Compact a Notebook* | Source Notebook selector, Dry-Run Preview, Replace Original In-Place (`confirm` + local backup) vs. Create New Compacted Notebook, Unextractable Items Warning | [uc_compact_notebook_e2e.feature](../tests/features/e2e/uc_compact_notebook_e2e.feature) |
| **Merge Notebooks** | Sidebar: *Merge Notebooks* | Multi-select Source Notebooks (`2+`), Destination Name & Collision Guard (`--allow-overwrite`), Deduplication, Optional Obsidian/Cloud Export | [uc_merge_notebooks_e2e.feature](../tests/features/e2e/uc_merge_notebooks_e2e.feature) |
| **Settings & Tools** | Sidebar: *Settings & Tools* | Minimal setup (optional `Profile Name`, writable directories), Non-Destructive Reset, Live progress & `WebDashboard`, System Health Check, Bug Report | [uc_settings_tools_e2e.feature](../tests/features/e2e/uc_settings_tools_e2e.feature) |

---

<a id="uc1-import-export"></a>
<a id="update-notebook"></a>
<a id="add-sync-sources"></a>
## 2. Add & Sync Sources (3-Screen Wizard)

**Canonical E2E Spec:** [uc_import_process_export_e2e.feature](../tests/features/e2e/uc_import_process_export_e2e.feature)

Every source gathering, cleaning, local disk staging, and multi-target export journey flows sequentially through three progressive cards inside one screen:

1. **Step 1 — Import:** Gather local files/folders (`PDF`, `DOCX`, `PPTX`, `XLSX`, `HTML`, `MD`, images via [Tesseract](https://github.com/tesseract-ocr/tesseract) + [Pillow](https://python-pillow.org)), web URLs/crawls/RSS, browser bookmarks (folder/item checklist with `Select All` / `Deselect All`), [Google Drive](https://drive.google.com) / [Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage) / [Dropbox](https://www.dropbox.com), YouTube videos/playlists & podcasts (local [faster-whisper](https://github.com/SYSTRAN/faster-whisper) STT or passthrough), IMAP email (prompted Just-In-Time), *Discover Similar Resources*, and 1+ existing [Google NotebookLM](https://notebooklm.google.com) notebooks.

---

<a id="source-library"></a>
## 3. Source Library

The Source Library provides a consolidated view of all discovered and ingested knowledge sources across notebooks with real-time filtering, content previews, and direct staging into the Add & Sync Sources workflow.
2. **Step 2 — Process:** Strip web boilerplate, deduplicate paragraphs, pack word-capped bundles, and persist strictly under `notebooks/<notebook_slug>/` with isolated `state.json`.
3. **Step 3 — Export:** Choose **0** (*Keep on Disk Only*), **1**, or **multiple** destinations simultaneously: **Google NotebookLM**, [Obsidian](https://obsidian.md) / [Logseq](https://logseq.com) (`<vault>/<notebook_slug>/`), [AnythingLLM](https://anythingllm.com) / LocalRAG, or Cloud Storage Backup, plus optional OS-scheduled auto-updates (`Auto-Update Schedule`). Unconfigured credentials/folders prompt Just-In-Time only when selected.

```mermaid
flowchart LR
    subgraph Step1["Step 1: Import"]
        S1A["Files, URLs & Crawls"]
        S1B["Bookmarks Checklist<br/>(Select All / Per-Item)"]
        S1C["Cloud, Media, IMAP (JIT)<br/>Discover & Notebooks"]
    end

    subgraph Step2["Step 2: Process (Isolated Disk)"]
        P1["Boilerplate Scrub + Dedup"]
        P2["notebooks/<notebook_slug>/<br/>+ Scoped state.json"]
    end

    subgraph Step3["Step 3: Export (0, 1, or N Targets)"]
        E0["0 Targets: Keep on Disk Only"]
        E1["Google NotebookLM (JIT Auth)"]
        E2["Obsidian Vault<br/>(<vault>/<notebook_slug>/)"]
        E3["AnythingLLM / LocalRAG (JIT API)"]
        E4["Cloud Backup + OS Schedule"]
    end

    Step1 --> Step2 --> Step3
```

---

<a id="uc2-compact"></a>
<a id="compact-notebook"></a>
## 4. Compact a Notebook

**Canonical E2E Spec:** [uc_compact_notebook_e2e.feature](../tests/features/e2e/uc_compact_notebook_e2e.feature)

Shrinks an oversized notebook safely without silent source deletion or lost unextractable items:

1. Select an existing notebook and click **Dry-Run Preview** to inspect projected word and bundle reductions plus any unextractable items (e.g., locked PDFs or audio overviews) and content-loss guardrail checks.
2. Choose either:
   - **Replace Original Notebook Resources In-Place:** Requires explicit confirmation and saves a timestamped local backup before replacing extractable remote bundles (preserving unextractable items untouched).
   - **Create New Compacted Notebook:** Leaves the original notebook untouched and displays a clear warning listing every unextractable item that remains only in the original notebook.

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant GUI as UC-2 Compact a Notebook
    participant Eng as SingleNotebookCompactionEngine
    participant Target as TargetProvider

    User->>GUI: Select Notebook & Click Dry-Run Preview
    GUI->>Target: list_sources(notebook_id)
    Target-->>GUI: Extractable + Unextractable Items
    GUI->>Eng: compact_notebook(dry_run=True)
    Eng-->>GUI: Projected Savings and Guardrail Status
    alt User Chooses Replace In-Place (Confirmed)
        User->>GUI: Confirm Replace In-Place
        GUI->>Eng: create_local_backup() and Two-Phase Replace
        Eng->>Target: Upload Compacted Bundles and Prune Extractable IDs
    else User Chooses New Compacted Notebook
        GUI-->>User: Warn listing unextractable items remaining in original
        User->>GUI: Confirm New Notebook Name
        GUI->>Target: Provision New Notebook and Upload Compacted Bundles
    end
```

---

<a id="uc3-merge"></a>
<a id="merge-notebooks"></a>
## 5. Merge Notebooks

**Canonical E2E Spec:** [uc_merge_notebooks_e2e.feature](../tests/features/e2e/uc_merge_notebooks_e2e.feature)

Unifies 2+ existing notebooks onto isolated local disk storage, deduplicates shared paragraphs, warns on unextractable items, guards against accidental overwrites when targeting an existing destination name, and exports to a unified notebook plus optional Obsidian Vault or Cloud Storage Backup.

```mermaid
flowchart LR
    N1["Source Notebook 1"] --> Ext["Extract onto Isolated Disk<br/>+ Warn Unextractable Items"]
    N2["Source Notebook 2+"] --> Ext
    Ext --> Dedup["Deduplicate & Re-Pack Bundles"]
    Dedup --> Guard{"Destination Exists?"}
    Guard -->|No| Create["Create New Destination Notebook"]
    Guard -->|Yes| Confirm["Prompt Explicit Overwrite Confirmation"]
    Confirm --> Write["Upload Merged Bundles + Optional Obsidian/Cloud Export"]
    Create --> Write
```

---

<a id="settings-tools"></a>
## 6. Settings & Tools (Preferences, Activity, Diagnostics)

**Canonical E2E Spec:** [uc_settings_tools_e2e.feature](../tests/features/e2e/uc_settings_tools_e2e.feature)

Operational and troubleshooting controls remain cleanly separated from primary workflows inside **`Settings & Tools`**:

- **ST-1 — Setup & Preferences:** Minimal `config.json` setup (writable OS folder defaults, optional/blank `Profile Name` or 1-click anonymous profile, default export target, zero mandatory upfront email), plain-English labels with `?` tooltips, incomplete-setup/exit impact warnings, non-destructive **Delete & Recreate Setup** (preserving `state.json` and `notebooks/`), and **Team Vault / RBAC / Preset Sharing** collapsed under *Advanced*.
- **ST-2 — Activity Log & Metrics:** Live progress stream, job history, and optional [FastAPI](https://fastapi.tiangolo.com) `WebDashboard` launcher.
- **ST-3 — Diagnostics & Bug Report:** Preflight disk/browser health check, sync state inspector/retry, PII-scrubbed `diagnostics.zip` exporter, and 1-click GitHub bug report generator.

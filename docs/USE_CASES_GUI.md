# NotebookBridge Desktop GUI Use-Case Guide

This guide walks through every workflow in the standalone [Flet](https://flet.dev) desktop application (`notebookbridge-gui` / `notebookbridge gui`), structured around the **5 Primary Workflows** defined in [ADR 16](adr/0016-use-case-driven-desktop-gui-and-cli-parity.md) and [ADR 17](adr/0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md). For quick plain-English help from the in-app **Help** button or `(i)` tooltips, see [HELP_GUI.md](HELP_GUI.md).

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

**Canonical E2E Spec:** [uc_import_process_export_e2e.feature](../tests/features/e2e/uc_import_process_export_e2e.feature) · [wizard_navigation_and_scroll.feature](../tests/features/e2e/wizard_navigation_and_scroll.feature)

Every source gathering, lossless compaction, local Source Library archival, and multi-target sync journey flows through **3 standalone screens** with persistent `Back` / `Next` sticky footers (and no default `"Active Notebook"` or `"NotebookBridge Sync"` lock-in):

1. **Screen 1 — Choose Sources:** Pick one source category at a time from a single-select wrapped pill bar (keeping staged items additive across switches): **Local Files & Folders** (`PDF`, `DOCX`, `PPTX`, `XLSX`, `HTML`, `MD`, images via [Tesseract](https://github.com/tesseract-ocr/tesseract) + [Pillow](https://python-pillow.org) with automatic OCR on scanned PDFs and [Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage) cloud-placeholder awareness), **URL** (non-blocking background crawl with enforced `robots.txt` and live progress), **Browser Bookmarks** (nested folder hierarchy unselected by default, Depth-0 crawl), **Cloud Drives** (interactive folder browser & recursive scan for [Google Drive](https://drive.google.com), OneDrive, and [Dropbox](https://www.dropbox.com)), **YouTube & Podcasts** (zero-key public search, 1-source-per-video playlist expansion, unified Description + Transcript via Google-preferred Transcription Waterfall), **IMAP Email**, **Discover Similar** (preview-before-stage checklist), and **Import from NotebookLM, Obsidian & Connected Apps** (live [Google NotebookLM](https://notebooklm.google.com) / target picker). Inspect staged items in the collapsible origin-grouped **Staged Sources** tree and **Content Preview** pane before clicking **Next: Clean & Inspect**.
2. **Screen 2 — Clean, Compact & Inspect:** Strip web boilerplate, deduplicate paragraphs, set `Max words per bundle`, click **Build & Verify Bundles** to run deterministic lossless round-trip verification (`uncompact(compact(docs)) == docs`), expand optional verification metrics, and read every compacted bundle (`Bundle 1 .. N`) in the **Multi-Bundle Markdown Reader** before advancing via **Next: Choose Destinations & Sync**.
3. **Screen 3 — Choose Destinations & Sync:** Choose a target-agnostic **Source Library Destination Folder** (`Library Folder` dropdown or custom subfolder), select **Ingestion Mode** (`Full Sync`, `Incremental`, `Dry Run Only`), choose **0**, **1**, or **multiple** targets simultaneously (**Source Library Only**, **Google NotebookLM** with live JIT notebook picker & inline creation, [Obsidian](https://obsidian.md) / [Logseq](https://logseq.com), [AnythingLLM](https://anythingllm.com), **Local RAG**, or **Cloud Storage Backup** + OS schedule), run **Pre-Update Metadata Audit**, and execute **Sync to Targets**. See [Target Import & Export Guide](TARGET_IMPORT_EXPORT_GUIDE.md) for target-by-target push and pull workflows.

```mermaid
flowchart LR
    subgraph Screen1["Screen 1: Choose Sources"]
        S1A["Single-Select Source Switcher"]
        S1B["OneDrive, OCR, Bookmarks, Media & Cloud"]
        S1C["Origin-Grouped Tree & Content Preview"]
    end

    subgraph Screen2["Screen 2: Clean, Compact & Inspect"]
        P1["Boilerplate Scrub + Dedup"]
        P2["Build & Verify Bundles<br/>(Lossless Round-Trip)"]
        P3["Multi-Bundle Reader (1..N)"]
    end

    subgraph Screen3["Screen 3: Choose Destinations & Sync"]
        E0["Library Folder + Ingestion Mode"]
        E1["Google NotebookLM (JIT Picker + Auth)"]
        E2["Obsidian Vault / Local RAG / AnythingLLM"]
        E3["Cloud Backup + Metadata Audit"]
    end

    Screen1 --> Screen2 --> Screen3
```

---

<a id="source-library"></a>
## 3. Source Library

The **Source Library** provides a target-agnostic catalog of all uncompacted local Markdown sources across Library Folders (tracked in `sync_ledger.json`), featuring real-time search, date/type/notebook filtering, **Stage Selected Sources**, and safe delete with CAS blob vacuuming (paired with **Import from NotebookLM, Obsidian & Connected Apps** in **Add & Sync Sources** Screen 1 and bidirectional `notebookbridge pull` from Google NotebookLM, Obsidian, AnythingLLM, or Local RAG).

---

<a id="uc2-compact"></a>
<a id="compact-notebook"></a>
## 4. Compact a Notebook

**Canonical E2E Spec:** [uc_compact_notebook_e2e.feature](../tests/features/e2e/uc_compact_notebook_e2e.feature) · [gui_notebooklm_preview_and_issues.feature](../tests/features/e2e/gui_notebooklm_preview_and_issues.feature)

Shrinks an oversized notebook safely without silent source deletion or lost unextractable items:

1. Select an existing notebook and click **Dry-Run Preview** (or **Preview & Confirm**) to inspect projected word and bundle reductions, unextractable items (e.g., locked PDFs or audio overviews), and content-loss guardrail checks before committing.
2. Choose either:
   - **Replace Original Notebook Resources In-Place:** Requires explicit confirmation inside **Preview & Confirm** and saves a timestamped local backup before replacing extractable remote bundles (preserving unextractable items untouched).
   - **Create New Compacted Notebook:** Leaves the original notebook untouched, prompts for explicit overwrite confirmation if the target name exists, and displays a clear warning listing every unextractable item that remains only in the original notebook.

```mermaid
sequenceDiagram
    autonumber
    actor User
    participant GUI as Compact a Notebook View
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

Unifies 2+ existing notebooks onto target-agnostic local Source Library folders, deduplicates shared paragraphs, cleans up removable/deleted source items, warns on unextractable items, opens **Preview & Confirm** to guard against accidental overwrites when targeting an existing destination name, and exports to a unified notebook plus optional Obsidian Vault or Cloud Storage Backup.

```mermaid
flowchart LR
    N1["Source Notebook 1"] --> Ext["Extract to Source Library<br/>+ Warn Unextractable Items"]
    N2["Source Notebook 2+"] --> Ext
    Ext --> Dedup["Deduplicate & Re-Pack Bundles"]
    Dedup --> Preview["Preview & Confirm Modal"]
    Preview --> Guard{"Destination Exists?"}
    Guard -->|No| Create["Create New Destination Notebook"]
    Guard -->|Yes| Confirm["Prompt Explicit Overwrite Confirmation"]
    Confirm --> Write["Upload Merged Bundles + Optional Obsidian/Cloud Export"]
    Create --> Write
```

---

<a id="settings-tools"></a>
## 6. Settings & Tools (Preferences, Activity, Diagnostics)

**Canonical E2E Spec:** [uc_settings_tools_e2e.feature](../tests/features/e2e/uc_settings_tools_e2e.feature) · [unified_connections_auth.feature](../tests/features/setup_presets/unified_connections_auth.feature)

Operational, authentication, and troubleshooting controls remain cleanly separated inside **`Settings & Tools`**:

- **Setup & Preferences:** Minimal `config.json` setup (writable OS folder defaults, optional/blank `Profile Name` or 1-click anonymous profile, default export target, zero mandatory upfront email), plain-English labels with `?` tooltips, incomplete-setup/exit impact warnings, non-destructive **Delete & Recreate Setup** (preserving `state.json` and `source_library/`), and **Team Vault / RBAC / Preset Sharing** collapsed under *Advanced*.
- **Connections & Auth:** Unified status registry with 1-click sign-in and auto-detected OS cloud folders for [Google Drive](https://drive.google.com), [Dropbox](https://www.dropbox.com), [Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage), Google NotebookLM, AnythingLLM, and Obsidian.
- **Activity Log & Metrics:** Live progress stream, job history, and optional [FastAPI](https://fastapi.tiangolo.com) `WebDashboard` launcher.
- **Diagnostics & Bug Report:** Preflight disk/browser health check, sync state inspector/retry, PII-scrubbed `diagnostics.zip` exporter, and persistent global error banner with **Dismiss**, **Technical Details**, and 1-click **`Create GitHub Issue`** modal.

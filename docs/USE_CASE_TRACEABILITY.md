# Capability & Feature to Use-Case Traceability Matrix

## Table of Contents

- [Use-Case Traceability Overview](#use-case-traceability-overview)
- [Primary Use Cases & Internal Helpers](#primary-use-cases--internal-helpers)
- [Capability-to-Use-Case Mapping (Cap 0–32)](#capability-to-use-case-mapping-cap-032)

## Use-Case Traceability Overview

Every active Capability (`0`–`32`) and Feature in NotebookBridge is driven directly or indirectly by one of **3 Primary Use Cases** (`UC-1`–`UC-3`), an internal `Settings & Tools` helper (`ST-1`–`ST-3`), or a cross-cutting reliability, security, and packaging foundation supporting all use cases ([ADR 16](adr/0016-use-case-driven-desktop-gui-and-cli-parity.md)).

```mermaid
flowchart LR
    subgraph PrimaryUC["Primary User Use Cases"]
        UC1["UC-1: Import, Process and Export"]
        UC2["UC-2: Compact a Notebook"]
        UC3["UC-3: Merge Notebooks"]
    end

    subgraph InternalTools["Settings and Tools Menu"]
        ST1["ST-1: Setup and Preferences (config.json + JIT)"]
        ST2["ST-2: Activity Log and Metrics"]
        ST3["ST-3: Diagnostics and Bug Report"]
    end

    subgraph Capabilities["Repository Capabilities 0-32"]
        Ingest["Step 1 Import: Files, URLs, Bookmarks, Media, Cloud, IMAP, Recommender, Notebooks (Cap 0-3, 6, 11-13, 15, 16.2, 27, 30)"]
        Out["Steps 2-3 Process and Export: Clean, Dedup, Disk, Obsidian, NotebookLM, Cloud Backup (Cap 0-3, 9, 11, 20.3)"]
        Comp["Compact Existing Notebook: Replace or New (Cap 9, 12.5, 16.3, 20.1, 30.2)"]
        Merge["Merge Existing Notebooks (Cap 12.2, 16.1, 31.1)"]
        Ops["Wizard, Tray, WebDashboard, Diagnostics, Bug Report (Cap 0.2, 2.3-2.4, 3.1-3.2, 5, 7, 11.6, 12.4, 18, 19.3, 24-25, 32)"]
        Found["Cross-Cutting: State, Retries, Targets, Security, CI, Docs (Cap 0-1, 8, 10-11, 17, 19-22, 26, 28-29, 31-32)"]
    end

    Ingest --> UC1
    Out --> UC1
    Comp --> UC2
    Merge --> UC3
    Ops --> ST1
    Ops --> ST2
    Ops --> ST3
    Found --> PrimaryUC
    Found --> InternalTools
```

## Primary Use Cases & Internal Helpers

| ID | Name | Role | GUI Entry | Primary CLI Command(s) | E2E Feature Spec |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **UC-1** | **Update Notebook** | Primary Destination (*3-Step Pipeline*) | Sidebar: *Update Notebook* | `notebookbridge consolidate` (with `--bookmarks`, `--to-disk`, `--to-obsidian`, `--backup-dir`), `notebookbridge recommend`, `notebookbridge extract-notebook`, `notebookbridge backup`, `notebookbridge watch` | [uc_import_process_export_e2e.feature](../tests/features/e2e/uc_import_process_export_e2e.feature) |
| **UC-1b** | **Source Library** | Primary Destination | Sidebar: *Source Library* | `notebookbridge source-library` (cross-notebook source search, filter, and staging) | [gui_theme_and_navigation.feature](../tests/features/setup_presets/gui_theme_and_navigation.feature) |
| **UC-2** | **Compact a Notebook** | Primary Use Case | Sidebar: *Compact a Notebook* | `notebookbridge consolidate --compact` | [uc_compact_notebook_e2e.feature](../tests/features/e2e/uc_compact_notebook_e2e.feature) |
| **UC-3** | **Merge Notebooks** | Primary Use Case | Sidebar: *Merge Notebooks* | `notebookbridge merge` | [uc_merge_notebooks_e2e.feature](../tests/features/e2e/uc_merge_notebooks_e2e.feature) |
| **ST-1** | **Setup & Preferences** | Settings & Tools Menu | *Settings & Tools* → *Setup & Preferences* | `notebookbridge setup`, `notebookbridge auth` | [uc_settings_tools_e2e.feature](../tests/features/e2e/uc_settings_tools_e2e.feature) |
| **ST-2** | **Activity Log & Metrics** | Settings & Tools Menu | *Settings & Tools* → *Activity Log & Metrics* | `notebookbridge web-dashboard` | [uc_settings_tools_e2e.feature](../tests/features/e2e/uc_settings_tools_e2e.feature) |
| **ST-3** | **Diagnostics & Bug Report** | Settings & Tools Menu | *Settings & Tools* → *Diagnostics & Bug Report* | `notebookbridge test-health`, `notebookbridge sync-state`, `notebookbridge bug-report` | [uc_settings_tools_e2e.feature](../tests/features/e2e/uc_settings_tools_e2e.feature) |

## Capability-to-Use-Case Mapping (Cap 0–32)

| Capability | Scope Summary | Classification | Driven By Use Case(s) | Feature Traceability Link |
| :--- | :--- | :--- | :--- | :--- |
| **Cap 0** | Consolidation, `state.json`, preflight PII validation, ethical crawling (`robots.txt`), CLI dispatcher | Direct + Foundation | **UC-1**, **ST-3**, All CLI | [tests/features/README.md](../tests/features/README.md) |
| **Cap 1** | Retries, atomic checkpoints, [Playwright](https://playwright.dev) gateway, dynamic JS scraper | Direct + Foundation | **UC-1**, **UC-2**, **UC-3**, All Remote Targets | [tests/features/README.md](../tests/features/README.md) |
| **Cap 2** | Multi-format parsers, [Obsidian](https://obsidian.md) export, setup wizard, help linker, IMAP, [Tesseract](https://github.com/tesseract-ocr/tesseract) OCR | Direct + Helper | **UC-1**, **ST-1** | [tests/features/README.md](../tests/features/README.md) |
| **Cap 3** | PII-free diagnostics, system tray scheduler, [PyInstaller](https://pyinstaller.org) CI, source inspector, cloud sync, web clipper, E2E | Direct + Helper + Foundation | **UC-1**, **ST-2**, **ST-3** | [tests/features/README.md](../tests/features/README.md) |
| **Cap 4** | Legacy local vector/RAG models & search | Retired / Superseded | Superseded by Cap 10 ([ADR 12](adr/0012-vector-embeddings-web-dashboard.md)) | [tests/features/README.md](../tests/features/README.md) |
| **Cap 5** | Async [FastAPI](https://fastapi.tiangolo.com) `WebDashboard`, WebSockets stream, benchmarks | Internal Helper | **ST-2** | [tests/features/README.md](../tests/features/README.md) |
| **Cap 6** | Media transcripts, table extraction *(SQLite vector store retired)* | Direct Use Case | **UC-1** | [tests/features/README.md](../tests/features/README.md) |
| **Cap 7** | Hardened async event hub, system metrics router | Internal Helper | **ST-2** | [tests/features/README.md](../tests/features/README.md) |
| **Cap 8** | Atomic state persistence, subprocess execution guard | Cross-Cutting Foundation | All Use Cases (**UC-1**–**UC-3**, **ST-1**–**ST-3**) | [tests/features/README.md](../tests/features/README.md) |
| **Cap 9** | Boilerplate scrubber, cross-run deduplication, bundle capacity optimizer | Direct Use Case | **UC-1**, **UC-2** | [tests/features/README.md](../tests/features/README.md) |
| **Cap 10** | Removal of local vector DB / RAG pipeline | Retired / Cleanup | Superseded scope ([ADR 12](adr/0012-vector-embeddings-web-dashboard.md)) | [tests/features/README.md](../tests/features/README.md) |
| **Cap 11** | Multi-target providers ([Google NotebookLM](https://notebooklm.google.com), [AnythingLLM](https://anythingllm.com)), zero-PII acceptance, bookmarks, cloud scrapers, bug reporter, packaging, presets | Direct + Helper + Foundation | **UC-1**, **ST-1**, **ST-3**, All Releases | [tests/features/README.md](../tests/features/README.md) |
| **Cap 12** | Recursive crawler, topic clustering, webhook relay, encrypted Team Vault, pruning/compaction, session recovery | Direct + Helper + Foundation | **UC-1**, **UC-2**, **ST-1** (*Advanced*), All Long Runs | [tests/features/README.md](../tests/features/README.md) |
| **Cap 13** | Web resource discovery checklist, redundancy/paragraph deduplication | Direct Use Case | **UC-1** (*Discover Similar*), **UC-2** | [tests/features/README.md](../tests/features/README.md) |
| **Cap 14** | Legacy GUI `Audio Studio` (podcast overview generation & citation lineage) | Retired from GUI | Removed from GUI per [ADR 16](adr/0016-use-case-driven-desktop-gui-and-cli-parity.md) | [tests/features/README.md](../tests/features/README.md) |
| **Cap 15** | GUI storage folders, multi-platform media/playlist ingestion, STT fallback, enriched metadata | Direct + Helper | **UC-1**, **ST-1** | [tests/features/README.md](../tests/features/README.md) |
| **Cap 16** | Multi-notebook consolidation/merge, contextual resource recommender, single-notebook compaction | Direct Use Case | **UC-1** (*Discover Similar* & *Multi-Notebook Aggregation*), **UC-2**, **UC-3** | [tests/features/README.md](../tests/features/README.md) |
| **Cap 17** | Hybrid CLI/live E2E smoke test suite | Cross-Cutting Foundation | All Use Cases | [tests/features/README.md](../tests/features/README.md) |
| **Cap 18** | Visual setup wizard, zero-PII generator, system tray live monitor | Direct + Helper | **UC-1**, **ST-1**, **ST-2** | [tests/features/README.md](../tests/features/README.md) |
| **Cap 19** | Batch scale suite, multi-backend contracts, fast preflight health check, live canary | Cross-Cutting + Helper | **ST-3**, All Target Use Cases | [tests/features/README.md](../tests/features/README.md) |
| **Cap 20** | Content loss guardrail, playlist selection, local notebook extractor, non-NotebookLM mocks, selector resilience | Direct + Foundation | **UC-1**, **UC-2**, All Remote Targets | [tests/features/README.md](../tests/features/README.md) |
| **Cap 21** | Parallel worker pool, payload cache, streaming compactor | Cross-Cutting Foundation | **UC-1**, **UC-2**, **UC-3** | [tests/features/README.md](../tests/features/README.md) |
| **Cap 22** | Dependency CVE audit, AST security gate, CI vulnerability gate | Cross-Cutting Foundation | All Use Cases & Releases | [tests/features/README.md](../tests/features/README.md) |
| **Cap 23** | Planned `CustomTkinter` desktop shell | Retired / Superseded | Superseded by Cap 24/25 ([ADR 14](adr/0014-unified-flet-gui-and-e2e-verification-architecture.md)) | [tests/features/README.md](../tests/features/README.md) |
| **Cap 24** | [Flet](https://flet.dev) cross-platform GUI shell, checklist, overrides, runtime progress | Direct + Helper | **UC-1**–**UC-3**, **ST-1**–**ST-3** | [tests/features/README.md](../tests/features/README.md) |
| **Cap 25** | 6-workspace Flet wiring, control-tree BDD matrix, Playwright GUI E2E | Direct + Helper + Foundation | **UC-1**–**UC-3**, **ST-1**–**ST-3** (*Migrated in Cap 32*) | [tests/features/README.md](../tests/features/README.md) |
| **Cap 26** | Production gateway wiring, 100% Gherkin BDD, security gates, SBOM, affinity docs, STT passthrough | Direct + Foundation | **UC-1**, All Use Cases & Releases | [tests/features/README.md](../tests/features/README.md) |
| **Cap 27** | Watchlist scheduler, content diff analyzer, change summarization | Direct Use Case | **UC-1** (*Auto-Update Schedule*) | [tests/features/README.md](../tests/features/README.md) |
| **Cap 28** | macOS nightly CI, deterministic Playwright waits, cross-OS parity sweeps | Cross-Cutting Foundation | All GUI & Desktop Builds | [tests/features/README.md](../tests/features/README.md) |
| **Cap 29** | Folder `README.md` hierarchy, TOCs, 9-domain Gherkin parity, Docs PR gate | Cross-Cutting Foundation | All Documentation & Quality Gates | [tests/features/README.md](../tests/features/README.md) |
| **Cap 30** | Logical idempotency, version replacement, mutation compaction, WSL/Windows/tray hardening | Direct + Foundation | **UC-1**, **UC-2**, All Platforms | [tests/features/README.md](../tests/features/README.md) |
| **Cap 31** | Live notebook inventory & merge, CLI/GUI parity, Quick Starts, OS background scheduling | Direct + Foundation | **UC-1**, **UC-3**, All GUI/CLI Users | [tests/features/README.md](../tests/features/README.md) |
| **Cap 32** | Standalone `flet-desktop` window, 3 Use-Case sidebar + `Settings & Tools` menu, minimal `config.json` + JIT setup, bookmark checklist, plain-English UX, CLI parity, separate GUI/CLI docs, Tier 1 full-flow E2E | Direct + Helper + Foundation | **UC-1**–**UC-3**, **ST-1**–**ST-3** | [ADR 9](adr/0009-wsjf-feature-prioritization-matrix.md) |

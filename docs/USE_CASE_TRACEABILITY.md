# Capability & Feature to Use-Case Traceability Matrix

## Table of Contents

- [Use-Case Traceability Overview](#use-case-traceability-overview)
- [Primary Use Cases & Internal Helpers](#primary-use-cases--internal-helpers)
- [Capability-to-Use-Case Mapping (Cap 0–32)](#capability-to-use-case-mapping-cap-032)

## Use-Case Traceability Overview

Every active Capability (`0`–`41`) and Feature in NotebookBridge is aligned to one of the **5 Primary Workflows** defined in [GLOSSARY.md](../GLOSSARY.md) and enumerated in [USER_JOURNEYS_GUI.md](USER_JOURNEYS_GUI.md) (`ADD`, `LIB`, `CMP`, `MRG`, `SET`, plus shell `NAV`), or a cross-cutting foundation supporting all workflows ([ADR 16](adr/0016-use-case-driven-desktop-gui-and-cli-parity.md), [ADR 17](adr/0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md)). Legacy `UC-1`–`UC-3`, `ST-1`–`ST-3`, and `Update Notebook` labels are **retired** and retained only in the alias column below for historical reference.

```mermaid
flowchart LR
    subgraph PrimaryWorkflows["5 Primary Workflows (GLOSSARY.md)"]
        ADD["ADD: Add and Sync Sources"]
        LIB["LIB: Source Library"]
        CMP["CMP: Compact a Notebook"]
        MRG["MRG: Merge Notebooks"]
        SET["SET: Settings and Tools"]
    end

    subgraph Capabilities["Repository Capabilities 0-41"]
        Ingest["Import, Clean, Bundle and Multi-Target Sync"]
        Catalog["Cross-Notebook Library, Filter, Stage and Delete"]
        Comp["Compact Existing Notebook: Replace or New"]
        Merge["Merge Existing Notebooks"]
        Ops["Preferences, Auth, Activity, Diagnostics and Bug Report"]
        Found["Cross-Cutting: State, Security, CI, Docs and Cap 40-41 QA"]
    end

    Ingest --> ADD
    Catalog --> LIB
    Comp --> CMP
    Merge --> MRG
    Ops --> SET
    Found --> PrimaryWorkflows
```

## Primary Use Cases & Internal Helpers

| Prefix | Primary Workflow | Legacy Retired Alias | GUI Entry | Primary CLI Command(s) | Canonical Journey Catalog / E2E Spec |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **ADD** | **Add & Sync Sources** | `UC-1` / *Update Notebook* | Sidebar: *Add & Sync Sources* | `notebookbridge consolidate` (with `--bookmarks`, `--to-disk`, `--to-obsidian`, `--backup-dir`), `notebookbridge recommend`, `notebookbridge extract-notebook`, `notebookbridge backup`, `notebookbridge watch` | [USER_JOURNEYS_GUI.md](USER_JOURNEYS_GUI.md) · [uc_import_process_export_e2e.feature](../tests/features/e2e/uc_import_process_export_e2e.feature) |
| **LIB** | **Source Library** | `UC-1b` | Sidebar: *Source Library* | `notebookbridge library` (`list`, `prune`, `delete`, `reconcile`), `notebookbridge pull` | [USER_JOURNEYS_GUI.md](USER_JOURNEYS_GUI.md) · [gui_theme_and_navigation.feature](../tests/features/setup_presets/gui_theme_and_navigation.feature) |
| **CMP** | **Compact a Notebook** | `UC-2` | Sidebar: *Compact a Notebook* | `notebookbridge consolidate --compact` | [USER_JOURNEYS_GUI.md](USER_JOURNEYS_GUI.md) · [uc_compact_notebook_e2e.feature](../tests/features/e2e/uc_compact_notebook_e2e.feature) |
| **MRG** | **Merge Notebooks** | `UC-3` | Sidebar: *Merge Notebooks* | `notebookbridge merge` | [USER_JOURNEYS_GUI.md](USER_JOURNEYS_GUI.md) · [uc_merge_notebooks_e2e.feature](../tests/features/e2e/uc_merge_notebooks_e2e.feature) |
| **SET** | **Settings & Tools** | `ST-1`–`ST-3` | Sidebar: *Settings & Tools* | `notebookbridge setup`, `notebookbridge auth`, `notebookbridge web-dashboard`, `notebookbridge health`, `notebookbridge test-health`, `notebookbridge sync-state`, `notebookbridge bug-report` | [USER_JOURNEYS_GUI.md](USER_JOURNEYS_GUI.md) · [uc_settings_tools_e2e.feature](../tests/features/e2e/uc_settings_tools_e2e.feature) |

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

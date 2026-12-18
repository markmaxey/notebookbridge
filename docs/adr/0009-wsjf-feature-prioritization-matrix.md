# ADR 9: Dependency-First WSJF Capability & Feature Prioritization Matrix

## Table of Contents

- [Context, Taxonomy & WSJF Formula](#context-taxonomy--wsjf-formula)
- [Active Capabilities Queue](#active-capabilities-queue)
- [Status](#status)

## Context, Taxonomy & WSJF Formula
Prioritized by **Prerequisite Dependency Capabilities** then **WSJF** ($\text{CoD} / \text{Job Size}$; Gemini token cost = **$0.00**), structured as **Capability** -> **Feature** -> **User Story**. Capabilities `0`–`35` (`v1.0.0`–`v3.9.0`) are archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md). See [ADR 17](0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md) and [GLOSSARY.md](../../GLOSSARY.md).

## Active Capabilities Queue

### Capability 36: Target-Agnostic Source Library, Lossless Compaction Verification, Metadata Audit & Real NotebookLM Gateway
**Capability AC:** Store one shared local Source Library with origin + target-usage metadata, verify lossless bundle round-trips (`uncompact(compact(docs)) == docs`), audit metadata before any target update, and execute real [Google NotebookLM](https://notebooklm.google.com) browser operations.

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
|---|---|---|---|---|---|---|---|
| 1 | 36.1 Target-Agnostic Library & Ledger | Retire per-notebook disk dirs; track origin + destination metadata in `sync_ledger.json` | [tests/features/core_domain/target_agnostic_ledger.feature](../../tests/features/core_domain/target_agnostic_ledger.feature) | 10 | 2 | 5.0 | Implemented |
| 2 | 36.2 Lossless Compaction & Round-Trip Tests | Assert full content + metadata pre-upload and `uncompact(compact(docs)) == docs` | [tests/features/processing_targets/lossless_roundtrip_compaction.feature](../../tests/features/processing_targets/lossless_roundtrip_compaction.feature) | 10 | 2 | 5.0 | Implemented |
| 3 | 36.3 Pre-Update Metadata Audit Gate | Audit metadata before syncing targets; show mismatches & prompt to fix | [tests/features/processing_targets/pre_update_metadata_audit.feature](../../tests/features/processing_targets/pre_update_metadata_audit.feature) | 9 | 2 | 4.5 | Implemented |
| 4 | 36.4 Real [Playwright](https://playwright.dev) NotebookLM Gateway | Real browse, create, upload, delete & post-upload remote source verification | [tests/features/processing_targets/notebooklm_real_gateway.feature](../../tests/features/processing_targets/notebooklm_real_gateway.feature) | 10 | 3 | 3.3 | Implemented |

#### Gherkin Traceability Matrix
- **Feature 36.1 — Target-Agnostic Library & Ledger** ([tests/features/core_domain/target_agnostic_ledger.feature](../../tests/features/core_domain/target_agnostic_ledger.feature)):
  - `Scenario: Persist sources into user Library Folder without per-notebook disk folders`
  - `Scenario: Track origin provenance and multi-target usage across NotebookLM, Obsidian, AnythingLLM, and Local RAG`
  - `Scenario: Migrate legacy per-notebook directories to target-agnostic folders on first run`
- **Feature 36.2 — Lossless Compaction & Round-Trip Tests** ([tests/features/processing_targets/lossless_roundtrip_compaction.feature](../../tests/features/processing_targets/lossless_roundtrip_compaction.feature)):
  - `Scenario: Assert compacted bundle preserves all input content and metadata prior to upload`
  - `Scenario: Round-trip compact and uncompact restores original source content and metadata verbatim`
- **Feature 36.3 — Pre-Update Metadata Audit Gate** ([tests/features/processing_targets/pre_update_metadata_audit.feature](../../tests/features/processing_targets/pre_update_metadata_audit.feature)):
  - `Scenario: Pre-update audit detects stale hashes or target mismatches and offers interactive repair`
- **Feature 36.4 — Real Playwright NotebookLM Gateway** ([tests/features/processing_targets/notebooklm_real_gateway.feature](../../tests/features/processing_targets/notebooklm_real_gateway.feature)):
  - `Scenario: List, create, upload bundles, and verify remote NotebookLM sources without stub hashes`

### Capability 37: Easy Multi-Provider Auth, Interactive Cloud Drives & Bidirectional Target Pull
**Capability AC:** Connect effortlessly to [Google Drive](https://drive.google.com), [Dropbox](https://www.dropbox.com), [Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage), NotebookLM, [AnythingLLM](https://anythingllm.com), and [Obsidian](https://obsidian.md); browse cloud folders recursively; and pull external sources into the local Source Library.

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
|---|---|---|---|---|---|---|---|
| 5 | 37.1 Easy Unified Connections & Auth | 1-click sign-in, OS cloud folder detection & Connections status panel | [tests/features/setup_presets/unified_connections_auth.feature](../../tests/features/setup_presets/unified_connections_auth.feature) | 9 | 2 | 4.5 | Implemented |
| 6 | 37.2 Interactive Cloud Drive Browser | Browse Drive, Dropbox & OneDrive files/folders with recursive folder scan | [tests/features/sources_discovery/cloud_drive_browser.feature](../../tests/features/sources_discovery/cloud_drive_browser.feature) | 9 | 3 | 3.0 | Implemented |
| 7 | 37.3 Bidirectional Target Pull | Populate Source Library from NotebookLM, Obsidian, AnythingLLM & Local RAG | [tests/features/sources_discovery/bidirectional_target_pull.feature](../../tests/features/sources_discovery/bidirectional_target_pull.feature) | 10 | 3 | 3.3 | Implemented |

#### Gherkin Traceability Matrix
- **Feature 37.1 — Easy Unified Connections & Auth** ([tests/features/setup_presets/unified_connections_auth.feature](../../tests/features/setup_presets/unified_connections_auth.feature)):
  - `Scenario: Authenticate providers inline or via Settings Connections without developer API setup`
- **Feature 37.2 — Interactive Cloud Drive Browser** ([tests/features/sources_discovery/cloud_drive_browser.feature](../../tests/features/sources_discovery/cloud_drive_browser.feature)):
  - `Scenario: Browse Google Drive, Dropbox, or OneDrive and recursively ingest selected folder`
- **Feature 37.3 — Bidirectional Target Pull** ([tests/features/sources_discovery/bidirectional_target_pull.feature](../../tests/features/sources_discovery/bidirectional_target_pull.feature)):
  - `Scenario: Pull NotebookLM notebook into Source Library with automatic bundle uncompaction`
  - `Scenario: Pull Obsidian vault, AnythingLLM workspace, or Local RAG collection non-destructively`
  - `Scenario: Round-trip pull and re-push NotebookLM sources created both with and without NotebookBridge`

### Capability 38: 3-Screen Wizard GUI, Layout/Scroll Fixes, Error-to-Issue & Documentation Refresh
**Capability AC:** Make every GUI workflow effortless and reliable with a 3-screen wizard, editable inputs, live NotebookLM browsing, preview-before-commit, 1-click GitHub issue reporting, real Playwright + screenshot checks, and complete user/target guides.

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
|---|---|---|---|---|---|---|---|
| 8 | 38.1 3-Screen Wizard & No Active Notebook | Remove Active Notebook default; 3 standalone Back/Next screens + scrollbars | [tests/features/e2e/wizard_navigation_and_scroll.feature](../../tests/features/e2e/wizard_navigation_and_scroll.feature) | 10 | 2 | 5.0 | Implemented |
| 9 | 38.2 Wrapped Multi-Select & Input Fixes | Fix all grey collapsed inputs, wrap multi-select sources, unify FilePicker & reader | [tests/features/e2e/gui_inputs_and_layout_parity.feature](../../tests/features/e2e/gui_inputs_and_layout_parity.feature) | 10 | 2 | 5.0 | Implemented |
| 10 | 38.3 Live Browser, Preview & Error Issue | Live NotebookLM picker, Preview & Confirm, Merge cleanup & 1-click Bug Issue | [tests/features/e2e/gui_notebooklm_preview_and_issues.feature](../../tests/features/e2e/gui_notebooklm_preview_and_issues.feature) | 9 | 2 | 4.5 | Implemented |
| 11 | 38.4 Real Playwright E2E & User Guides | Real typing/screenshot Playwright gates + refreshed README, User & Target Guides | [tests/features/packaging_ci/docs_guides_and_real_e2e.feature](../../tests/features/packaging_ci/docs_guides_and_real_e2e.feature) | 8 | 2 | 4.0 | Implemented |

#### Gherkin Traceability Matrix
- **Feature 38.1** ([tests/features/e2e/wizard_navigation_and_scroll.feature](../../tests/features/e2e/wizard_navigation_and_scroll.feature)): `Scenario: Navigate 3-screen Add & Sync Sources wizard with Back/Next and visible scrollbars`
- **Feature 38.2** ([tests/features/e2e/gui_inputs_and_layout_parity.feature](../../tests/features/e2e/gui_inputs_and_layout_parity.feature)): `Scenario: Type into Web, Media, IMAP & Source Library fields and pick folders across views`
- **Feature 38.3** ([tests/features/e2e/gui_notebooklm_preview_and_issues.feature](../../tests/features/e2e/gui_notebooklm_preview_and_issues.feature)): `Scenario: Browse NotebookLM, inspect Preview & Confirm with overwrite prompt, and report errors to GitHub`
- **Feature 38.4** ([tests/features/packaging_ci/docs_guides_and_real_e2e.feature](../../tests/features/packaging_ci/docs_guides_and_real_e2e.feature)): `Scenario: Verify real-input Playwright screenshots and user/target import-export documentation`

## Status
Capabilities `0`–`35` **Completed**; Capabilities `36`–`38` **Implemented**.

# ADR 17: Target-Agnostic Source Library, Bidirectional Target Sync, Lossless Verification, and 3-Screen Wizard GUI

## Table of Contents

- [Context and Problem Statement](#context-and-problem-statement)
- [Decision](#decision)
- [Considered Options](#considered-options)
- [Consequences](#consequences)
- [Status](#status)

## Context and Problem Statement

Real-world usability testing and architectural review of Capabilities `32`–`35` (`v3.9.0`) exposed four systemic mismatches between user mental models, storage architecture, and the [Flet](https://flet.dev) desktop GUI:

1. **Conflation of Local Disk Storage with Remote Notebooks:** Earlier ADRs ([ADR 4](0004-boilerplate-filtering-presets-autoupdate-local-export.md), [ADR 7](0007-rss-obsidian-support-bundle.md), [ADR 16](0016-use-case-driven-desktop-gui-and-cli-parity.md)) stored per-notebook folders on disk (`<workspace>/notebooks/<notebook_slug>/`), while Capability 33 introduced a shared `Source Library` and `Sync Mapping Ledger` without retiring the `"Active Notebook"` top bar, `"NotebookBridge Sync"` default, or `<workspace>/notebooks/<slug>/` path coupling. Meanwhile, 3rd-party destinations do not share the "Notebook" metaphor ([Obsidian](https://obsidian.md) uses **Vaults**, [AnythingLLM](https://anythingllm.com) uses **Workspaces**, and **Local RAG** uses **Collections**).
2. **Unverified Compaction & Stubbed NotebookLM Upload:** Users had no way to inspect compacted bundle contents before upload, tests did not verify `uncompact(compact(docs)) == docs` round-trip fidelity (nor check metadata completeness prior to upload), and `PlaywrightNotebookLMGateway.upload_source` / `select_notebook` / `delete_source` returned deterministic hash stubs instead of automating real [Google NotebookLM](https://notebooklm.google.com) operations.
3. **One-Way Sync & Difficult Authentication:** Users could not populate the local **Source Library** *from* Google NotebookLM, Obsidian, AnythingLLM, or Local RAG, nor browse [Google Drive](https://drive.google.com) / [Dropbox](https://www.dropbox.com) / [Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage) folders interactively, nor authenticate cleanly in one click.
4. **Severe Flet Layout & Workflow Defects Undetected by Canvas-Only E2E Tests:** `expand=True` inside `ft.Row(wrap=True)` and scrollable `ft.Column`s collapsed `Web URLs`, `YouTube & Podcasts`, and `Source Library` inputs into un-editable grey boxes; horizontal `Row(scroll=AUTO)` clipped the Source Type Selector; stacking all 3 steps on one home screen overwhelmed non-technical users; separate dry-run/overwrite checkboxes and Obsidian/Cloud targets in Merge Notebooks added confusion; Merge `"Browse..."` crashed on missing `_file_picker`; and error banners lacked an immediate **"Create GitHub Issue"** action.

## Decision

Superseding the per-notebook local disk layout (`<workspace>/notebooks/<slug>/`) and single-page 3-card layout of [ADR 16](0016-use-case-driven-desktop-gui-and-cli-parity.md):

1. **One Shared Target-Agnostic Source Library + Bidirectional `SyncMappingLedger`:**
   - Retire `<workspace>/notebooks/<slug>/` as a primary storage concept, along with the persistent top-bar `"Active Notebook"` and `"NotebookBridge Sync"` default.
   - Store uncompacted Markdown + YAML frontmatter in user-chosen **Library Folders** inside the **Source Library**, recording **origin provenance** (`original_source_location`, `original_content_type`, `original_timestamp`, `processed_timestamp`, `author`, `tags`, `content_hash`) and generalizing `sync_ledger.json` (`target_type`, `destination_id`, `destination_name`, `sync_direction`, `remote_source_id`, `bundle_id`) across NotebookLM, Obsidian, AnythingLLM, and Local RAG.
2. **Pre-Update Metadata Audit Gate:**
   - Before modifying any external destination (NotebookLM, Obsidian, AnythingLLM, Local RAG), run an automatic metadata audit verifying origin provenance, `content_hash`, and target usage links. On discrepancy, display exact details to the user and ask whether to correct metadata before proceeding.
3. **Lossless Round-Trip Compaction Verification & Real NotebookLM Gateway:**
   - Embed explicit document boundary + YAML metadata markers inside every `ConsolidatedSource` bundle so `uncompact(compact(docs))` reconstructs 100% of input content and metadata verbatim (treating optional boilerplate/dedup as an explicit inspectable pre-pack filter). Assert full content and metadata completeness before every upload, and implement real [Playwright](https://playwright.dev) notebook browsing, creation, upload, deletion, and post-upload source verification in `PlaywrightNotebookLMGateway`.
4. **Easy Unified Auth, Interactive Cloud Drive Browser & Bidirectional Target Pull:**
   - Provide a **Connections** manager (plus inline JIT `"Sign in / Connect"` cards) supporting 1-click browser sign-in, auto-detected local OS cloud folders, interactive Google Drive / Dropbox / OneDrive folder/file browsing with recursive folder scanning, and bidirectional **Import to Source Library** from NotebookLM (with automatic bundle uncompaction), Obsidian (non-destructive copy preserving `[[wikilinks]]` and frontmatter), AnythingLLM, and Local RAG.
5. **3-Screen Standalone Wizard GUI, Preview-Before-Commit & Real Playwright + Visual Gates:**
   - Rename the primary workflow to **Add & Sync Sources** and split it into 3 standalone wizard screens (**Screen 1: Choose Sources** → **Screen 2: Clean, Compact & Inspect** → **Screen 3: Choose Destinations & Sync**) with **Back** / **Next** navigation, visible vertical scrollbars, wrapped multi-select Source Type Picker, centralized `FilePicker`, live context-aware **NotebookLM Notebook Browser**, **Preview & Confirm** (replacing standalone dry-run/overwrite checkboxes and removing Simultaneous Export Targets from Merge Notebooks), and 1-click **"Create GitHub Issue"** on all error banners/cards.
   - Enforce real-interaction Playwright checks (`playwright-best-practices` & `webapp-testing`: `to_be_editable()`, real keyboard typing, bounding-box dimensions, visual screenshot audits—banning forced JS click bypasses) alongside updated `README.md`, user guides, and per-target import/export guides.

## Considered Options

- **Patch individual Flet text fields while keeping `<workspace>/notebooks/<slug>/` and single-page layout:** Rejected because it leaves the core NotebookLM-vs-disk mental model broken, fails to support Obsidian/AnythingLLM pull cleanly, and keeps overwhelming non-technical users.
- **Rebuilding in a different UI toolkit:** Rejected because Flet `1.1.4` layout issues have deterministic fixes (`width=` / wrapped chips / non-nested scrollables / shared `FilePicker`) that preserve existing services and packaging.

## Consequences

- **Positive:** Clear separation between local **Source Library** and external targets; verifiable lossless compaction round-trips; reliable multi-provider auth and reverse sync; dramatic usability gain for non-technical users; Playwright tests that catch real layout/input bugs.
- **Negative:** Requires migrating legacy `sync_ledger.json` entries (`notebook_slug` → `destination_id` / `destination_name`), updating `docs/architecture/` C4 + 4+1 views, refreshing all user/target guides, and updating existing GUI E2E selectors to the 3-screen wizard.

## Status

Accepted — queued as Capabilities `36`–`38` in [ADR 9](0009-wsjf-feature-prioritization-matrix.md).

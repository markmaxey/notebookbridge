# Stage B Pre-Mortem Fragility Audit: Capabilities 36–38

## Table of Contents

- [Scope & Context](#scope--context)
- [Critical & High Fragility Findings (Hardened in Stage C EGM Spec)](#critical--high-fragility-findings-hardened-in-stage-c-egm-spec)
  - [PM-36-01: Residual Per-Notebook Disk Coupling Across CLI, GUI & Exporters](#pm-36-01-residual-per-notebook-disk-coupling-across-cli-gui--exporters)
  - [PM-36-02: Lossy Compaction Formatting & Word-Split Whitespace Destruction](#pm-36-02-lossy-compaction-formatting--word-split-whitespace-destruction)
  - [PM-36-03: Unaudited Destination Mutations & Notebook-Centric Sync Ledger](#pm-36-03-unaudited-destination-mutations--notebook-centric-sync-ledger)
  - [PM-36-04: Stubbed Playwright NotebookLM Select, Upload & Delete Operations](#pm-36-04-stubbed-playwright-notebooklm-select-upload--delete-operations)
  - [PM-37-01: Headless Auth Defaults, Profile Locking & Multi-Provider Session Isolation](#pm-37-01-headless-auth-defaults-profile-locking--multi-provider-session-isolation)
  - [PM-37-02: Unauthenticated Cloud Drive Scrapers Cannot List Private Folders](#pm-37-02-unauthenticated-cloud-drive-scrapers-cannot-list-private-folders)
  - [PM-37-03: Bidirectional Pull Overwrite & Missing Frontmatter Provenance](#pm-37-03-bidirectional-pull-overwrite--missing-frontmatter-provenance)
  - [PM-38-01: Active Notebook Removal & E2E Signature Coupling](#pm-38-01-active-notebook-removal--e2e-signature-coupling)
  - [PM-38-02: Flet 1.1.4 Chip Overflow, Nested Scroll Clipping & Per-View FilePicker Drift](#pm-38-02-flet-114-chip-overflow-nested-scroll-clipping--per-view-filepicker-drift)
- [Medium & Low Findings (Tracked & Hardened / Logged to Tech Debt Register)](#medium--low-findings-tracked--hardened--logged-to-tech-debt-register)
- [Promoted Tech Debt Items](#promoted-tech-debt-items)

---

## Scope & Context

This Stage B pre-mortem audits all modules touched by or dependent upon Capabilities 36, 37, and 38 as defined in [ADR 17](../../adr/0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md) and [ADR 9](../../adr/0009-wsjf-feature-prioritization-matrix.md):

- **Storage & Sync Services:** [source_library.py](../../../src/notebookbridge/services/source_library.py), [sync_ledger.py](../../../src/notebookbridge/services/sync_ledger.py), [consolidation.py](../../../src/notebookbridge/services/consolidation.py), [notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py), [notebook_consolidation.py](../../../src/notebookbridge/services/notebook_consolidation.py), [notebook_sync_coordinator.py](../../../src/notebookbridge/services/notebook_sync_coordinator.py), [models.py](../../../src/notebookbridge/domain/models.py)
- **Adapters & CLI:** [playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py), [target_provider.py](../../../src/notebookbridge/adapters/target_provider.py), [cloud_storage.py](../../../src/notebookbridge/adapters/cloud_storage.py), [cli/__init__.py](../../../src/notebookbridge/cli/__init__.py), [bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py)
- **GUI & E2E Tests:** [universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [state.py](../../../src/notebookbridge/gui/state.py), [config.py](../../../src/notebookbridge/gui/config.py), [targets.py](../../../src/notebookbridge/gui/targets.py), [help_linker.py](../../../src/notebookbridge/gui/help_linker.py), [import_export.py](../../../src/notebookbridge/gui/views/import_export.py), [source_library.py](../../../src/notebookbridge/gui/views/source_library.py), [compact_notebook.py](../../../src/notebookbridge/gui/views/compact_notebook.py), [merge_notebooks.py](../../../src/notebookbridge/gui/views/merge_notebooks.py), [settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py), and [tests/e2e/gui/](../../../tests/e2e/gui/README.md)

---

## Critical & High Fragility Findings (Hardened in Stage C EGM Spec)

### PM-36-01: Residual Per-Notebook Disk Coupling Across CLI, GUI & Exporters
- **Severity:** Critical
- **Affected Files:** [models.py](../../../src/notebookbridge/domain/models.py), [cli/__init__.py](../../../src/notebookbridge/cli/__init__.py), [targets.py](../../../src/notebookbridge/gui/targets.py), [state.py](../../../src/notebookbridge/gui/state.py), [import_export.py](../../../src/notebookbridge/gui/views/import_export.py), [merge_notebooks.py](../../../src/notebookbridge/gui/views/merge_notebooks.py), [notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py)
- **Failure Mode:** `resolve_notebook_dir()` forces `<workspace_dir>/notebooks/<slug>/` across 46 call sites. `ObsidianTargetProvider._resolve_notebook_dir()` writes vault outputs under `notebooks/<slug>/`, `GuiWorkspaceState` stores per-notebook `state.json` under `notebooks/<slug>/state.json`, and `ImportExportView._load_sources_from_notebook_dir()` reads `.md` files exclusively from `notebooks/<slug>/`. Removing `notebooks/<slug>/` naively without migrating existing folders or updating `ObsidianTargetProvider`, `GuiWorkspaceState`, and CLI `backup`/`merge`/`consolidate` will orphan user documents or fail existing BDD suites.
- **Mitigation (EGM Requirement):**
  1. Store all local Source Library `.md` files directly under user-selected relative folders inside `workspace_dir` (defaulting to root when no folder is chosen), completely decoupled from destination target names.
  2. Add one-way legacy workspace folder migration in [source_library.py](../../../src/notebookbridge/services/source_library.py) / [sync_ledger.py](../../../src/notebookbridge/services/sync_ledger.py) that scans legacy `notebooks/<slug>/` folders, indexes them into the shared Source Library with `linked_targets` preserved, and leaves legacy `resolve_notebook_dir()` strictly as a deprecated explicit-backup helper for `notebookbridge backup` until retired.
  3. Update `ObsidianTargetProvider` in [targets.py](../../../src/notebookbridge/gui/targets.py) to write directly into the configured [Obsidian](https://obsidian.md) vault subfolder (or destination folder) without `notebooks/<slug>/` nesting.

### PM-36-02: Lossy Compaction Formatting & Word-Split Whitespace Destruction
- **Severity:** Critical
- **Affected Files:** [consolidation.py](../../../src/notebookbridge/services/consolidation.py), [notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py)
- **Failure Mode:** `ConsolidationService._format_doc_markdown()` discards `doc.id`, `doc.source_id`, `original_timestamp`, `processed_timestamp`, `original_source_location`, `original_content_type`, `tags`, and `part_index`, while `_split_document_content()` splits words via `doc.content.split()` and rejoins with `" ".join(...)`. That destroys line breaks, Markdown headings, tables, and fenced code blocks, making lossless unpacking (`uncompact(compact(docs)) == docs`) impossible.
- **Mitigation (EGM Requirement):**
  1. Introduce deterministic lossless boundary markers (`<!-- nb-source:start ... -->` / `<!-- nb-source:end -->`) with embedded YAML metadata headers preserving all canonical fields (`source_id`, `title`, `author`, `original_timestamp`, `processed_timestamp`, `original_source_location`, `original_content_type`, `tags`, `part_index`, `total_parts`, `content_hash`).
  2. Split oversized documents along paragraph/line boundaries (falling back to exact substring slices only when a single line exceeds word cap) rather than `.split()` tokenizing, so `uncompact()` reconstructs each `SourceDocument` with identical `id`, `title`, `metadata`, and `content`.
  3. Provide a dedicated `verify_lossless_roundtrip()` gate in [notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py) and [consolidation.py](../../../src/notebookbridge/services/consolidation.py).

### PM-36-03: Unaudited Destination Mutations & Notebook-Centric Sync Ledger
- **Severity:** Critical
- **Affected Files:** [sync_ledger.py](../../../src/notebookbridge/services/sync_ledger.py), [notebook_sync_coordinator.py](../../../src/notebookbridge/services/notebook_sync_coordinator.py), [source_library.py](../../../src/notebookbridge/services/source_library.py)
- **Failure Mode:** `NotebookSyncCoordinator.execute_export()` writes to `workspace_dir` root without user-selected `relative_subdir`, skips metadata validation before mutating destinations, and `SyncLedgerEntry` lacks generalized origin/target provenance (`origin_provider`, `origin_uri`, `target_destination_id`, `target_destination_name`, `sync_direction`, `remote_updated_at`). Corrupted or incomplete frontmatter (`missing source_id`, `empty original_source_location`, or mismatched `content_hash`) can silently propagate to [Google NotebookLM](https://notebooklm.google.com), [Obsidian](https://obsidian.md), [AnythingLLM](https://anythingllm.com), or LocalRAG.
- **Mitigation (EGM Requirement):**
  1. Add `MetadataAuditService` invoked unconditionally by `NotebookSyncCoordinator` before any local or remote write (push, pull, compact, merge). Report missing/invalid fields (`source_id`, `title`, `original_source_location`, `original_content_type`, `original_timestamp`, `processed_timestamp`, `content_hash`) and require explicit user consent (CLI `--auto-fix-metadata` or GUI confirmation modal) before auto-correcting repairable fields.
  2. Extend `SyncLedgerEntry` (`schema_version = 2`) with origin provenance and target-agnostic destination identifiers while maintaining backward-compatible v1 loading of `sync_ledger.json`.

### PM-36-04: Stubbed Playwright NotebookLM Select, Upload & Delete Operations
- **Severity:** Critical
- **Affected Files:** [playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py), [target_provider.py](../../../src/notebookbridge/adapters/target_provider.py)
- **Failure Mode:** `PlaywrightNotebookLMGateway.select_notebook()`, `upload_source()`, and `delete_source()` currently return deterministic SHA-256 hashes (`nb_<hash>`, `src_<hash>`, `True`) after merely calling `_resolve_selector()`, without navigating into the notebook, creating a missing notebook, uploading files or pasting text into the NotebookLM Add Source modal, waiting for ingestion completion, or clicking delete + confirm. Additionally, `list_sources()` inspects `data-content` attributes that NotebookLM's DOM does not render inline unless a source panel is opened.
- **Mitigation (EGM Requirement):**
  1. Implement real [Playwright](https://playwright.dev) DOM automation steps across `create_notebook()`, `select_notebook()`, `upload_source()` (file upload via `set_input_files` on temp `.md` or pasted text modal fallback), `delete_source()` (row menu + confirmation dialog), and `fetch_source_content()` (open source detail panel and read extracted source text) with `SELECTOR_FALLBACKS`, deterministic condition-based waits (`wait_for`), and `InterfaceDriftError` scrubbing.
  2. Preserve full `page_factory` injection support so BDD unit tests run deterministically offline without live Google network calls, while live acceptance tests validate real browser runs.

### PM-37-01: Headless Auth Defaults, Profile Locking & Multi-Provider Session Isolation
- **Severity:** High
- **Affected Files:** [playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py), [cloud_storage.py](../../../src/notebookbridge/adapters/cloud_storage.py), [settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py)
- **Failure Mode:** `PlaywrightNotebookLMGateway` defaults to `headless=True`; calling `authenticate()` without forcing `headless=False` blocks headless with no visible browser window for 2FA/login. Running multiple providers ([Google Drive](https://drive.google.com), [Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage), [Dropbox](https://www.dropbox.com), Google NotebookLM) inside one Chromium profile or leaving a stale `SingletonLock` causes `launch_persistent_context` crashes across OSes.
- **Mitigation (EGM Requirement):**
  1. Introduce `AuthSessionManager` managing isolated per-provider browser profile directories (`playwright/notebooklm`, `playwright/gdrive`, `playwright/onedrive`, `playwright/dropbox`) under OS-native app data paths with WSL DrvFs guard (`validate_wsl_profile_path`).
  2. Force `headless=False` during interactive authentication, clean stale lock warnings safely, check real session validity (not merely non-empty cookie files), and support guided IMAP OAuth2 / App Password connection testing without storing raw passwords in `config.json`.

### PM-37-02: Unauthenticated Cloud Drive Scrapers Cannot List Private Folders
- **Severity:** High
- **Affected Files:** [cloud_storage.py](../../../src/notebookbridge/adapters/cloud_storage.py)
- **Failure Mode:** `GoogleDriveScraper`, `OneDriveScraper`, and `DropboxScraper` only accept public share URLs via unauthenticated `httpx.get(url)` and parse HTML tags. Authenticated private folders cannot be browsed or picked interactively.
- **Mitigation (EGM Requirement):**
  1. Add `CloudDriveBrowserService` supporting hierarchical `list_folder(provider, folder_ref)` and `download_selected_files(...)` using the provider's authenticated Playwright browser context (or configured OAuth token), returning normalized `CloudDriveItem(id, name, item_type, path, size_bytes, modified_at)` entries to the Wizard Screen 1 browser tree modal.

### PM-37-03: Bidirectional Pull Overwrite & Missing Frontmatter Provenance
- **Severity:** High
- **Affected Files:** [notebook_sync_coordinator.py](../../../src/notebookbridge/services/notebook_sync_coordinator.py), [target_provider.py](../../../src/notebookbridge/adapters/target_provider.py), [source_library.py](../../../src/notebookbridge/services/source_library.py)
- **Failure Mode:** Pulling modified or newly created sources from a target back into the local Source Library can silently clobber local edits when `content_hash` differs from both the ledger and disk, or produce files missing `origin_provider` / `origin_uri` metadata.
- **Mitigation (EGM Requirement):**
  1. Implement `TargetPullService` comparing `remote_hash` vs `ledger_hash` vs `local_disk_hash` (3-way check). Surface explicit conflict actions (`Keep Local`, `Overwrite with Remote`, `Save Both with Suffix`) whenever both local and remote changed since last sync.
  2. Synthesize complete YAML frontmatter with `origin_provider` and `origin_uri` and pass pulled files through `MetadataAuditService` before committing to disk and `sync_ledger.json`.

### PM-38-01: Active Notebook Removal & E2E Signature Coupling
- **Severity:** High
- **Affected Files:** [universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [state.py](../../../src/notebookbridge/gui/state.py), [compact_notebook.py](../../../src/notebookbridge/gui/views/compact_notebook.py), [flet_helpers.py](../../../tests/e2e/gui/flet_helpers.py)
- **Failure Mode:** Removing the global `"Active Notebook"` top context bar, retiring `"NotebookBridge Sync"`, and renaming `"Update Notebook"` to `"Add & Sync Sources"` will break existing E2E tests that assert `_WORKSPACE_SIGNATURES["Import, Process & Export"]` or look up `"Active Notebook"` in the shell.
- **Mitigation (EGM Requirement):**
  1. Remove `_context_bar_container` (`"Active Notebook"`) and bottom-bar `notebook_text` from `NotebookBridgeUniversalApp`, and replace `"NotebookBridge Sync"` with empty/explicit target selection in `GuiWorkspaceState` and `CompactNotebookView`.
  2. Update `UseCaseDestination` to `ADD_SYNC_SOURCES = "Add & Sync Sources"`, keep `UPDATE_NOTEBOOK` mapped cleanly as a legacy alias in `_resolve_legacy_view_target()`, and update [flet_helpers.py](../../../tests/e2e/gui/flet_helpers.py) and E2E feature files in lockstep during Stage D.

### PM-38-02: Flet 1.1.4 Chip Overflow, Nested Scroll Clipping & Per-View FilePicker Drift
- **Severity:** High
- **Affected Files:** [universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [import_export.py](../../../src/notebookbridge/gui/views/import_export.py), [settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py), [merge_notebooks.py](../../../src/notebookbridge/gui/views/merge_notebooks.py)
- **Failure Mode:** Horizontal `Row` chip bars without `wrap=True`, unbounded `TextField`/`Dropdown` controls inside `Row`s, and nested `Column`s without bounded `expand=True` + `scroll=ft.ScrollMode.AUTO` clip off-screen on desktop (`1280x800`) and mobile (`375x667`). Registering separate `ft.FilePicker` instances inside individual views causes stale `page.services` references when switching workspaces.
- **Mitigation (EGM Requirement):**
  1. Centralize a single `ft.FilePicker` service on `NotebookBridgeUniversalApp` (`ensure_file_picker(page)`), shared by all wizard screens, Library, Merge, and Settings.
  2. Enforce `ft.Row(..., wrap=True, spacing=8, run_spacing=8)` for all chip/filter groups, explicit responsive `width` or `expand=True` constraints on fields/dropdowns, and bounded outer `ft.Column(..., scroll=ft.ScrollMode.AUTO, expand=True)` on every workspace view and wizard step.
  3. Enforce Playwright E2E bounding-box (`width > 0`, `height > 0`, within viewport width) and screenshot audits across `1280x800` and `375x667`.

---

## Medium & Low Findings (Tracked & Hardened / Logged to Tech Debt Register)

| ID | Severity | Affected Files | Finding & Resolution |
| :--- | :--- | :--- | :--- |
| **PM-38-03** | Medium | [compact_notebook.py](../../../src/notebookbridge/gui/views/compact_notebook.py), [merge_notebooks.py](../../../src/notebookbridge/gui/views/merge_notebooks.py) | `CompactNotebookView` allows clicking execute before previewing and shows stale mock inventory; `MergeNotebooksView` shows simultaneous target checkboxes and duplicate overwrite toggles. **Hardened in Cap 38.2:** enforce live inventory fetch + Preview-before-Commit gate + full bundle content viewer in Compact; enforce single target selector + single overwrite toggle in Merge. |
| **PM-38-04** | Medium | [universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py) | Global error banner lacks direct GitHub issue filing; `GitHubBugReporter` truncates long bodies without offering a preview/edit dialog or attaching `diagnostics-<ts>.zip`. **Hardened in Cap 38.3:** add `"Report Issue on GitHub"` directly to the error banner opening the shared PII-scrubbed modal. |
| **PM-38-05** | Low | [help_linker.py](../../../src/notebookbridge/gui/help_linker.py), [USER_GUIDE.md](../../USER_GUIDE.md), [USE_CASES_GUI.md](../../USE_CASES_GUI.md), [README.md](../../../README.md) | Topic anchors (`update-notebook` vs `add-sync-sources`) and prose target descriptions drift from Cap 36–38 UX. **Hardened in Cap 38.4:** sync `HelpLinker` mappings, `USER_GUIDE.md`, `USE_CASES_GUI.md`, and `README.md`. |
| **PM-36-05** | Medium | [source_library.py](../../../src/notebookbridge/services/source_library.py) | Recursive folder picker & deep indexing in large workspaces (`>10,000` files) can block the UI thread if run synchronously inside `build()`. **Deferred/Hardened (`TD-037`):** always dispatch workspace indexing via `PipelineCoordinator.run_background_task` and track incremental index cache optimization in [tech-debt-register.md](../../backlog/tech-debt-register.md). |
| **PM-37-04** | Low | [playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py) | Live Google/Microsoft/Dropbox DOM selectors can drift over time outside automated CI mocks. **Logged (`TD-038`):** add periodic selector smoke probe guidance and user-friendly `InterfaceDriftError` recovery prompts. |

---

## Promoted Tech Debt Items

The following existing items from [docs/backlog/tech-debt-register.md](../../backlog/tech-debt-register.md) intersect directly with Capabilities 36–38 and are promoted for resolution during Stage D:

- **`TD-032`** -> **Capability 36 (Feature 36.2):** Add explicit `part_index: int = 0` field on `SourceDocument` in [models.py](../../../src/notebookbridge/domain/models.py) for `ty` typing clarity during lossless splitting/reassembly.
- **`TD-035`** -> **Capability 38 (Feature 38.1):** Retire residual `UC-1` `import_export.py` framing via the new 3-screen `AddSyncWizardView` and ensure source title previews in `SourceLibraryView`.
- **`TD-036`** -> **Capability 38 (Feature 38.2):** Move [Obsidian](https://obsidian.md)/Cloud export writes out of `compact_notebook.py` / `merge_notebooks.py` into `NotebookSyncCoordinator` and keep views strictly passive.

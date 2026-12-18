# Technical Design Specification: Target-Agnostic Source Library, Bidirectional Target Sync, Real NotebookLM Gateway & 3-Screen Wizard GUI (Capabilities 36–38)

**Author:** Mark Maxey & OpenCode Agent
**Date:** 2026-12-18
**Branch:** `docs/cap36-38-review`
**Related ADRs:** [ADR 9](../../adr/0009-wsjf-feature-prioritization-matrix.md), [ADR 17](../../adr/0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md)
**Pre-Mortem Audit:** [2026-12-18-cap36-38-pre-mortem-audit.md](2026-12-18-cap36-38-pre-mortem-audit.md)

---

## Table of Contents

- [1. Overview, Problem Statement & Non-Goals](#1-overview-problem-statement--non-goals)
  - [Problem Statement](#problem-statement)
  - [Goals](#goals)
  - [Non-Goals](#non-goals)
  - [Global Toolchain & Architectural Constraints](#global-toolchain--architectural-constraints)
  - [Edge Case & Recovery Summary](#edge-case--recovery-summary)
- [2. Capability 36: Target-Agnostic Source Library, Lossless Compaction, Metadata Audit & Real NotebookLM Gateway](#2-capability-36-target-agnostic-source-library-lossless-compaction-metadata-audit--real-notebooklm-gateway)
  - [Feature 36.1: Target-Agnostic Library & Generalized Sync Ledger](#feature-361-target-agnostic-library--generalized-sync-ledger)
  - [Feature 36.2: Lossless Compaction Framing & Round-Trip Verification](#feature-362-lossless-compaction-framing--round-trip-verification)
  - [Feature 36.3: Pre-Update Metadata Audit Gate](#feature-363-pre-update-metadata-audit-gate)
  - [Feature 36.4: Real Playwright NotebookLM Gateway](#feature-364-real-playwright-notebooklm-gateway)
- [3. Capability 37: Easy Multi-Provider Auth, Interactive Cloud Drives & Bidirectional Target Pull](#3-capability-37-easy-multi-provider-auth-interactive-cloud-drives--bidirectional-target-pull)
  - [Feature 37.1: Easy Unified Connections & Auth](#feature-371-easy-unified-connections--auth)
  - [Feature 37.2: Interactive Cloud Drive Browser](#feature-372-interactive-cloud-drive-browser)
  - [Feature 37.3: Bidirectional Target Pull](#feature-373-bidirectional-target-pull)
- [4. Capability 38: 3-Screen Wizard GUI, Layout/Scroll Fixes, Error-to-Issue & Documentation Refresh](#4-capability-38-3-screen-wizard-gui-layoutscroll-fixes-error-to-issue--documentation-refresh)
  - [Feature 38.1: 3-Screen Wizard & Removal of Active Notebook Default](#feature-381-3-screen-wizard--removal-of-active-notebook-default)
  - [Feature 38.2: Wrapped Multi-Select, Non-Collapsed Inputs, Scrollbars & Centralized FilePicker](#feature-382-wrapped-multi-select-non-collapsed-inputs-scrollbars--centralized-filepicker)
  - [Feature 38.3: Live NotebookLM Browser, Preview & Confirm, Merge Cleanup & 1-Click GitHub Issue](#feature-383-live-notebooklm-browser-preview--confirm-merge-cleanup--1-click-github-issue)
  - [Feature 38.4: Real-Input Playwright E2E Gates & Documentation Refresh](#feature-384-real-input-playwright-e2e-gates--documentation-refresh)
- [5. Alternatives Considered](#5-alternatives-considered)
- [Detailed Implementation Plan](#detailed-implementation-plan)
  - [6.1 Domain, Services & Adapters File Matrix](#61-domain-services--adapters-file-matrix)
  - [6.2 GUI & CLI File Matrix](#62-gui--cli-file-matrix)
  - [6.3 Gherkin Feature Files, Step Definitions & Playwright E2E Matrix](#63-gherkin-feature-files-step-definitions--playwright-e2e-matrix)
  - [6.4 Documentation & HelpLinker Synchronization Matrix](#64-documentation--helplinker-synchronization-matrix)

---

## 1. Overview, Problem Statement & Non-Goals

### Problem Statement

Real-world execution and usability review of Capabilities `32`–`35` (`v3.9.0`) exposed four structural gaps between the current codebase, user expectations, and [Flet](https://flet.dev) `1.1.4` desktop rendering:

1. **Per-Notebook Disk Coupling & Target-Blind Ledger:** While [SourceLibraryService](../../../src/notebookbridge/services/source_library.py) indexes workspace Markdown files, 46 call sites across [cli/__init__.py](../../../src/notebookbridge/cli/__init__.py), [targets.py](../../../src/notebookbridge/gui/targets.py), [state.py](../../../src/notebookbridge/gui/state.py), [import_export.py](../../../src/notebookbridge/gui/views/import_export.py), and [merge_notebooks.py](../../../src/notebookbridge/gui/views/merge_notebooks.py) still force `<workspace_dir>/notebooks/<slug>/` directories and display `"Active Notebook"` / `"NotebookBridge Sync"` globally. Meanwhile, `sync_ledger.json` assumes a NotebookLM notebook slug instead of tracking origin provenance and multi-target usage uniformly across [Google NotebookLM](https://notebooklm.google.com), [Obsidian](https://obsidian.md), [AnythingLLM](https://anythingllm.com), and Local RAG.
2. **Lossy Compaction & Stubbed NotebookLM Automation:** [ConsolidationService](../../../src/notebookbridge/services/consolidation.py) omits canonical source IDs and provenance metadata when formatting bundles and destroys whitespace/Markdown layout by splitting with `.split()` / `" ".join(...)`, preventing lossless round-trips (`uncompact(compact(docs)) == docs`). Separately, [PlaywrightNotebookLMGateway](../../../src/notebookbridge/adapters/playwright_gateway.py) stubs `select_notebook()`, `upload_source()`, and `delete_source()` with deterministic hashes instead of driving real browser DOM actions.
3. **One-Way Ingestion & Developer-Only Cloud Inputs:** Users cannot authenticate [Google Drive](https://drive.google.com), [Dropbox](https://www.dropbox.com), or [Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage) with a single click, browse folders recursively, or pull existing remote collections back into the local Source Library.
4. **Crowded Single-Page GUI, Input Collapse & Dead-End Errors:** [ImportExportView](../../../src/notebookbridge/gui/views/import_export.py) crams intake, processing, and export onto one page with `expand=True` inputs inside `Row(wrap=True)` / scrollable containers that collapse or clip on desktop (`1280x800`) and mobile (`375x667`), competing per-view `ft.FilePicker` registrations, a non-previewable `CompactNotebookView`, simultaneous multi-target clutter in `MergeNotebooksView`, and an error banner without a direct GitHub issue action.

### Goals

- Store one target-agnostic local Source Library organized solely by user-selected folders, backed by `sync_ledger.json` (`schema_version = 2`) tracking origin provenance and per-target usage across all 4 targets.
- Guarantee lossless compaction (`uncompact(compact(docs)) == docs` verbatim for content and YAML metadata), pre-upload completeness assertions, and an automatic Pre-Update Metadata Audit before modifying any destination.
- Implement real [Playwright](https://playwright.dev) DOM operations in `PlaywrightNotebookLMGateway` while preserving `page_factory` testability.
- Provide 1-click multi-provider authentication, OS cloud mount detection, interactive recursive cloud folder browsing, and non-destructive bidirectional pull from all 4 target types.
- Deliver a 3-screen `Add & Sync Sources` wizard (`Choose Sources` -> `Clean, Compact & Inspect` -> `Choose Destinations & Sync`), remove `"Active Notebook"` / `"NotebookBridge Sync"`, enforce live NotebookLM browsing + Preview & Confirm across Compact and Merge, add 1-click **"Create GitHub Issue"** on the global error banner, verify real typing/bounding-box/screenshots in Playwright E2E tests, and refresh all user and target guides.

### Non-Goals

- Adding paid LLM cloud API keys (`Gemini API` token cost remains **$0.00**).
- Rewriting [Flet](https://flet.dev) views into `@ft.component` `page.render(App)` full declarative mode across untouched views (new wizard screens and state updates use strict `flet-desktop-ui` passive boundaries, targeted updates, and `page.run_task` safety without breaking existing controller tests).
- Replacing `notebookbridge backup` CLI archive semantics where an explicit backup root is requested (`notebooks/<slug>/` remains isolated strictly inside `notebookbridge backup` when invoked explicitly).

### Global Toolchain & Architectural Constraints

- **Python (`modern-python`):** Python `3.11+` idioms (`pathlib.Path`, `list[str]`, `StrEnum`, `Self`), package root `src/notebookbridge/`, dependencies strictly in [pyproject.toml](../../../pyproject.toml) managed via `uv` (`uv add`, `uv sync`, `uv run`), zero `requirements.txt` or `setup.py`, clean `uv run ty check`, `uv run ruff check .`, `uv run ruff format --check .`, and ASCII-only CLI/script stdout (`cp1252` safe).
- **BDD Parity:** Every Feature and User Story maps 1:1 to Gherkin `.feature` files under `tests/features/<domain>/<topic>.feature` and `pytest-bdd` step definitions under `tests/step_defs/<domain>/test_<topic>.py` with zero standalone `def test_*` functions without `@scenario`.
- **Architecture Docs (`smart-docs`):** Immediately upon Goldfish approval, update C4 + 4+1 views under [docs/architecture/](../../architecture/README.md) and verify with `validate-mermaid` and [scripts/verify_docs_integrity.py](../../../scripts/verify_docs_integrity.py).

### Edge Case & Recovery Summary

| Edge Case ID | Condition | Guaranteed Behavior & Recovery Path |
| :--- | :--- | :--- |
| **EC-36-01** | Invalid or skipped Library Folder name | Skipped defaults to workspace root (`""`); OS-invalid characters or `..` traversal raise `ValidationError("Folder name contains unsupported characters")`. |
| **EC-36-02** | Single document exceeds `450_000` words | `LosslessBundleCodec` splits on paragraph/line boundaries preserving `part_index` (`0..n-1`) and 1-based `part` markers (`1..n`) so `uncompact()` reassembles verbatim. |
| **EC-36-03** | Bundle integrity check fails pre-upload | `verify_lossless_roundtrip` raises `CompactionIntegrityError` listing missing/mismatched `source_id`s and blocks upload. |
| **EC-36-04** | Metadata Audit finds errors/warnings | Sync pauses with exact discrepancy report. If `blocking_count > 0`, `"Sync Anyway"` is disabled/hidden (only `"Fix & Continue"` or `"Cancel"` permitted). |
| **EC-37-01** | Cloud folder contains `500+` or `0` files | Async recursive scan reports live file count and supports cancellation; `0` supported files shows `"No supported files found in '<folder>'"`. |
| **EC-37-02** | Remote source lacks framing or is unextractable | Extractable non-framed remote sources import as single `SourceDocument`s with target provenance; unextractable audio/PDF sources emit warnings instead of crashing. |
| **EC-37-03** | 3-way pull conflict (`local != ledger` & `remote != ledger`) | Presents explicit per-item resolution: `Keep Both (Rename)`, `Overwrite Local`, or `Skip`. |
| **EC-37-04** | Browser session expired or user closes login window | Catches `TargetClosedError`/`TimeoutError`, releases `SingletonLock`, sets status `"cancelled"` / `"expired"`, and shows inline JIT re-auth card preserving staged items. |
| **EC-38-01** | Wizard `Back`/`Next` with multiple active source panels | Screen 1 selections and typed inputs persist across transitions; mutating Screen 1 invalidates Screen 2 `compacted_bundles`. |
| **EC-38-02** | Narrow desktop (`1280x720`) or mobile (`375x667`) viewport | Zero `expand=True` inside scrollable `Column` or `Row(wrap=True)`; `page.width < 600` triggers mobile widths; Playwright verifies containment and typing. |
| **EC-38-03** | Rapid duplicate `"Browse..."` clicks | Centralized `FilePicker` on `NotebookBridgeUniversalApp` guards `_picker_in_flight` and ignores duplicate triggers cleanly. |
| **EC-38-04** | Background error or clipboard write blocked | Banner marshals to UI loop with **"Create GitHub Issue"**; URL contains concise title/template (avoiding HTTP 414) while full scrubbed markdown goes to clipboard + visible fallback textbox. |

---

## 2. Capability 36: Target-Agnostic Source Library, Lossless Compaction, Metadata Audit & Real NotebookLM Gateway

**Capability AC:** Store one shared local Source Library with origin + target-usage metadata, verify lossless bundle round-trips (`uncompact(compact(docs)) == docs`), audit metadata before any target update, and execute real Google NotebookLM browser operations.

```mermaid
flowchart LR
    U[User / Wizard / CLI] --> SL[SourceLibraryService]
    SL --> WS["Workspace Folder Tree<br/>(<workspace>/<user_folder>/*.md)"]
    SL --> CAS[".library/blobs/<sha256>"]
    U --> MA[MetadataAuditService]
    MA --> |Pass or Approved Fix| SC[NotebookSyncCoordinator]
    SC --> LBC[LosslessBundleCodec]
    LBC --> |Verify uncompact == input| GW[PlaywrightNotebookLMGateway / TargetProviders]
    SC --> LG["SyncLedgerService<br/>(sync_ledger.json v2)"]
```

### Feature 36.1: Target-Agnostic Library & Generalized Sync Ledger

**Feature AC:** Retire per-notebook disk directories for active library storage and track both origin provenance and multi-destination target mappings in `sync_ledger.json`.

#### Mechanism & Schema Changes
1. **User-Selected Library Folders ([source_library.py](../../../src/notebookbridge/services/source_library.py)):**
   - `SourceLibraryService.write_source(doc, workspace_dir, *, tags=(), relative_subdir="")` validates `relative_subdir` via `validate_library_folder_name(name)` (rejecting OS-invalid characters `<>:"|?*` or `..` traversal with `ValidationError("Folder name contains unsupported characters")`, `EC-36-01`) and persists uncompacted `.md` files with full YAML frontmatter (`origin_provider`, `origin_uri`, `source_id`, `title`, `author`, timestamps, `tags`) directly into `Path(workspace_dir).resolve() / relative_subdir`.
   - `SourceLibraryService.list_library_folders(workspace_dir)` enumerates relative subdirectories excluding `.library`, `.git`, and legacy `notebooks/`.
   - `SourceLibraryService.migrate_legacy_notebook_dirs(workspace_dir, ledger_service) -> int` performs a safe one-way migration of any legacy `<workspace_dir>/notebooks/<slug>/*.md` files into `<workspace_dir>/imported/<slug>/` (skipping identical content hashes), recording origin + target linkage in `sync_ledger.json` and returning the integer count of migrated `.md` source files.
   - `SourceDocument` ([models.py](../../../src/notebookbridge/domain/models.py)) adds an explicit `part_index: int = 0` field (`TD-032`). Both `ContextMetadata` and `SourceLibraryEntry` add `origin_provider: str = ""` and `origin_uri: str = ""` (with defaults at the end of `SourceLibraryEntry` so `index_workspace()` populates them directly).

2. **Generalized `SyncMappingLedger` (`schema_version = 2`) ([sync_ledger.py](../../../src/notebookbridge/services/sync_ledger.py)):**
   - Extend `SyncLedgerEntry` with target-agnostic provenance fields (backward-compatible defaults when reading `schema_version = 1`):
     - `origin_provider: str = "local"` (`local`, `web`, `gdrive`, `onedrive`, `dropbox`, `imap`, `media`, `notebooklm`, `obsidian`, `anythingllm`, `local_rag`)
     - `origin_uri: str = ""`
     - `target_destination_id: str = ""` (on v1 load, defaults to `raw.get("target_destination_id") or raw.get("notebook_slug", "")`)
     - `target_destination_name: str = ""` (on v1 load, defaults to `raw.get("target_destination_name") or raw.get("notebook_slug", "")`; retains `notebook_slug` populated for v1 callers)
     - `sync_direction: str = "push"` (`"push"` | `"pull"`)
     - `remote_updated_at: str = ""`
   - Define `@dataclass(frozen=True) class TargetLinkRecord(target_type: str, target_destination_id: str, target_destination_name: str, sync_direction: str, last_synced_at: str)`.
   - `SyncLedgerService.get_linked_targets(source_id: str) -> tuple[TargetLinkRecord, ...]` returns every active target link for a source while keeping `get_linked_notebooks(source_id)` as a compatible projection.
   - Replace per-notebook `state.json` paths in [state.py](../../../src/notebookbridge/gui/state.py) and [targets.py](../../../src/notebookbridge/gui/targets.py) (`ObsidianTargetProvider` writes to `vault_dir / destination_folder` directly without `notebooks/<slug>/`).

#### Gherkin Scenarios (Feature 36.1)
File: [tests/features/core_domain/target_agnostic_ledger.feature](../../../tests/features/core_domain/target_agnostic_ledger.feature)
- `Scenario: Persist sources into user Library Folder without per-notebook disk folders`
- `Scenario: Track origin provenance and multi-target usage across NotebookLM, Obsidian, AnythingLLM, and Local RAG`
- `Scenario: Migrate legacy per-notebook directories to target-agnostic folders on first run`

---

### Feature 36.2: Lossless Compaction Framing & Round-Trip Verification

**Feature AC:** Guarantee that compacted bundles preserve all source content and YAML metadata pre-upload and satisfy `uncompact(compact(docs)) == docs` verbatim.

#### Mechanism & Invariants
1. **Deterministic Lossless Framing (`LosslessBundleCodec` class in [consolidation.py](../../../src/notebookbridge/services/consolidation.py)):**
   - Keep `ConsolidationService._format_doc_markdown(doc)` returning unadorned YAML frontmatter starting with `---\n` (preserving existing unit contract in `test_resource_metadata_retention.py`).
   - `LosslessBundleCodec.pack_document(doc: SourceDocument, *, part_index: int = 0, total_parts: int = 1) -> str` wraps the formatted YAML metadata header (`source_id`, `title`, `author`, `original_timestamp`, `processed_timestamp`, `original_source_location`, `original_content_type`, `origin_provider`, `origin_uri`, `tags`, `part_index`, `total_parts`, `content_hash`) and **exact raw body** inside explicit HTML boundary comments:
     - `<!-- nb-source:start id="<escaped_id>" part="<part_index + 1>" total="<total_parts>" sha256="<content_hash>" -->`
     - `---` ... YAML frontmatter ... `---` + `\n\n` + exact raw body
     - `<!-- nb-source:end id="<escaped_id>" part="<part_index + 1>" -->`
     - Note on indexing: `part_index` in Python models (`SourceDocument.part_index`, `SyncLedgerEntry.part_index`) is **0-based** (`0..n-1`), whereas `part="<k>"` in the human-readable HTML comment marker is **1-based** (`part = part_index + 1`, `1..n`).
   - Oversized documents (`word_count > effective_cap`) split via `LosslessBundleCodec.split_preserving_text(doc.content, max_words)` along paragraph (`\n\n`) then line (`\n`) boundaries—falling back to exact character-offset word boundaries only when a single line exceeds `effective_cap`—so concatenating `part_1..part_n` bodies restores `doc.content` byte-for-byte (`EC-36-02`).
2. **Round-Trip Uncompaction & Pre-Upload Gate:**
   - `ConsolidationService.uncompact(bundles: Sequence[ConsolidatedSource | str] | str) -> list[SourceDocument]` (explicitly guarding single `str` input vs `Sequence`) parses all `nb-source:start` / `nb-source:end` blocks, reassembles multi-part documents sorted by 0-based `part_index`, restores `SourceDocument(id, title, content, metadata, content_hash)`, and verifies `content_hash`.
   - `SingleNotebookCompactionEngine` ([notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py)) defines:
     - `@dataclass(frozen=True) class LosslessVerificationReport(passed: bool, input_count: int, uncompacted_count: int, mismatched_source_ids: list[str] = field(default_factory=list), errors: list[str] = field(default_factory=list))`
     - `@dataclass(frozen=True) class CompactionDiffSummary(source_id: str, original_word_count: int, transformed_word_count: int, removed_boilerplate_lines: int, removed_duplicate_paragraphs: int)`
     - `verify_lossless_roundtrip(input_docs: Sequence[SourceDocument], bundles: Sequence[ConsolidatedSource]) -> LosslessVerificationReport`, invoked automatically before upload in `compact_notebook()`, `NotebookSyncCoordinator.execute_export()`, and `MultiNotebookConsolidationEngine.consolidate_multi_notebooks()`.
   - When optional pre-pack transforms (boilerplate removal or cross-doc paragraph deduplication) are enabled by the user, `verify_lossless_roundtrip` verifies against the post-transform documents (`transformed_docs`) while emitting `list[CompactionDiffSummary]` for inspection before upload.
   - Any missing `source_id`, altered metadata, or content mismatch raises `CompactionIntegrityError` (subclass of `ConsolidationError`) and **blocks remote upload** (`EC-36-03`).

#### Gherkin Scenarios (Feature 36.2)
File: [tests/features/processing_targets/lossless_roundtrip_compaction.feature](../../../tests/features/processing_targets/lossless_roundtrip_compaction.feature)
- `Scenario: Assert compacted bundle preserves all input content and metadata prior to upload`
- `Scenario: Round-trip compact and uncompact restores original source content and metadata verbatim`

---

### Feature 36.3: Pre-Update Metadata Audit Gate

**Feature AC:** Audit source and ledger metadata automatically before updating any destination target, surface exact discrepancies, and prompt before auto-correcting repairable issues.

#### Mechanism
1. **`MetadataAuditService` (new module `src/notebookbridge/services/metadata_audit.py`):**
   - Validates every candidate `SourceDocument` and existing `sync_ledger.json` entry prior to mutating NotebookLM, Obsidian, AnythingLLM, or Local RAG:
     - Required metadata fields: non-empty `source_id`, `title`, `original_source_location`, `original_content_type`, `original_timestamp` (ISO-8601 parseable), `processed_timestamp`, and valid SHA-256 `content_hash` matching actual body payload.
     - Target ledger consistency: detects stale `content_hash` vs disk, orphaned `remote_source_id`, or `target_destination_id` collisions.
   - Returns `MetadataAuditReport(passed: bool, issues: list[MetadataIssue], auto_fixable_count: int, blocking_count: int)` where each `MetadataIssue` specifies `source_id`, `field_name`, `expected_value`, `actual_value`, `severity` (`"warning"` | `"error"`), and `can_auto_fix: bool`.
   - `MetadataAuditService.apply_audit_fixes(self, docs: Sequence[SourceDocument], report: MetadataAuditReport, ledger_service: SyncLedgerService | None = None) -> list[SourceDocument]` repairs auto-fixable fields (recomputing `content_hash`, normalizing `original_content_type`, filling `processed_timestamp` / `original_source_location`, and updating stale ledger entries when `ledger_service` is supplied) **only after explicit user confirmation** (`fix_approved=True` or CLI `--auto-fix-metadata`).
   - **Blocking Gate Invariant (`EC-36-04`):** Whenever `report.blocking_count > 0`, `"Sync Anyway"` MUST be hidden/disabled in the GUI modal and disallowed in CLI; the user can only select `"Fix & Continue"` (if all blocking issues are `can_auto_fix=True`) or `"Cancel"`. `"Sync Anyway"` is permitted strictly when `blocking_count == 0` (warnings only).
   - Wired directly into `NotebookSyncCoordinator` before `execute_export`, `execute_compaction`, `execute_merge`, and `TargetPullService.execute_pull`.

#### Gherkin Scenarios (Feature 36.3)
File: [tests/features/processing_targets/pre_update_metadata_audit.feature](../../../tests/features/processing_targets/pre_update_metadata_audit.feature)
- `Scenario: Pre-update audit detects stale hashes or target mismatches and offers interactive repair`

---

### Feature 36.4: Real Playwright NotebookLM Gateway

**Feature AC:** Perform real [Playwright](https://playwright.dev) DOM operations for NotebookLM notebook listing, creation, selection, bundle upload, source deletion, and post-upload source verification without stubbed hashes.

#### Mechanism ([playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py) & [target_provider.py](../../../src/notebookbridge/adapters/target_provider.py))
1. **Real DOM Operations on `PlaywrightNotebookLMGateway`:**
   - Extend `SELECTOR_FALLBACKS` with `"create_notebook"` and `"confirm_delete"` chains alongside existing keys.
   - `list_notebooks()` navigates to `NOTEBOOKLM_BASE_URL`, waits for notebook cards via `SELECTOR_FALLBACKS["list_notebooks"]`, and extracts real `id` (`data-notebook-id` or href `/notebook/<id>`), `title`, and `source_count`.
   - `create_notebook(name: str) -> str` clicks `"New notebook"` (`SELECTOR_FALLBACKS["create_notebook"]`), enters/renames the notebook title if input is presented, waits for navigation to `/notebook/<id>`, and returns the real remote notebook ID extracted from `page.url` or DOM attribute.
   - `select_notebook(name_or_id: str) -> str` searches `list_notebooks()` for a matching `id` or case-insensitive `title`, clicks the real notebook card, waits for the notebook workspace view to load, and returns the real remote notebook ID (never `f"nb_{sha256}"`).
   - `upload_source(notebook_id: str, document: SourceDocument) -> str` ensures the page is at `/notebook/{notebook_id}`, resolves `SELECTOR_FALLBACKS["upload_source"]`, uploads content via `set_input_files` with a temporary UTF-8 `.md` file (or clicks `"Copied text"` / `"Paste text"` modal fallback and fills title + body), waits for the newly added source item to appear in `list_sources(notebook_id)`, and returns the real remote `data-source-id` verified in the remote source list.
   - `delete_source(notebook_id: str, remote_source_id: str) -> bool` locates the source row matching `remote_source_id`, opens its row menu (`more_vert`), clicks delete + confirmation button (`SELECTOR_FALLBACKS["confirm_delete"]`), and verifies removal from the DOM.
   - `fetch_source_content(notebook_id: str, remote_source_id: str) -> dict[str, str]` opens the remote source detail drawer, reads its extracted `content`, `title`, `kind`, and any optional remote metadata displayed by NotebookLM (`source_url` for Web/YouTube/Google Drive sources, `author`, and `remote_updated_at`), and flags non-extractable items (`extractable: "false"`).
2. **Protocol & Testability:**
   - Add `create_notebook` and `fetch_source_content` methods to `NotebookLMGateway` ([protocols.py](../../../src/notebookbridge/domain/protocols.py)) and update `DummyGateway` in [test_gateway_protocol.py](../../../tests/step_defs/processing_targets/test_gateway_protocol.py).
   - Keep `page_factory` injection on `PlaywrightNotebookLMGateway` so all offline BDD unit tests inspect real Playwright call sequences (`goto`, `locator`, `click`, `fill`, `set_input_files`, `wait_for`) against stateful fake Playwright pages without network calls, raising `InterfaceDriftError` on missing selectors.

#### Gherkin Scenarios (Feature 36.4)
File: [tests/features/processing_targets/notebooklm_real_gateway.feature](../../../tests/features/processing_targets/notebooklm_real_gateway.feature)
- `Scenario: List, create, upload bundles, and verify remote NotebookLM sources without stub hashes`

---

## 3. Capability 37: Easy Multi-Provider Auth, Interactive Cloud Drives & Bidirectional Target Pull

**Capability AC:** Connect effortlessly to Google Drive, Dropbox, Microsoft OneDrive, NotebookLM, AnythingLLM, and Obsidian; browse cloud folders recursively; and pull external sources into the local Source Library.

### Feature 37.1: Easy Unified Connections & Auth

**Feature AC:** Provide 1-click sign-in, OS cloud folder auto-detection, and a unified Connections status panel inside Settings & Tools plus inline just-in-time (JIT) sign-in prompts in Wizard Screen 1.

#### Mechanism
1. **`AuthSessionManager` (new service `src/notebookbridge/services/auth_sessions.py`):**
   - `ProviderKind(StrEnum)` defines the 7 authenticated/configured connection providers (`NOTEBOOKLM`, `GDRIVE`, `ONEDRIVE`, `DROPBOX`, `OBSIDIAN`, `ANYTHINGLLM`, `IMAP`), while `OriginProviderKind(StrEnum)` in [models.py](../../../src/notebookbridge/domain/models.py) covers all 11 provenance origins (`local`, `web`, `gdrive`, `onedrive`, `dropbox`, `imap`, `media`, `notebooklm`, `obsidian`, `anythingllm`, `local_rag`).
   - Isolated profile storage root: persistent Chromium contexts reside strictly outside Git under OS-native app data (`Path(platformdirs.user_data_dir("NotebookBridge")) / "profiles" / provider`, preserving `resolve_default_playwright_profile_dir()` fallback for existing `notebooklm` sessions) and pass `validate_wsl_profile_path`.
   - Interactive login (`authenticate_browser_provider(provider, *, timeout_ms=180_000) -> ProviderConnectionStatus`) forces `headless=False`, cleans stale `SingletonLock` files before launch, catches Playwright `TargetClosedError` and `TimeoutError` (`EC-37-04`), closes contexts cleanly in `finally`, and returns `ProviderConnectionStatus(provider=..., status="cancelled" | "expired" | "connected", message=..., profile_dir=...)`.
   - `detect_local_cloud_folders(home_dir: Path | None = None, env: Mapping[str, str] | None = None) -> dict[str, Path]` discovers mounted desktop sync folders (`Google Drive`, `OneDrive`, `Dropbox`) on Windows, macOS, and Linux/WSL.
   - `test_imap_connection(...)` supports Gmail, Outlook, Yahoo, AOL, and Custom IMAP hosts without storing plaintext passwords in `config.json`.
2. **Connections Panel & Inline JIT Cards:**
   - `SettingsToolsView` gains a **Connections** section displaying status badges (`Connected`, `Local Folder Detected`, `Sign In Required`) with 1-click `Sign In` / `Test Connection` / `Disconnect` buttons.
   - Any unauthenticated action in Wizard Screen 1, Cloud Browser, Compact, or Merge displays an inline `"Sign in to <Provider> to continue"` card invoking the same `AuthSessionManager` flow and resuming staged state automatically (`EC-37-04`).

#### Gherkin Scenarios (Feature 37.1)
File: [tests/features/setup_presets/unified_connections_auth.feature](../../../tests/features/setup_presets/unified_connections_auth.feature)
- `Scenario: Authenticate providers inline or via Settings Connections without developer API setup`

---

### Feature 37.2: Interactive Cloud Drive Browser

**Feature AC:** Browse Google Drive, Dropbox, and Microsoft OneDrive folders interactively, navigate hierarchies, select individual files or folders, and recursively scan nested files with progress and cancellation.

#### Mechanism
1. **`CloudDriveBrowserService` (extension to [cloud_storage.py](../../../src/notebookbridge/adapters/cloud_storage.py)):**
   - Defines `CloudDriveItem(item_id, name, item_type: Literal["folder", "file"], path, size_bytes, modified_at, mime_type, download_url)` and `CloudDrivePage(folder_id, folder_path, items, next_cursor)`.
   - **Precedence Rule:** When `AuthSessionManager.detect_local_cloud_folders()` finds a mounted local OS sync folder for the chosen provider, `CloudDriveBrowserService` prioritizes reading the local mounted folder directly (fast, zero-network, offline-capable) and uses the provider's authenticated Playwright browser profile (or injectable page/fetcher) when no local sync folder is mounted.
   - Provides `list_folder(provider, folder_id="root")`, `scan_folder_recursive(provider, folder_id, *, cancel_event=None, progress_callback=None)` (background-safe with live file counter, cancellation support for 500+ files, and explicit empty-folder message `"No supported files found in '<folder>'"`, `EC-37-01`), and `download_items(provider, items, dest_dir) -> list[SourceDocument]`.
   - Retains existing public share-link scrapers (`GoogleDriveScraper`, `OneDriveScraper`, `DropboxScraper`) as a secondary `"Paste public share link"` fallback inside the Cloud Drives panel.

#### Gherkin Scenarios (Feature 37.2)
File: [tests/features/sources_discovery/cloud_drive_browser.feature](../../../tests/features/sources_discovery/cloud_drive_browser.feature)
- `Scenario: Browse Google Drive, Dropbox, or OneDrive and recursively ingest selected folder`

---

### Feature 37.3: Bidirectional Target Pull

**Feature AC:** Pull collections from Google NotebookLM, Obsidian, AnythingLLM, and Local RAG into the local Source Library non-destructively, automatically uncompacting NotebookBridge bundles and handling 3-way hash conflicts safely.

#### Mechanism
1. **`TargetPullService` (new module `src/notebookbridge/services/target_pull.py`):**
   - Uniform adapter interface: add `pull_sources(destination_id: str) -> list[SourceDocument]` to `TargetProvider` ([target.py](../../../src/notebookbridge/domain/target.py)) and implement it across `NotebookLMTargetProvider`, `AnythingLLMProvider`, `LocalRAGProvider`, and `ObsidianTargetProvider`.
   - Target extraction behavior:
     - `notebooklm`: Fetches extractable remote source payloads via `fetch_source_content()`.
       - **Created WITH NotebookBridge (`<!-- nb-source:start ... -->` framing present):** Automatically passed to `ConsolidationService.uncompact()` to restore individual `SourceDocument`s with 100% original `source_id`, `ContextMetadata`, `origin_provider`, `origin_uri`, YAML frontmatter, and verbatim body.
       - **Created WITHOUT NotebookBridge (unframed user-uploaded source, `EC-37-02`):** Uses NotebookLM's own DOM metadata (`id`, `title`, `kind`, and optional `source_url`, `author`, `remote_updated_at` from the source detail drawer) to synthesize full internal `ContextMetadata`, YAML frontmatter, and `sync_ledger.json` (`v2`) entries so `MetadataAuditService` passes and subsequent re-compaction/push round-trips cleanly:
         - `source_id`: `nlm_<notebook_id>_<remote_source_id>` (deterministic per-remote-source identifier)
         - `title`: `remote["title"]` (or fallback `remote_source_id`)
         - `origin_provider`: `"notebooklm"`
         - `origin_uri` / `source_url` / `original_source_location`: `remote["source_url"]` if NotebookLM exposes an external URL (Website, YouTube, Google Doc/Slides), otherwise `https://notebooklm.google.com/notebook/<notebook_id>#source=<remote_source_id>`
         - `original_content_type` & `file_format`: mapped from NotebookLM's `kind` (`pdf` -> `application/pdf`, `web`/`url` -> `text/html`, `youtube` -> `video/youtube`, `gdoc` -> `application/vnd.google-apps.document`, `audio` -> `audio/mpeg`, fallback `text/plain`)
         - `original_timestamp`: `remote["remote_updated_at"]` if visible in NotebookLM UI, otherwise the UTC pull timestamp
         - `processed_timestamp`: UTC pull timestamp; `author`: `remote.get("author", "")`
         - `tags`: `["notebooklm:<notebook_name_or_id>", "kind:<kind>"]`
       - Unextractable remote sources (`audio` / locked PDF with `extractable == "false"`) emit clear warnings without aborting the batch.
     - `obsidian`, `anythingllm`, `local_rag`: Reads source files/records via `provider.pull_sources(...)`, preserving `origin_provider` and `origin_uri`.
   - **True 3-Way Conflict Resolution Matrix (`remote_hash` vs `ledger_hash` vs `local_hash`, `EC-37-03`):**
     1. `local_hash == remote_hash`: Identical content -> auto-link target in `sync_ledger.json` without duplicating files.
     2. `local_hash == ledger_hash` and `remote_hash != ledger_hash`: Clean fast-forward pull -> automatically update local file and ledger.
     3. `local_hash != ledger_hash` and `remote_hash == ledger_hash`: Local file is ahead (unpushed local edits) -> classify as `"local_ahead"` and notify user instead of overwriting.
     4. `local_hash != ledger_hash` and `remote_hash != ledger_hash` and `local_hash != remote_hash` (or un-ledgered collision on disk): Concurrent conflict -> return `PullConflictItem` offering `PullConflictPolicy.KEEP_BOTH` (`<name>_pulled_<date>.md`), `PullConflictPolicy.OVERWRITE_LOCAL`, or `PullConflictPolicy.SKIP`.
   - Passes accepted documents through `MetadataAuditService`, writes to the user's chosen Library Folder via `SourceLibraryService.write_source()`, and records `sync_direction="pull"` in `sync_ledger.json`.

#### Gherkin Scenarios (Feature 37.3)
File: [tests/features/sources_discovery/bidirectional_target_pull.feature](../../../tests/features/sources_discovery/bidirectional_target_pull.feature)
- `Scenario: Pull NotebookLM notebook into Source Library with automatic bundle uncompaction`
- `Scenario: Pull Obsidian vault, AnythingLLM workspace, or Local RAG collection non-destructively`
- `Scenario: Round-trip pull and re-push NotebookLM sources created both with and without NotebookBridge`

---

## 4. Capability 38: 3-Screen Wizard GUI, Layout/Scroll Fixes, Error-to-Issue & Documentation Refresh

**Capability AC:** Make every GUI workflow effortless and reliable with a 3-screen wizard, editable inputs, live NotebookLM browsing, preview-before-commit, 1-click GitHub issue reporting, real Playwright + screenshot checks, and complete user/target guides.

### UX & Visual Design System Alignment (`ui-ux-pro-max`, `refactoring-ui`, `ux-heuristics`, `ux-writing`, `flet-desktop-ui`)
- **Information Architecture (`WorkspaceName` / `UseCaseDestination`):**
  1. `Add & Sync Sources` (`UseCaseDestination.ADD_SYNC_SOURCES`; `UPDATE_NOTEBOOK` retained as legacy enum alias mapped in `_resolve_legacy_view_target()`)
  2. `Source Library`
  3. `Compact a Notebook`
  4. `Merge Notebooks`
  5. `Settings & Tools`
- **Trunk Test & Plain-English Copy (`ux-heuristics`, `ux-writing`):**
  - Remove `"Active Notebook"` top context bar and `"NotebookBridge Sync"` default everywhere; every screen displays a concise plain-English title, active step indicator (`Step 1 of 3: Choose Sources`), active imperative button verbs (`Next: Clean & Inspect`, `Sync to Targets`, `Preview & Confirm`, `Create GitHub Issue`), and helper text `8–14` words maximum.
- **Visual Hierarchy, Responsive Breakpoint & Progress Invariant:**
  - `NotebookBridgeUniversalApp` tracks `page.width` via `page.on_resized` and evaluates `form_factor = "MOBILE"` when `page.width < 600` (otherwise `"DESKTOP"`).
  - Constrained spacing tokens from `theme.py` (`4, 8, 16, 24, 32px`), WCAG AA contrast (`>= 4.5:1`), `wrap=True` on all chip/action rows, and mandatory terminal reset of every `ft.ProgressBar` (`value=0.0`, `visible=False`) in background task `finally`/complete/cancel/error handlers via `page.run_task`.

### Feature 38.1: 3-Screen Wizard & Removal of Active Notebook Default

**Feature AC:** Remove `"Active Notebook"` and `"NotebookBridge Sync"` from the shell and split `ImportExportView` into 3 standalone, scrollable wizard screens (`Choose Sources`, `Clean, Compact & Inspect`, `Choose Destinations & Sync`) with state-preserving `Back` / `Next` navigation.

```mermaid
flowchart LR
    S1["Screen 1: Choose Sources<br/>(Wrapped Multi-Select + Connected Apps Pull + Sticky Action Footer)"]
    S2["Screen 2: Clean, Compact & Inspect<br/>(Dedup/Boilerplate + Lossless Verify + Full Content Viewer)"]
    S3["Screen 3: Choose Destinations & Sync<br/>(Library Folder + Target Pickers + Metadata Audit + Sync)"]
    S1 -->|Next| S2
    S2 -->|Back| S1
    S2 -->|Next| S3
    S3 -->|Back| S2
```

#### Wizard Screens (`src/notebookbridge/gui/views/add_sync_wizard.py`)
1. **Screen 1 (`Choose Sources`):**
   - Wrapped multi-select Source Type chips (`Local Files & Folders`, `Web URLs & Crawls`, `Browser Bookmarks`, `Cloud Drives`, `YouTube & Podcasts`, `IMAP Email`, `Discover Similar`, `From Connected Apps`). Selecting multiple chips keeps every active source panel stacked and editable simultaneously inside a scrollable body (`EC-38-01`).
   - **Sticky Footer Bar:** Anchored outside the scrollable body at the bottom of Screen 1 showing live `"N sources staged"`, quick `"Review Staged (N)"` collapsible/modal checklist (`Select All`, `Deselect All`, `Clear` with Undo SnackBar), and the persistent **"Next: Clean & Inspect"** CTA so navigation never submerges below stacked panels.
2. **Screen 2 (`Clean, Compact & Inspect`):**
   - Clean controls (`Deduplicate paragraphs`, `Remove web boilerplate`, `Max words per bundle`), **"Build & Verify Bundles"** action running `ConsolidationService.consolidate()` + `verify_lossless_roundtrip()`, bundle stats + `CompactionDiffSummary`, and **"Inspect Compacted Content"** viewer showing full bundle Markdown + member metadata.
   - **State Invalidation & Gate Invariant:** Any mutation to staged sources on Screen 1 automatically resets `WizardState.compacted_bundles = []` and `verification_report = None`. **"Next: Choose Destinations & Sync"** on Screen 2 stays disabled until `verification_report` passes for the current staged inputs.
3. **Screen 3 (`Choose Destinations & Sync`):**
   - Optional Library Folder selector (`Browse...` / `New Folder` / blank = Source Library root), multi-target cards (`Google NotebookLM` live notebook selector/create-new, `Obsidian` vault path, `AnythingLLM` workspace, `Local RAG` collection), automatic **Pre-Update Metadata Audit** panel (blocking errors disable `"Sync Anyway"`), and **"Sync to Targets"** primary CTA.

#### Gherkin Scenarios (Feature 38.1)
File: [tests/features/e2e/wizard_navigation_and_scroll.feature](../../../tests/features/e2e/wizard_navigation_and_scroll.feature)
- `Scenario: Navigate 3-screen Add & Sync Sources wizard with Back/Next and visible scrollbars`

---

### Feature 38.2: Wrapped Multi-Select, Non-Collapsed Inputs, Scrollbars & Centralized FilePicker

**Feature AC:** Fix every collapsed/uneditable `TextField` and `Dropdown` caused by `expand=True` inside `Row(wrap=True)` / scrollable `Column`s, wrap all multi-select chips, and centralize `ft.FilePicker` on `NotebookBridgeUniversalApp`.

#### Mechanism
1. **Strict Scroll & BoxConstraints Rule Across All Views (`add_sync_wizard.py`, `source_library.py`, `compact_notebook.py`, `merge_notebooks.py`, `settings_tools.py`):**
   - Prohibit `expand=True` on **any** child control (`TextField`, `Dropdown`, `Container`, `Column`, `DataTable`, `ListView`) nested inside a scrollable `ft.Column` or `ft.Row(wrap=True)` unless hosted inside an explicitly bounded parent container. Give inputs explicit widths (`width=280`–`380` on desktop, `width=220`–`300` when `form_factor == "MOBILE"`).
   - Add `wrap=True, spacing=8, run_spacing=8` to all source-type chip rows, filter toolbars, and IMAP config rows.
   - Centralize one `ft.FilePicker` instance on `NotebookBridgeUniversalApp` registered in `page.services` (with `page.overlay` fallback if `services` attribute is absent in headless mocks), guarded by `_picker_in_flight: bool` (`EC-38-03`) and invoked asynchronously via `page.run_task`.
   - Update `SourceLibraryView` (`source_library.py`) so clicking any entry opens a readable full-content reader dialog (`Markdown` / scrollable `Text` with metadata header), search/filter inputs accept live typing, and `Add to Wizard` stages entries directly into Wizard Screen 2/3.

#### Gherkin Scenarios (Feature 38.2)
File: [tests/features/e2e/gui_inputs_and_layout_parity.feature](../../../tests/features/e2e/gui_inputs_and_layout_parity.feature)
- `Scenario: Type into Web, Media, IMAP & Source Library fields and pick folders across views`

---

### Feature 38.3: Live NotebookLM Browser, Preview & Confirm, Merge Cleanup & 1-Click GitHub Issue

**Feature AC:** Connect Compact and Merge exclusively to live NotebookLM notebook browsing with Preview & Confirm before committing, remove legacy dry-run/overwrite/multi-target clutter, and add a 1-click **"Create GitHub Issue"** button to every unexpected error banner.

#### Mechanism
1. **`CompactNotebookView` ([compact_notebook.py](../../../src/notebookbridge/gui/views/compact_notebook.py)):**
   - Remove `"UC-2"` prefix, `DEFAULT_NOTEBOOK_NAME = "NotebookBridge Sync"`, dual dropdown+text field, hidden `dry_run_checkbox`, and separate Dry-Run button.
   - Embed a single-select live **NotebookLM Notebook Browser** (with `Refresh Notebooks`, inline Sign-In prompt if unauthenticated, and explicit empty state *"No notebooks found in Google NotebookLM. Click '+ Create New Notebook' to create one."*) plus mode radio (`Replace in Place` | `Create New Notebook`).
   - Clicking **Compact Notebook** runs Metadata Audit + lossless compaction and displays **Preview & Confirm** (before/after source counts, word savings, full inspectable bundle content, and high-visibility destructive error-container styling + confirmation when `Replace in Place` is selected); remote mutation only runs on **Confirm & Compact**. Move Obsidian/Cloud export helpers out into `NotebookSyncCoordinator` (`TD-036`).
2. **`MergeNotebooksView` ([merge_notebooks.py](../../../src/notebookbridge/gui/views/merge_notebooks.py)):**
   - Remove `"Simultaneous Export Targets"` checkboxes (`Obsidian`, `Cloud Storage Backup`), `"Dry-Run"`, and standalone `"Allow overwrite"` checkbox.
   - Provide multi-select live **NotebookLM Notebook Browser** (`>= 2` sources, showing explicit empty state *"At least 2 notebooks in NotebookLM are required to merge. Found: <count>."* with disabled primary CTA when `< 2`), destination selector / `+ Create New`, and **Preview & Confirm** (showing merged bundle inspection + collision warning *"Notebook '<name>' already exists—overwrite all sources?"* only if destination exists).
3. **1-Click Error-to-GitHub-Issue ([universal_app.py](../../../src/notebookbridge/gui/universal_app.py) & [bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py)):**
   - Upgrade `_sync_error_banner` (`"Unexpected Operation Error"`) to display: plain-English summary, **"Create GitHub Issue"** (`FilledButton`), **"Technical Details"** (toggleable traceback), and **"Dismiss"**.
   - Clicking **"Create GitHub Issue"** invokes `NotebookBridgeUniversalApp.open_bug_report_modal_for_error(self, exc: BaseException | None = None, view_name: str = "") -> None` (shared with `SettingsToolsView`), which scrubs PII, generates `diagnostics-<ts>.zip`, copies the full scrubbed report to clipboard (showing a visible fallback notice + copyable Markdown textbox if clipboard access fails, `EC-38-04`), and opens a short `github.com/markmaxey/notebookbridge/issues/new` URL containing only title, labels, and `"<!-- Paste the clipboard diagnostic report here -->"` (preventing HTTP `414 URI Too Long`).

#### Gherkin Scenarios (Feature 38.3)
File: [tests/features/e2e/gui_notebooklm_preview_and_issues.feature](../../../tests/features/e2e/gui_notebooklm_preview_and_issues.feature)
- `Scenario: Browse NotebookLM, inspect Preview & Confirm with overwrite prompt, and report errors to GitHub`

---

### Feature 38.4: Real-Input Playwright E2E Gates & Documentation Refresh

**Feature AC:** Enforce real Playwright user interactions, non-zero bounding-box checks, and visual screenshots across desktop and mobile viewports, and synchronize `README.md`, `USER_GUIDE.md`, `USE_CASES_GUI.md`, `HelpLinker`, and per-target import/export guides.

#### Mechanism
1. **Real-Input Playwright E2E Suite (`playwright-best-practices` & `webapp-testing`):**
   - Enhance [flet_helpers.py](../../../tests/e2e/gui/flet_helpers.py) and E2E suites under [tests/e2e/gui/](../../../tests/e2e/gui/README.md) to ban forced JS `el.evaluate("el => el.click()")` bypasses; assert `scroll_into_view_if_needed()`, non-zero `bounding_box()` within viewport bounds (`width > 0`, `height > 0`, `x >= 0`, `x + width <= viewport_width`), real `keyboard.type(...)` value persistence on Web/Media/IMAP/Library inputs, wizard Back/Next state retention, Preview & Confirm inspection, and full-page screenshot captures on `1280x800` (desktop) and `375x667` (mobile).
2. **Documentation & `HelpLinker` Synchronization:**
   - Update [help_linker.py](../../../src/notebookbridge/gui/help_linker.py) (`HelpTopic.ADD_SYNC_SOURCES` -> `("USE_CASES_GUI.md", "add-sync-sources")` and target guide links while preserving legacy topic resolution).
   - Refresh [README.md](../../../README.md), [docs/USER_GUIDE.md](../../USER_GUIDE.md), [docs/USE_CASES_GUI.md](../../USE_CASES_GUI.md), and [GLOSSARY.md](../../../GLOSSARY.md), and create `docs/TARGET_IMPORT_EXPORT_GUIDE.md` covering step-by-step push & pull workflows for Google NotebookLM, Obsidian, AnythingLLM, and Local RAG.

#### Gherkin Scenarios (Feature 38.4)
File: [tests/features/packaging_ci/docs_guides_and_real_e2e.feature](../../../tests/features/packaging_ci/docs_guides_and_real_e2e.feature)
- `Scenario: Verify real-input Playwright screenshots and user/target import-export documentation`

---

## 5. Alternatives Considered

1. **Rewrite all Flet views to `@ft.component` `page.render(App)` immediately vs. Passive controller boundaries with targeted wizard screen components:**
   - *Rejected by author:* Full rewrite of `SettingsToolsView`, `SourceLibraryView`, `CompactNotebookView`, and `MergeNotebooksView` to `page.render` components would break 30+ existing controller unit tests without fixing the concrete root causes (`expand=True` inside wrapped/scrollable containers, missing `wrap=True`, per-view `FilePicker`s, and missing 3-screen wizard state). Keeping controller interfaces compatible while splitting the wizard cleanly and enforcing strict `flet-desktop-ui` thread-safe updates resolves every defect cleanly.
2. **Keep `<workspace_dir>/notebooks/<slug>/` alongside Source Library folders vs. Target-Agnostic Library + One-Way Migration:**
   - *Rejected by author:* Maintaining two parallel local folder layouts caused user confusion ("why does switching notebooks hide my sources?"). One shared folder tree + `sync_ledger.json` (`v2`) plus automatic one-way migration eliminates split-brain state cleanly.
3. **Store Cloud Drive OAuth client secrets inside repo or ask users to register GCP/Azure apps vs. Per-Provider Playwright Browser Session + OS Cloud Folder Detection:**
   - *Rejected by author:* Requiring developer cloud console app registration violates zero-friction UX. Using isolated Playwright Chromium persistent contexts alongside automatic OS local sync folder detection works out of the box with zero developer credentials.

---

## Detailed Implementation Plan

Every file to be created, modified, or updated during Stage D execution is enumerated below with exact interfaces, module responsibilities, and verification mappings.

### 6.1 Domain, Services & Adapters File Matrix

| Action | File Path | Changes & Exact Signatures |
| :--- | :--- | :--- |
| Modify | [src/notebookbridge/domain/models.py](../../../src/notebookbridge/domain/models.py) | Add `OriginProviderKind(StrEnum)` (11 origin providers), add `origin_provider: str = ""` and `origin_uri: str = ""` to `ContextMetadata` and `SourceLibraryEntry`, and add explicit `part_index: int = 0` field to `SourceDocument` (`TD-032`). |
| Modify | [src/notebookbridge/domain/exceptions.py](../../../src/notebookbridge/domain/exceptions.py) | Add `CompactionIntegrityError(ConsolidationError)` and `MetadataAuditError(DomainError)`. |
| Modify | [src/notebookbridge/domain/protocols.py](../../../src/notebookbridge/domain/protocols.py) | Add `create_notebook(self, name: str) -> str` and `fetch_source_content(self, notebook_id: str, remote_source_id: str) -> dict[str, str]` to `NotebookLMGateway`. |
| Modify | [src/notebookbridge/domain/target.py](../../../src/notebookbridge/domain/target.py) | Add `pull_sources(self, destination_id: str) -> list[SourceDocument]` to `TargetProvider` protocol. |
| Modify | [src/notebookbridge/services/source_library.py](../../../src/notebookbridge/services/source_library.py) | Add `validate_library_folder_name(name: str) -> str`, `list_library_folders(workspace_dir: Path \| str) -> list[str]`, `migrate_legacy_notebook_dirs(workspace_dir: Path \| str, ledger_service: SyncLedgerService) -> int` (returns migrated `.md` count), and persist `origin_provider`/`origin_uri` in YAML frontmatter + `.meta.json`. |
| Modify | [src/notebookbridge/services/sync_ledger.py](../../../src/notebookbridge/services/sync_ledger.py) | Upgrade `SyncMappingLedger.schema_version = 2` with v1 fallback (`target_destination_id` / `target_destination_name` default to `notebook_slug`); extend `SyncLedgerEntry`; add `@dataclass(frozen=True) class TargetLinkRecord` and `SyncLedgerService.get_linked_targets(source_id: str) -> tuple[TargetLinkRecord, ...]`. |
| Modify | [src/notebookbridge/services/consolidation.py](../../../src/notebookbridge/services/consolidation.py) | Keep `_format_doc_markdown()` starting with `---\n`; add `LosslessBundleCodec` (`pack_document`, `split_preserving_text`, `unpack_bundles`) and `ConsolidationService.uncompact(bundles: Sequence[ConsolidatedSource \| str] \| str) -> list[SourceDocument]`. |
| Modify | [src/notebookbridge/services/notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py) | Add `@dataclass(frozen=True) class LosslessVerificationReport`, `@dataclass(frozen=True) class CompactionDiffSummary`, and `verify_lossless_roundtrip(input_docs: Sequence[SourceDocument], bundles: Sequence[ConsolidatedSource]) -> LosslessVerificationReport`; call before upload in `compact_notebook()`. |
| Create | `src/notebookbridge/services/metadata_audit.py` | Implement `MetadataIssue`, `MetadataAuditReport`, `MetadataAuditService.audit(self, docs: Sequence[SourceDocument], ledger: SyncMappingLedger, target_type: str, target_destination_id: str) -> MetadataAuditReport`, and `MetadataAuditService.apply_audit_fixes(self, docs: Sequence[SourceDocument], report: MetadataAuditReport, ledger_service: SyncLedgerService \| None = None) -> list[SourceDocument]`. |
| Modify | [src/notebookbridge/services/notebook_sync_coordinator.py](../../../src/notebookbridge/services/notebook_sync_coordinator.py) | Integrate `MetadataAuditService` pre-update gate (`auto_fix_metadata: bool = False`, `audit_consent_cb`), `relative_subdir` pass-through to `write_source()`, lossless verification before remote upload, and move Obsidian/Cloud export helpers out of GUI views (`TD-036`). |
| Create | `src/notebookbridge/services/auth_sessions.py` | Implement `ProviderKind(StrEnum)` (7 auth providers), `ProviderConnectionStatus`, and `AuthSessionManager` (`get_profile_dir`, `get_status`, `list_all_statuses`, `authenticate_browser_provider`, `detect_local_cloud_folders(self, home_dir: Path \| None = None, env: Mapping[str, str] \| None = None) -> dict[str, Path]`, `test_imap_connection`, `disconnect_provider`). |
| Create | `src/notebookbridge/services/target_pull.py` | Implement `PullConflictPolicy(StrEnum)` (`KEEP_BOTH`, `OVERWRITE_LOCAL`, `SKIP`), `@dataclass(frozen=True) class PullConflictItem`, `@dataclass(frozen=True) class PullPreviewResult`, `@dataclass(frozen=True) class PullExecutionResult`, and `TargetPullService` (`preview_pull(self, target_type: str, target_id: str, workspace_dir: Path \| str) -> PullPreviewResult`, `execute_pull(self, target_type: str, target_id: str, workspace_dir: Path \| str, *, relative_subdir: str = "", conflict_policy: PullConflictPolicy = PullConflictPolicy.KEEP_BOTH, item_resolutions: dict[str, PullConflictPolicy] \| None = None) -> PullExecutionResult`). |
| Modify | [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py) | Add `"create_notebook"` and `"confirm_delete"` to `SELECTOR_FALLBACKS`; implement real DOM flows for `create_notebook`, `select_notebook`, `upload_source`, `delete_source`, `fetch_source_content`, and post-upload verification in `list_sources`. |
| Modify | [src/notebookbridge/adapters/target_provider.py](../../../src/notebookbridge/adapters/target_provider.py) | Wire `NotebookLMTargetProvider.ensure_notebook_exists()` to `select_notebook` / `create_notebook`, expose `fetch_source_content()`, and implement `pull_sources(destination_id: str) -> list[SourceDocument]` across `NotebookLMTargetProvider`, `AnythingLLMProvider`, and `LocalRAGProvider`. |
| Modify | [src/notebookbridge/adapters/cloud_storage.py](../../../src/notebookbridge/adapters/cloud_storage.py) | Add `CloudDriveItem`, `CloudDrivePage`, and `CloudDriveBrowserService` (`list_folder`, `scan_folder_recursive`, `download_items`) prioritizing local OS sync folders with authenticated browser session fallback alongside share-link scrapers. |

### 6.2 GUI & CLI File Matrix

| Action | File Path | Changes & Exact Signatures |
| :--- | :--- | :--- |
| Modify | [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py) | Replace `active_notebook: str = "NotebookBridge Sync"` default in `GuiWorkspaceState` with `active_notebook: str = ""`; add typed `@dataclass class WizardState` (`current_step: int = 1`, `enabled_source_types: list[str]`, `library_folder: str = ""`, `selected_destinations: dict[str, Any]`, `compacted_bundles: list[ConsolidatedSource]`, `verification_report: LosslessVerificationReport \| None = None`, `audit_report: MetadataAuditReport \| None = None`); add `UseCaseDestination.ADD_SYNC_SOURCES = "Add & Sync Sources"` preserving `UPDATE_NOTEBOOK = "Update Notebook"` as a legacy alias; remove per-notebook `state.json` writes. |
| Modify | [src/notebookbridge/gui/targets.py](../../../src/notebookbridge/gui/targets.py) | Update `ObsidianTargetProvider` to write directly to `vault_dir / destination_folder` (no `notebooks/<slug>/` nesting) and implement `pull_sources(destination_id: str = "") -> list[SourceDocument]`. |
| Modify | [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) | Remove `_context_bar_container` (`"Active Notebook"`) and bottom-bar `notebook_text`; track `page.on_resized` (`page.width < 600` -> `form_factor = "MOBILE"`); register centralized `ensure_file_picker(self) -> ft.FilePicker \| None`, `pick_directory(self, title: str, on_result: Callable[[str \| None], None]) -> bool`, and `pick_files(self, title: str, on_result: Callable[[list[str]], None], *, allowed_extensions: list[str] \| None = None, allow_multiple: bool = False) -> bool`; upgrade `_sync_error_banner` with **"Create GitHub Issue"**, **"Technical Details"**, and **"Dismiss"** calling `open_bug_report_modal_for_error(self, exc: BaseException \| None = None, view_name: str = "") -> None`; map `ADD_SYNC_SOURCES` and legacy aliases (`"Update Notebook"`, `"Import, Process & Export"`). |
| Create | `src/notebookbridge/gui/views/add_sync_wizard.py` | Implement 3-screen `AddSyncWizardView(app)` (`Screen 1: Choose Sources` with sticky bottom counter/`Next` bar, wrapped multi-select chips, Cloud Drive browser modal, Connected Apps pull modal, non-`expand=True` inputs; `Screen 2: Clean, Compact & Inspect` with lossless verify gate & full bundle inspector; `Screen 3: Choose Destinations & Sync` with Library Folder, target pickers, and Pre-Update Metadata Audit modal). |
| Modify | [src/notebookbridge/gui/views/import_export.py](../../../src/notebookbridge/gui/views/import_export.py) | Subclass/proxy `AddSyncWizardView` in `ImportExportView` preserving compatibility accessors (`_file_path_field`, `_web_url_field`, `_bookmark_items`, `execute_export()`, `process_to_local_disk()`) needed by existing controller tests (`TD-035`). |
| Modify | [src/notebookbridge/gui/views/source_library.py](../../../src/notebookbridge/gui/views/source_library.py) | Fix filter field widths (`width=180`–`240`, `Row(..., wrap=True)`), add `Read Full Content` modal for inspecting `.md` source + metadata, show multi-target links from `get_linked_targets()`, and send selected sources directly to `Add & Sync Sources`. |
| Modify | [src/notebookbridge/gui/views/compact_notebook.py](../../../src/notebookbridge/gui/views/compact_notebook.py) | Remove `"UC-2"` title, `DEFAULT_NOTEBOOK_NAME = "NotebookBridge Sync"`, dual dropdown+field, and hidden dry-run controls; add single-select live NotebookLM Notebook Browser (with 0-notebook empty state), inline auth, and **Preview & Confirm** step with destructive warning styling on `Replace in Place` (`TD-036`). |
| Modify | [src/notebookbridge/gui/views/merge_notebooks.py](../../../src/notebookbridge/gui/views/merge_notebooks.py) | Remove `"Simultaneous Export Targets"` checkboxes, `"Dry-Run"`, and standalone `"Allow overwrite"` checkbox; use multi-select live NotebookLM Browser (`< 2` notebooks empty state) + destination picker/`+ Create New` + **Preview & Confirm** with JIT collision warning (`TD-036`). |
| Modify | [src/notebookbridge/gui/views/settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py) | Add **Connections** status & 1-click auth section (`AuthSessionManager`), switch folder pickers to centralized `app.pick_directory()`, wrap IMAP fields (`Row(..., wrap=True)`), and share `open_bug_report_modal_for_error()` (clipboard + visible fallback textbox + concise `issues/new` URL). |
| Modify | [src/notebookbridge/cli/bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py) | Include `active_view` context and optional attachment path note in `generate_report_markdown()`, and provide concise URL template (`build_concise_issue_url`) avoiding HTTP 414 overflow while copying full report to clipboard. |
| Modify | [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py) | Add `notebookbridge pull --target <provider> --source <name> --folder <subdir> --conflict-policy <keep_both\|overwrite\|skip>` and `--auto-fix-metadata` flag on `consolidate` / `merge`; update `library list` and `consolidate` to use target-agnostic Source Library folders and `MetadataAuditService`. |
| Modify | [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py) | Add `HelpTopic.ADD_SYNC_SOURCES` -> `("USE_CASES_GUI.md", "add-sync-sources")` and target guide links while preserving legacy topic resolution. |

### 6.3 Gherkin Feature Files, Step Definitions & Playwright E2E Matrix

All new Gherkin `.feature` files live under canonical domain folders with strict 1:1 `tests/step_defs/<domain>/test_<topic>.py` bindings (zero standalone `def test_*` functions), alongside updated compatibility tests and Tier 2 live Playwright `@pytest.mark.gui_e2e` suites:

| Feature ID | Gherkin `.feature` File | `pytest-bdd` Step Definition File | Tier 2 / Compatibility Updates |
| :--- | :--- | :--- | :--- |
| 36.1 | [tests/features/core_domain/target_agnostic_ledger.feature](../../../tests/features/core_domain/target_agnostic_ledger.feature) | `tests/step_defs/core_domain/test_target_agnostic_ledger.py` | — |
| 36.2 | [tests/features/processing_targets/lossless_roundtrip_compaction.feature](../../../tests/features/processing_targets/lossless_roundtrip_compaction.feature) | `tests/step_defs/processing_targets/test_lossless_roundtrip_compaction.py` | — |
| 36.3 | [tests/features/processing_targets/pre_update_metadata_audit.feature](../../../tests/features/processing_targets/pre_update_metadata_audit.feature) | `tests/step_defs/processing_targets/test_pre_update_metadata_audit.py` | — |
| 36.4 | [tests/features/processing_targets/notebooklm_real_gateway.feature](../../../tests/features/processing_targets/notebooklm_real_gateway.feature) | `tests/step_defs/processing_targets/test_notebooklm_real_gateway.py` | Update `DummyGateway` in [test_gateway_protocol.py](../../../tests/step_defs/processing_targets/test_gateway_protocol.py) |
| 37.1 | [tests/features/setup_presets/unified_connections_auth.feature](../../../tests/features/setup_presets/unified_connections_auth.feature) | `tests/step_defs/setup_presets/test_unified_connections_auth.py` | — |
| 37.2 | [tests/features/sources_discovery/cloud_drive_browser.feature](../../../tests/features/sources_discovery/cloud_drive_browser.feature) | `tests/step_defs/sources_discovery/test_cloud_drive_browser.py` | — |
| 37.3 | [tests/features/sources_discovery/bidirectional_target_pull.feature](../../../tests/features/sources_discovery/bidirectional_target_pull.feature) | `tests/step_defs/sources_discovery/test_bidirectional_target_pull.py` | — |
| 38.1 | [tests/features/e2e/wizard_navigation_and_scroll.feature](../../../tests/features/e2e/wizard_navigation_and_scroll.feature) | `tests/step_defs/e2e/test_wizard_navigation_and_scroll.py` | Update [gui_streamlining_and_rebrand.feature](../../../tests/features/setup_presets/gui_streamlining_and_rebrand.feature) & [test_gui_streamlining_and_rebrand.py](../../../tests/step_defs/setup_presets/test_gui_streamlining_and_rebrand.py) + Tier 2 Playwright tests in [tests/e2e/gui/](../../../tests/e2e/gui/README.md) |
| 38.2 | [tests/features/e2e/gui_inputs_and_layout_parity.feature](../../../tests/features/e2e/gui_inputs_and_layout_parity.feature) | `tests/step_defs/e2e/test_gui_inputs_and_layout_parity.py` | Tier 2 Playwright real-input & screenshot checks in [flet_helpers.py](../../../tests/e2e/gui/flet_helpers.py) & [test_gui_viewport_sweep_e2e.py](../../../tests/e2e/gui/test_gui_viewport_sweep_e2e.py) |
| 38.3 | [tests/features/e2e/gui_notebooklm_preview_and_issues.feature](../../../tests/features/e2e/gui_notebooklm_preview_and_issues.feature) | `tests/step_defs/e2e/test_gui_notebooklm_preview_and_issues.py` | Tier 2 Playwright live Preview & Confirm + Error-to-Issue assertions in [test_uc_gui_playwright_e2e.py](../../../tests/e2e/gui/test_uc_gui_playwright_e2e.py) |
| 38.4 | [tests/features/packaging_ci/docs_guides_and_real_e2e.feature](../../../tests/features/packaging_ci/docs_guides_and_real_e2e.feature) | `tests/step_defs/packaging_ci/test_docs_guides_and_real_e2e.py` | — |

### 6.4 Documentation & HelpLinker Synchronization Matrix

- Update [tests/features/README.md](../../../tests/features/README.md), domain `README.md` indexes (`core_domain`, `setup_presets`, `sources_discovery`, `processing_targets`, `e2e`, `packaging_ci`), and [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md) so every `.feature` file passes [scripts/verify_docs_integrity.py](../../../scripts/verify_docs_integrity.py).
- Refresh [README.md](../../../README.md), [docs/USER_GUIDE.md](../../USER_GUIDE.md), [docs/USE_CASES_GUI.md](../../USE_CASES_GUI.md), and [GLOSSARY.md](../../../GLOSSARY.md) to reflect target-agnostic Source Library folders, the 3-screen `Add & Sync Sources` wizard, Connections auth, Cloud Drive browser, bidirectional pull, Compact/Merge Preview & Confirm, and 1-click error reporting.
- Create `docs/TARGET_IMPORT_EXPORT_GUIDE.md` documenting concrete push and pull workflows for Google NotebookLM, Obsidian, AnythingLLM, and Local RAG.
- Update [docs/architecture/](../../architecture/README.md) (`1_Project_Overview.md`–`8_Scenarios_View.md`) via `smart-docs` and verify with `validate-mermaid` and [scripts/verify_docs_integrity.py](../../../scripts/verify_docs_integrity.py).

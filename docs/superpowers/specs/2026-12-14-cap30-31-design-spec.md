# Technical Design Specification: Capabilities 30 & 31

**Author:** NotebookBridge Engineering
**Date:** 2026-12-14
**WSJF Reference:** [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md)
**Pre-Mortem Audit:** [2026-12-14-cap30-31-pre-mortem-audit.md](2026-12-14-cap30-31-pre-mortem-audit.md)

## Table of Contents

- [1. Overview & Goals](#1-overview--goals)
- [2. Capability 30: Logical Idempotency, Version Replacement, Mutation Compaction, Cross-OS Resilience & Tech Debt Hardening](#2-capability-30-logical-idempotency-version-replacement-mutation-compaction-cross-os-resilience--tech-debt-hardening)
  - [Feature 30.1: Logical Idempotency, Versioned Replacement & StateEntry.url Persistence](#feature-301-logical-idempotency-versioned-replacement--stateentryurl-persistence)
  - [Feature 30.2: Mutation-Triggered Source Compaction & Capacity Re-Packing](#feature-302-mutation-triggered-source-compaction--capacity-re-packing)
  - [Feature 30.3: Cross-Platform, WSL & Windows Resilience Hardening](#feature-303-cross-platform-wsl--windows-resilience-hardening)
  - [Feature 30.4: Extractor, Zero-PII Wizard & TrayScheduler Hardening](#feature-304-extractor-zero-pii-wizard--trayscheduler-hardening)
- [3. Capability 31: Live NotebookLM Workspace Sync, GUI Parity, User-First Quick Start Docs & LLOC Telemetry](#3-capability-31-live-notebooklm-workspace-sync-gui-parity-user-first-quick-start-docs--lloc-telemetry)
  - [Feature 31.1: Live NotebookLM Discovery, Single-Target Update & Multi-Notebook Merge](#feature-311-live-notebooklm-discovery-single-target-update--multi-notebook-merge)
  - [Feature 31.2: CLI-to-GUI Parity, Quick Ingest & Dry-Run Diff Preview](#feature-312-cli-to-gui-parity-quick-ingest--dry-run-diff-preview)
  - [Feature 31.3: User-First README.md, GUI/CLI Quick Starts & LLOC Telemetry](#feature-313-user-first-readmemd-guicli-quick-starts--lloc-telemetry)
  - [Feature 31.4: Cross-Platform OS Background Scheduling & GUI Schedule Controls](#feature-314-cross-platform-os-background-scheduling--gui-schedule-controls)
- [4. Alternatives Considered](#4-alternatives-considered)
- [5. Detailed Implementation Plan](#5-detailed-implementation-plan)

---

## 1. Overview & Goals

This specification defines **Capability 30** (target `v3.6.0`) and **Capability 31** (target `v3.7.0`) for NotebookBridge. Together they eliminate redundant uploads caused by formatting/whitespace drift, automate version replacement for non-periodic documents, enforce source compaction and capacity re-packing on every source mutation, harden Windows and WSL execution paths, promote five P1/P2 technical debt items (`TD-001`, `TD-002`, `TD-003`, `TD-021`, `TD-022`), expose live [Google NotebookLM](https://notebooklm.google.com) notebook listing/targeting/merging in the [Flet](https://flet.dev) GUI, close all CLI-to-GUI feature gaps, reorganize onboarding documentation around a new-user-first [README.md](../../../README.md) with dedicated GUI/CLI Quick Starts, and introduce zero-dependency Python LLOC telemetry.

**Toolchain & Dependency Invariants (`modern-python`):**
- Zero new runtime or dev PyPI packages are added to [pyproject.toml](../../../pyproject.toml); all hashing, version parsing, process-tree cleanup, OS path resolution, and `tokenize`-based LLOC measurement rely solely on Python 3.11+ standard library modules (`hashlib`, `re`, `unicodedata`, `tokenize`, `os`, `sys`, `pathlib`) and existing dependencies ([BeautifulSoup](https://www.crummy.com/software/BeautifulSoup/), [Playwright](https://playwright.dev), [Flet](https://flet.dev)).
- Pure domain modules under [src/notebookbridge/domain/](../../../src/notebookbridge/domain/) retain zero third-party imports.
- All interfaces pass strict `uv run ty check src`, `uv run ruff check .`, `uv run ruff format --check .`, and 100% [pytest-bdd](https://pytest-bdd.readthedocs.io) Gherkin compliance.

---

## 2. Capability 30: Logical Idempotency, Version Replacement, Mutation Compaction, Cross-OS Resilience & Tech Debt Hardening

- **Capability AC:** *Users avoid redundant uploads on whitespace-only edits via `Logical Content Hash` tracking, automatically replace older versions of non-periodic documents while preserving every annual/quarterly report, keep notebook sources compacted and bin-packed whenever any source is added, updated, or deleted, run reliably on Windows and WSL/headless Linux, and rely on hardened HTML/DOCX parsers, zero-PII wizards, condition-based `TrayScheduler` waits, and full `StateEntry.url` persistence.*

### Feature 30.1: Logical Idempotency, Versioned Replacement & `StateEntry.url` Persistence

- **Feature AC:** Computes case-sensitive, code-fence-safe `logical_hash`, persists `logical_hash` and `url` in `state.json`, replaces older document versions locally & remotely, and strictly exempts annual/quarterly reports.
- **Gherkin Feature File:** [logical_idempotency_and_versioning.feature](../../../tests/features/core_domain/logical_idempotency_and_versioning.feature)

#### Design & Contracts
1. **Logical Normalization (`ContentHash.from_logical_payload(text)` in [models.py](../../../src/notebookbridge/domain/models.py)):**
   - Apply Unicode NFC normalization (`unicodedata.normalize("NFC", text)`).
   - Normalize line endings (`\r\n` and `\r` -> `\n`) and strip trailing whitespace on every line.
   - Outside Markdown fenced code blocks (` ``` ` / `~~~ `), collapse runs of horizontal spaces/tabs (`[ \t]+` -> `" "`) while preserving line-leading indentation inside fenced blocks, and collapse `3+` consecutive blank lines to `\n\n`.
   - Preserve character case (`A` != `a`). Compute SHA-256 over the normalized UTF-8 payload.
2. **Scoped State & `StateEntry.url` / `logical_hash` ([state.py](../../../src/notebookbridge/domain/state.py), [atomic_json_state.py](../../../src/notebookbridge/adapters/atomic_json_state.py)):**
   - Extend `StateEntry` and `SourceState` with optional `logical_hash: ContentHash | str | None = None` and `url: str = ""`.
   - Normalize filesystem `source_id` keys via POSIX separators (`Path(source_id).as_posix()` when not a URI scheme) for cross-OS consistency.
   - `AtomicJsonStateRepository.save()` persists `"url"` (`TD-022`) and `"logical_hash"`. `load()` reads legacy `state.json` entries safely, defaulting `"url"` to `""` and backfilling `logical_hash` from `content_hash` when absent so legacy entries never force re-uploads.
   - Retry transient Windows `PermissionError` on `temp_path.replace(self.file_path)` (bounded exponential backoff <= 0.5s total).
3. **Scoped Change Classification & Versioned Document Family (`DeduplicationService` in [deduplication_service.py](../../../src/notebookbridge/services/deduplication_service.py), `SourceChangeStatus` in [watchlist.py](../../../src/notebookbridge/domain/watchlist.py)):**
   - Extend `SourceChangeStatus` in [watchlist.py](../../../src/notebookbridge/domain/watchlist.py) with `VERSION_UPGRADE` and `SUPERSEDED_OLDER` alongside `NEW`, `UNCHANGED`, `MODIFIED`, and `ERROR`.
   - Scope `UNCHANGED` content/logical hash matching strictly to identical `source_id` or canonicalized `url` (`FR-02`)—never matching across distinct folders/paths solely by filename stem. Reserve normalized document stem matching strictly for version-family tracking (`VERSION_UPGRADE` / `SUPERSEDED_OLDER`).
   - Add `DocumentVersionInfo` parser:
     - **Periodic Report Exemption:** Any document whose title, filename, or URL stem matches `(?i)(?:^|[\s_./-]|(?:\d{4}))(?:Q[1-4]|quarterly|annual|monthly|weekly|daily|biweekly|semiannual|FY\d{2,4}|10-[KQ]|year[- ]end|W\d{1,2}|week[-_]?\d{1,2}|month[-_]?\d{1,2})(?:$|[\s_./-])` (handling delimited names like `Q1_2026_Earnings`, `Daily_Brief_2026-01-15`, `Weekly_Status_W02_2026`, `Monthly_Summary_2026-01`, and concatenated names like `2026Q1_Earnings` or `FY2025Q4`) is classified as periodic-exempt and NEVER participates in version replacement.
     - **Version Family Extraction:** For non-exempt documents, strip trailing/delimited version markers (`v1`, `v1.2.3`, `rev2`, `r3`, `draft-1`, `(2)`, ISO date `2025-01-15`) to obtain `doc_family` and a comparable version sort key `(kind_rank, tuple_or_date)`.
     - If a strictly newer version arrives for a tracked `doc_family`, classify as `VERSION_UPGRADE` referencing the superseded `StateEntry` (`source_id` + `notebooklm_id`). If an older version arrives after a newer version is already synced, classify as `SUPERSEDED_OLDER` (skip).

#### Gherkin Scenarios
```gherkin
Feature: 30.1 Logical Idempotency, Versioned Replacement and State URL Persistence

  Scenario: Skipping re-upload when only whitespace or line endings change
    Given an already synced source document with raw content and CRLF line endings
    When the same document is re-ingested with LF line endings and extra spaces outside code fences
    Then DeduplicationService classifies the document as UNCHANGED via logical_hash

  Scenario: Preserving semantic differences inside fenced code blocks and case changes
    Given an already synced Markdown document containing a fenced Python code block
    When the indentation inside the fenced code block or text casing changes
    Then DeduplicationService produces a distinct logical_hash and classifies the document as MODIFIED

  Scenario: Replacing an older versioned document locally and remotely when a newer version arrives
    Given a synced non-periodic document "Architecture_Spec_v1.md" with a remote NotebookLM ID
    When "Architecture_Spec_v2.md" is ingested
    Then DeduplicationService marks it as VERSION_UPGRADE replacing "Architecture_Spec_v1.md" locally and queuing remote deletion after upload

  Scenario: Preserving annual, quarterly, monthly, weekly, and daily reports without cross-period version replacement
    Given synced periodic reports "Q1_2026_Earnings.pdf", "Annual_Report_FY2025.pdf", "Monthly_Summary_2026-01.pdf", "Weekly_Status_W02_2026.md", and "Daily_Brief_2026-01-15.md"
    When "Q2_2026_Earnings.pdf", "Annual_Report_FY2026.pdf", "Monthly_Summary_2026-02.pdf", "Weekly_Status_W03_2026.md", and "Daily_Brief_2026-01-16.md" are ingested
    Then both periodic reports remain preserved independently without version replacement

  Scenario: Persisting StateEntry url and backfilling logical_hash across state.json round-trips
    Given a legacy state.json entry missing logical_hash and a new StateEntry with a source URL
    When AtomicJsonStateRepository loads and re-saves state.json
    Then StateEntry.url survives round-trip persistence and legacy entries backfill logical_hash cleanly
```

---

### Feature 30.2: Mutation-Triggered Source Compaction & Capacity Re-Packing

- **Feature AC:** Automatically compacts affected sources and re-packs under-capacity `ConsolidatedSource` bundles whenever any source is added, replaced, or deleted, pruning obsolete remote bundles after verified upload, and reporting before/after compaction totals, mutation counts, and per-source size & capacity metrics.
- **Gherkin Feature File:** [mutation_triggered_compaction.feature](../../../tests/features/processing_targets/mutation_triggered_compaction.feature)

#### Design & Contracts
1. **Per-Source Size, Capacity & Mutation Metrics ([models.py](../../../src/notebookbridge/domain/models.py), [notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py)):**
   - Add pure domain dataclass `SourceCapacityMetric(source_id: str, title: str, word_count: int, byte_size: int, capacity_limit_words: int, capacity_used_pct: float, remaining_capacity_words: int)` with `SourceCapacityMetric.from_document(doc, capacity_limit_words)` and `MutationMetrics(added_count: int, updated_count: int, deleted_count: int, unchanged_skipped_count: int, superseded_skipped_count: int, unextractable_preserved_count: int)`.
   - Attach `before_source_metrics: list[SourceCapacityMetric]`, `after_bundle_metrics: list[SourceCapacityMetric]`, and `mutation_metrics: MutationMetrics` to `CompactionResult`, plus `format_metrics_summary()` for uniform CLI and GUI rendering.
2. **Mutation-Triggered Re-Packing (`SingleNotebookCompactionEngine.apply_source_mutations()` in [notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py) & [pipeline.py](../../../src/notebookbridge/gui/pipeline.py)):**
   - Whenever any source in a target notebook is added, updated/replaced (`MODIFIED` / `VERSION_UPGRADE`), or deleted (`removed_source_ids`), rebuild the active working set for that notebook: remove superseded/deleted source IDs, include newly added/updated sources, strip boilerplate, deduplicate paragraphs, and bin-pack across under-capacity bundles via `ConsolidationService.consolidate(..., max_words=...)` so small additions merge into existing partial-capacity bundles rather than creating fragmented remote sources.
3. **Two-Phase Upload-Then-Prune Safety & Remote ID Tracking (`FR-03`):**
   - Phase 0: Write timestamped local Markdown backup (`create_local_backup()`) prior to any remote call.
   - Phase 1: Upload all compacted/re-packed bundles via `TargetProvider.upload_document()`, capturing the returned remote document ID (`remote_source_id: str`) into `StateEntry.notebooklm_id` (instead of storing `notebook_name`) so subsequent replacements/deletions target the true remote source ID.
   - Phase 2: Only after 100% of Phase 1 uploads succeed, call `TargetProvider.delete_source(notebook_id, remote_source_id)` on superseded/obsolete remote bundle IDs and persist `state.json`. If any Phase 1 upload raises, abort immediately without deleting existing remote sources or corrupting `state.json`.

#### Gherkin Scenarios
```gherkin
Feature: 30.2 Mutation-Triggered Source Compaction, Capacity Re-Packing and Metrics

  Scenario: Compacting and combining a newly added source into an existing under-capacity bundle
    Given a target notebook with an existing under-capacity bundle and a newly added source with boilerplate
    When a source addition mutation runs with max_words_per_bundle capacity remaining
    Then the added source is compacted into a re-packed ConsolidatedSource bundle and reports before/after word counts, mutation counts, and per-source size and capacity metrics

  Scenario: Re-compacting and re-packing remaining sources after version replacement or deletion
    Given a target notebook containing three synced sources across bundles
    When one source is replaced by a newer version and another source is deleted
    Then the remaining active sources are re-compacted without the deleted or superseded content and report updated, deleted, and per-source capacity metrics

  Scenario: Preserving existing remote bundles if compacted replacement upload fails
    Given a target provider whose upload_document call fails mid-mutation
    When mutation-triggered compaction runs
    Then obsolete remote sources are not deleted and state.json is not corrupted
```

---

### Feature 30.3: Cross-Platform, WSL & Windows Resilience Hardening

- **Feature AC:** Resolves OS-native Playwright profiles, falls back to `gui --web` on WSL/headless displays, kills Windows child process trees on timeout, auto-discovers Windows [Tesseract](https://github.com/tesseract-ocr/tesseract), and normalizes cross-OS `SourceID` paths.
- **Gherkin Feature File:** [cross_os_wsl_hardening.feature](../../../tests/features/security_resilience/cross_os_wsl_hardening.feature)

#### Design & Contracts
1. **OS-Native Playwright Profile Resolution ([playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py)):**
   - Extract `resolve_default_playwright_profile_dir()`: on Windows (`sys.platform == "win32"`), resolve `%LOCALAPPDATA%\notebooklm\playwright` (falling back to legacy `~/.config/notebooklm/playwright` if it already exists and `%LOCALAPPDATA%` path does not); on macOS, `~/Library/Application Support/notebooklm/playwright` (with legacy fallback); on Linux/WSL, `~/.config/notebooklm/playwright`. Reject/warn if a WSL session passes a `/mnt/<drive>/...` profile directory to prevent Chromium SQLite locking corruption.
2. **WSL / Headless Display Auto-Fallback ([universal_app.py](../../../src/notebookbridge/gui/universal_app.py)):**
   - Add `should_fallback_to_web_gui(env, platform)`: when running on Linux/WSL (`WSL_DISTRO_NAME` set or `DISPLAY`/`WAYLAND_DISPLAY` unset) and desktop mode is requested without explicit desktop override, automatically switch to `web=True` (`ft.AppView.WEB_BROWSER`) and log an ASCII diagnostic message.
3. **Process-Tree Termination on Timeout ([subprocess_guard.py](../../../src/notebookbridge/services/subprocess_guard.py)):**
   - Use `subprocess.Popen` with `start_new_session=True` on POSIX (sending `os.killpg(proc.pid, signal.SIGKILL)` on timeout) and `CREATE_NEW_PROCESS_GROUP` on Windows (running `taskkill /F /T /PID <pid>` on timeout before cleanup).
4. **Windows Tesseract Auto-Discovery & Path Normalization ([ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py), [state.py](../../../src/notebookbridge/domain/state.py)):**
   - Probe standard Windows install locations (`C:\Program Files\Tesseract-OCR\tesseract.exe`, `C:\Program Files (x86)\Tesseract-OCR\tesseract.exe`, `%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe`) when `tesseract_cmd` is unset and `shutil.which("tesseract")` is `None`.

#### Gherkin Scenarios
```gherkin
Feature: 30.3 Cross-Platform, WSL and Windows Resilience Hardening

  Scenario: Selecting OS-native Playwright profile directories with legacy fallback
    Given Windows, macOS, and Linux environment configurations
    When resolve_default_playwright_profile_dir is invoked
    Then each OS resolves its native app data directory while preserving existing legacy profile folders

  Scenario: Falling back to web GUI mode automatically on WSL or headless displays
    Given a Linux or WSL environment without DISPLAY or WAYLAND_DISPLAY set
    When the Universal GUI launcher is invoked in default mode
    Then it automatically switches to web browser view instead of crashing

  Scenario: Terminating child process trees on Windows subprocess timeout
    Given a guarded Windows subprocess invocation that exceeds its timeout
    When SubprocessGuard handles the timeout
    Then it invokes tree termination for the process PID and raises a domain timeout error

  Scenario: Auto-discovering Windows Tesseract binaries and normalizing cross-OS source paths
    Given a Windows environment with Tesseract installed in Program Files and backslash source paths
    When OCREngineAdapter and IngestionState initialize
    Then Tesseract is discovered automatically and source_id paths normalize consistently
```

---

### Feature 30.4: Extractor, Zero-PII Wizard & `TrayScheduler` Hardening

- **Feature AC:** Adds [BeautifulSoup](https://www.crummy.com/software/BeautifulSoup/) fallback on empty HTML clean (`TD-001`), returns `(text, "")` for DOCX body text (`TD-002`), scrubs `secondary_email` (`TD-003`), and converts `TrayScheduler` polling to `Event.wait` (`TD-021`).
- **Gherkin Feature File:** [tech_debt_extractor_wizard_tray_fixes.feature](../../../tests/features/core_domain/tech_debt_extractor_wizard_tray_fixes.feature)

#### Design & Contracts
1. **`TD-001` ([parsers.py](../../../src/notebookbridge/extractors/parsers.py#L198-L201)):** When `clean_html_to_markdown(raw_html, url=source_url)` returns empty/whitespace, fall back to `BeautifulSoup(raw_html, "html.parser").get_text(separator="\n", strip=True)`.
2. **`TD-002` ([parsers.py](../../../src/notebookbridge/extractors/parsers.py#L294)):** In `_format_docx_paragraph()`, return `(text, "")` for non-heading paragraphs so leading body text does not become `first_heading`.
3. **`TD-003` ([wizard.py](../../../src/notebookbridge/gui/wizard.py#L259-L268)):** Explicitly reset `self.secondary_email = ""` inside `generate_zero_pii_config()`.
4. **`TD-021` ([tray_scheduler.py](../../../src/notebookbridge/adapters/tray_scheduler.py#L162-L168)):** Replace the 20ms `time.sleep` polling loop with condition-based `self._stop_event.wait(timeout=self.interval_seconds)` combined with pause-aware event waiting (`_wake_event` / `_pause_event`).

#### Gherkin Scenarios
```gherkin
Feature: 30.4 Extractor, Zero-PII Wizard and TrayScheduler Hardening

  Scenario: HTMLParserStrategy falls back to BeautifulSoup plain text when markdown cleaning is empty
    Given a short HTML snippet whose boilerplate cleaning returns an empty string
    When HTMLParserStrategy parses the snippet
    Then it returns a non-empty SourceDocument containing the BeautifulSoup extracted plain text

  Scenario: DOCX body paragraphs preceding headings do not populate first_heading metadata
    Given a DOCX document that starts with a normal body paragraph followed by a Heading 1
    When DOCXParserStrategy parses the document
    Then first_heading metadata resolves to the Heading 1 text rather than the body paragraph

  Scenario: Zero-PII wizard config generation explicitly scrubs secondary_email
    Given a SetupWizardController with a populated secondary_email address
    When generate_zero_pii_config is called
    Then secondary_email is scrubbed to empty and omitted from the exported profile

  Scenario: TrayScheduler waits on condition Event with pause awareness instead of polling sleep
    Given a TrayScheduler running with a configured interval
    When the scheduler waits between cycles, pauses, and stops
    Then it blocks on Event.wait without tight polling sleeps and shuts down immediately on stop
```

---

## 3. Capability 31: Live NotebookLM Workspace Sync, GUI Parity, User-First Quick Start Docs & LLOC Telemetry

- **Capability AC:** *Human users can browse all existing [Google NotebookLM](https://notebooklm.google.com) notebooks directly in the [Flet](https://flet.dev) GUI, target an individual notebook for updates/compaction or merge multiple notebooks into a new compacted notebook safely, access all CLI-equivalent workflows plus Quick Ingest and Diff Preview in the GUI, onboard effortlessly via a user-first [README.md](../../../README.md) and platform GUI/CLI Quick Start guides, and track Python LLOC separately for source and tests.*

### Feature 31.1: Live NotebookLM Discovery, Single-Target Update & Multi-Notebook Merge

- **Feature AC:** Implements `list_notebooks()` and `list_sources()` in [Playwright](https://playwright.dev) gateway, supports single-notebook update/compaction (preserving unextractable media/PDFs), and merges multiple notebooks into a collision-safe new notebook.
- **Gherkin Feature File:** [live_notebooklm_sync_and_merge.feature](../../../tests/features/processing_targets/live_notebooklm_sync_and_merge.feature)

#### Design & Contracts
1. **Protocol & Gateway Extensions ([protocols.py](../../../src/notebookbridge/domain/protocols.py), [target.py](../../../src/notebookbridge/domain/target.py), [playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py), [target_provider.py](../../../src/notebookbridge/adapters/target_provider.py)):**
   - Add `list_notebooks() -> list[dict[str, str]]` (`{"id", "title", "source_count"}`) and `list_sources(notebook_id: str) -> list[dict[str, str]]` (`{"id", "title", "kind", "extractable", "content"}`) to `NotebookLMGateway` and `PlaywrightNotebookLMGateway` using fallback selectors in `SELECTOR_FALLBACKS`.
   - Extend the `TargetProvider` protocol in [target.py](../../../src/notebookbridge/domain/target.py) with `delete_source(notebook_id: str, remote_source_id: str) -> bool` and `list_sources(notebook_id: str) -> list[dict[str, str]]`, and implement them across all provider adapters in [target_provider.py](../../../src/notebookbridge/adapters/target_provider.py) (`NotebookLMTargetProvider` delegating to `gateway.delete_source` / `gateway.list_sources`; `AnythingLLMProvider` / `LocalRAGProvider` / `ObsidianTargetProvider` providing typed implementations).
   - `TargetProvider.list_notebooks()` and `list_sources()` surface the live `Remote Notebook Inventory`, catching `InterfaceDriftError` cleanly in GUI presenters with manual-entry fallback.
2. **Single-Target Update/Compaction, Multi-Notebook Merge & CLI/GUI Metrics ([process_targets.py](../../../src/notebookbridge/gui/workspaces/process_targets.py), [cli/__init__.py](../../../src/notebookbridge/cli/__init__.py)):**
   - Display a **Refresh Notebooks** button and live selectable list/checkbox matrix of existing notebooks.
   - Selecting **one notebook** sets it as the active target for new sources or live compaction (fetching remote sources, preserving `extractable=False` items like YouTube/PDF/audio untouched as `skipped_unextractable`, compacting extractable text + new sources, and pruning replaced text bundles only after Phase 1 upload verification).
   - Surface unified **Before -> After Compaction & Mutation Metrics** in both `cli consolidate` / `cli watch` output and the GUI `Process & Targets` metrics panel: before/after word counts & `% saved`, bundle count reduction, per-operation counts (`added`, `updated`, `deleted`, `unchanged_skipped`, `unextractable_preserved`), and a per-source size & capacity breakdown (`source_id`, `word_count`, `byte_size`, `capacity_used_pct` of `max_words`, `remaining_capacity_words`).
   - Selecting **multiple notebooks** runs `MultiNotebookConsolidationEngine` into a **brand-new destination notebook**; if the chosen destination name already exists in the live list or source selection, auto-suggest `<Name> (Merged YYYY-MM-DD)` and block accidental overwrite without explicit confirmation (`FR-05`). Original source notebooks remain untouched.

#### Gherkin Scenarios
```gherkin
Feature: 31.1 Live NotebookLM Discovery, Single-Target Update and Multi-Notebook Merge

  Scenario: Refreshing and listing all existing NotebookLM notebooks in the GUI
    Given an authenticated gateway returning multiple existing NotebookLM notebooks
    When the user clicks Refresh Notebooks in the GUI
    Then all existing notebooks appear in the live inventory for single or multi-selection

  Scenario: Targeting a single existing notebook for source additions and compaction with metrics feedback
    Given a live notebook selected from the GUI inventory or CLI consolidate workflow
    When the user adds, updates, or deletes sources and triggers compaction on that notebook
    Then existing extractable sources and new sources are compacted and synced to that target notebook while CLI and GUI report before/after compaction totals, add/update/delete counts, and each source's size and capacity usage

  Scenario: Merging multiple selected notebooks with compaction into a unique new notebook
    Given two existing notebooks selected in the GUI merge list
    When the user merges them into a new destination notebook name
    Then their extractable sources are compacted into the new notebook while source notebooks stay intact and name collisions are guarded

  Scenario: Preserving unextractable remote sources untouched during live compaction
    Given a live notebook containing both text sources and an unextractable PDF or media source
    When live compaction executes
    Then the unextractable source is preserved untouched and reported as skipped_unextractable
```

---

### Feature 31.2: CLI-to-GUI Parity, Quick Ingest & Dry-Run Diff Preview

- **Feature AC:** Adds GUI controls for JSON `--source-file` consolidate, per-entry `watch` CRUD, `sync-state` upsert, `auth` timeout/headless options, shared active-notebook context, Quick Ingest banner, Diff Preview, and 1-click re-auth.
- **Gherkin Feature File:** [gui_cli_parity_and_quick_ingest.feature](../../../tests/features/setup_presets/gui_cli_parity_and_quick_ingest.feature)

#### Design & Contracts
1. **CLI-to-GUI Parity Controls:**
   - **Process & Targets ([process_targets.py](../../../src/notebookbridge/gui/workspaces/process_targets.py)):** Add **Load Source JSON** (`--source-file` equivalent) to ingest raw JSON document payloads directly.
   - **Monitor & Extract ([monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py)):** Add per-entry Watchlist CRUD controls (add URL/feed/dir, `kind`, `interval_seconds`, `notebook`, `webhook_url`, `webhook_secret`, and remove entry).
   - **State Inspector ([state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py)):** Add **Upsert State Entry** form (`source_id`, `content_hash`, `notebooklm_id`, `url`) plus configurable `auth` timeout/headless/profile controls.
2. **Natural-Use UX Upgrades ([state.py](../../../src/notebookbridge/gui/state.py), [universal_app.py](../../../src/notebookbridge/gui/universal_app.py)):**
   - Add shared `active_notebook` selector in `GuiWorkspaceState` synchronized across all 6 workspaces.
   - Surface a top-level **Quick Ingest** banner/drawer (pick local folder/URL -> pick live notebook -> preview diff -> run) without altering the 6 workspace tabs.
   - Add **Dry-Run Diff Preview** listing `UNCHANGED (Logical)`, `VERSION_UPGRADE`, `NEW`, and `SUPERSEDED_OLDER` counts before upload.
   - Surface a **1-Click Re-Auth** action banner whenever `PlaywrightNotebookLMGateway` reports an unauthenticated session.

#### Gherkin Scenarios
```gherkin
Feature: 31.2 CLI-to-GUI Parity, Quick Ingest and Dry-Run Diff Preview

  Scenario: Importing JSON source-file payloads and upserting state entries directly in the GUI
    Given a valid JSON source payload file and manual state entry fields
    When the user loads the JSON payload in Process & Targets and upserts a state entry in State Inspector
    Then the documents stage for consolidation and the state entry persists in state.json

  Scenario: Managing individual watchlist entries and auth timeout settings in the GUI
    Given the Monitor & Extract and Preflight & Diagnostics GUI panels
    When the user adds or removes a watchlist item with custom interval and sets auth timeout and headless options
    Then the watchlist store updates per entry and auth invocations receive the configured parameters

  Scenario: Running Quick Ingest with shared active-notebook context and dry-run diff preview
    Given a user selecting an active notebook in the shared context bar
    When they stage sources in Quick Ingest and request a dry-run diff preview
    Then all workspaces reflect the active notebook and display logical skip and version replacement counts before sync
```

---

### Feature 31.3: User-First `README.md`, GUI/CLI Quick Starts & LLOC Telemetry

- **Feature AC:** Rewrites [README.md](../../../README.md) for new users with emphasized GUI Quick Start link (`docs/QUICKSTART_GUI.md`), separates CLI onboarding (`docs/QUICKSTART_CLI.md`), and adds `scripts/measure_lloc.py` updating [6_Development_View.md](../../architecture/6_Development_View.md).
- **Gherkin Feature File:** [quickstart_docs_and_lloc_telemetry.feature](../../../tests/features/packaging_ci/quickstart_docs_and_lloc_telemetry.feature)

#### Design & Contracts
1. **Documentation Restructure (ADR 0015 compliant):**
   - Rewrite [README.md](../../../README.md) for prospective/new users: intriguing problem statement & value proposition, real-world use cases, high-level & lower-level capability summary, clear navigation links to deeper docs (`docs/USER_GUIDE.md`, `docs/architecture/`, `docs/adr/`), and an emphasized callout to **`docs/QUICKSTART_GUI.md`**.
   - Create **`docs/QUICKSTART_GUI.md`**: per-platform GUI installation & configuration (Windows `.exe`, macOS `.dmg`, Linux `.deb`/`.rpm`/binary, WSL `--web` fallback) + first-run GUI walkthrough.
   - Create **`docs/QUICKSTART_CLI.md`**: dedicated CLI installation (`uv`), subcommand quick reference, and headless automation examples.
   - Index both new files in [docs/README.md](../../README.md).
2. **Zero-Dependency LLOC Telemetry ([scripts/measure_lloc.py](../../../scripts/README.md), [6_Development_View.md](../../architecture/6_Development_View.md)):**
   - Implement `scripts/measure_lloc.py` using Python's `tokenize` module (`NEWLINE` token count excluding `NL`, `COMMENT`, whitespace, and AST-detected docstrings) separately for `src/notebookbridge/`, `tests/`, and `scripts/`.
   - Support `--json`, `--update-docs`, and `--check-docs` flags; add an informational LLOC step in [scripts/validate_all.sh](../../../scripts/validate_all.sh) and maintain the live LLOC metrics table in [docs/architecture/6_Development_View.md](../../architecture/6_Development_View.md).

#### Gherkin Scenarios
```gherkin
Feature: 31.3 User-First README, GUI and CLI Quick Starts and LLOC Telemetry

  Scenario: Measuring Python LLOC separately for source, tests, and scripts ignoring whitespace and docstrings
    Given sample Python modules containing blank lines, comments, multi-line continuations, and docstrings
    When scripts/measure_lloc.py computes logical lines of code
    Then it reports separate LLOC totals for src, tests, and scripts excluding comments, whitespace, and docstrings

  Scenario: Verifying user-first README, GUI Quick Start, CLI Quick Start, and LLOC metrics integrity
    Given the updated README.md, QUICKSTART_GUI.md, QUICKSTART_CLI.md, and 6_Development_View.md
    When verify_docs_integrity.py and measure_lloc.py --check-docs run
    Then all TOCs, relative links, third-party homepage links, and LLOC metric tables validate cleanly
```

---

### Feature 31.4: Cross-Platform OS Background Scheduling & GUI Schedule Controls

- **Feature AC:** Installs/removes marker-scoped `crontab` (Linux), `launchd` plist (macOS), or `schtasks` (Windows) jobs via `watch` CLI and a non-technical GUI schedule toggle/frequency picker.
- **Gherkin Feature File:** [os_scheduled_background_sync.feature](../../../tests/features/monitoring_diagnostics/os_scheduled_background_sync.feature)

#### Design & Contracts
1. **Cross-Platform `OSSchedulerAdapter` (`src/notebookbridge/adapters/os_scheduler.py`):**
   - Supported frequencies: `hourly` (`0 * * * *`), `daily` (`0 9 * * *`), `weekly` (`0 9 * * 1`), plus custom cron/interval expression.
   - **Linux / WSL:** Reads `crontab -l`, wraps the `notebookbridge watch --run-once ...` command inside `# BEGIN NOTEBOOKBRIDGE SCHEDULE` / `# END NOTEBOOKBRIDGE SCHEDULE` markers so existing unrelated user cron entries remain untouched (`FR-10`), and writes back via `crontab -` guarded by `SubprocessGuard`. On WSL (`WSL_DISTRO_NAME`), checks whether `cron` service is active and returns clear remediation guidance if disabled.
   - **macOS (`darwin`):** Writes `~/Library/LaunchAgents/com.notebookbridge.watch.plist` with `StartInterval` and loads/unloads via `launchctl`.
   - **Windows (`win32`):** Invokes `schtasks /Create /F /SC <HOURLY|DAILY|WEEKLY> /TN NotebookBridgeWatch /TR ...` and `/Delete /F` via `SubprocessGuard`.
2. **CLI & User-Friendly GUI Controls ([cli/__init__.py](../../../src/notebookbridge/cli/__init__.py), [monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py)):**
   - **CLI:** Add `--install-schedule`, `--uninstall-schedule`, `--schedule-status`, and `--schedule-frequency {hourly,daily,weekly}` to `notebookbridge watch`.
   - **GUI (`Monitor & Extract`):** Add a non-technical **Background OS Schedule** card with a simple frequency dropdown (`Hourly`, `Daily`, `Weekly`), target notebook/watchlist binding, **Enable / Disable Schedule** toggle button, and human-readable status text (never requiring raw `crontab` syntax).

#### Gherkin Scenarios
```gherkin
Feature: 31.4 Cross-Platform OS Background Scheduling and GUI Schedule Controls

  Scenario: Installing and uninstalling a non-destructive Linux crontab schedule via CLI
    Given a user with existing unrelated crontab entries on Linux
    When the user runs notebookbridge watch --install-schedule --schedule-frequency daily
    Then a marker-scoped NotebookBridge cron job is installed without altering existing entries and can be removed via --uninstall-schedule

  Scenario: Scheduling background sync from the GUI without manual crontab syntax
    Given a user in the Monitor & Extract workspace selecting a target notebook and Daily frequency
    When the user enables Background OS Schedule in the GUI
    Then OSSchedulerAdapter installs the scheduled sync job and displays a human-readable schedule status

  Scenario: Generating OS-native schedules on Windows schtasks, macOS launchd, and WSL
    Given Windows, macOS, and WSL platform environments
    When OSSchedulerAdapter builds or installs a scheduled background sync job
    Then it selects schtasks on Windows, a LaunchAgents plist on macOS, and crontab with daemon-status guidance on WSL
```

---

## 4. Alternatives Considered

1. **Global Hash Deduplication Without Identity Scoping:** *Rejected by author (`FR-02`):* matching hashes globally discards distinct files that share empty or boilerplate text. Scoping by `source_id`/`url`/stem prevents false skips.
2. **Adding `radon` for LLOC Measurement:** *Rejected by author:* introduces an external dependency for a metric that Python's built-in `tokenize` module computes in ~80 lines with zero extra packages.
3. **Allowing Period-Token Replacements Across Quarterly Reports:** *Rejected by author:* strictly exempting annual/quarterly patterns guarantees historic financial and periodic reports are never silently overwritten.
4. **Deleting Old Bundles Before Upload Verification:** *Rejected by author (`FR-03`):* two-phase backup -> upload -> verify -> prune ensures network or DOM drift errors never cause remote data loss.

---

## 5. Detailed Implementation Plan

### Modified & Created Source Modules (`src/notebookbridge/`)
1. [src/notebookbridge/domain/models.py](../../../src/notebookbridge/domain/models.py): Add `ContentHash.from_logical_payload(text)` (NFC, `CRLF->LF`, non-fence whitespace normalization, case-sensitive), `SourceCapacityMetric`, `MutationMetrics`, and `DocumentVersionInfo` / periodic-report exemption helpers including annual/quarterly/monthly/weekly/daily reports (zero third-party imports).
2. [src/notebookbridge/domain/state.py](../../../src/notebookbridge/domain/state.py): Add `logical_hash`, normalized `source_id` key helper, and `url` round-trip support on `StateEntry`, `SourceState`, and `IngestionState`.
3. [src/notebookbridge/domain/watchlist.py](../../../src/notebookbridge/domain/watchlist.py): Extend `SourceChangeStatus` with `VERSION_UPGRADE` and `SUPERSEDED_OLDER`.
4. [src/notebookbridge/domain/protocols.py](../../../src/notebookbridge/domain/protocols.py) & [src/notebookbridge/domain/target.py](../../../src/notebookbridge/domain/target.py): Extend `NotebookLMGateway` with `list_notebooks()` and `list_sources(notebook_id)`, and extend `TargetProvider` with `delete_source(notebook_id, remote_source_id)` and `list_sources(notebook_id)`.
5. [src/notebookbridge/services/deduplication_service.py](../../../src/notebookbridge/services/deduplication_service.py): Scope `UNCHANGED` hash matching strictly to `source_id`/`url`, add `VERSION_UPGRADE` / `SUPERSEDED_OLDER` detection, and enforce strict periodic report exemption.
6. [src/notebookbridge/services/notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py) & [src/notebookbridge/services/notebook_consolidation.py](../../../src/notebookbridge/services/notebook_consolidation.py): Capture returned `remote_source_id` from `upload_document()` into `StateEntry.notebooklm_id`, implement `apply_source_mutations()` and `compact_live_notebook()` with under-capacity bundle re-packing, unextractable source preservation, strict two-phase backup -> upload -> prune, and before/after + per-source size & capacity metrics.
7. [src/notebookbridge/services/subprocess_guard.py](../../../src/notebookbridge/services/subprocess_guard.py): Add POSIX process-group and Windows `taskkill /F /T /PID` tree cleanup on timeout.
8. [src/notebookbridge/adapters/atomic_json_state.py](../../../src/notebookbridge/adapters/atomic_json_state.py): Persist/load `url` (`TD-022`) and `logical_hash`, backfill legacy entries, and retry transient Windows `PermissionError` on atomic `replace()`.
9. [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py) & [src/notebookbridge/adapters/target_provider.py](../../../src/notebookbridge/adapters/target_provider.py) (plus [src/notebookbridge/gui/targets.py](../../../src/notebookbridge/gui/targets.py) for `ObsidianTargetProvider`): Add `resolve_default_playwright_profile_dir()`, `list_notebooks()`, `list_sources()`, `delete_source()`, and resilient fallback selectors across `TargetProvider` implementations.
10. [src/notebookbridge/adapters/ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py), [src/notebookbridge/adapters/tray_scheduler.py](../../../src/notebookbridge/adapters/tray_scheduler.py), & `src/notebookbridge/adapters/os_scheduler.py` (`31.4`): Add Windows [Tesseract](https://github.com/tesseract-ocr/tesseract) path auto-discovery, refactor `TrayScheduler._run_loop` to `Event.wait` (`TD-021`), and add `OSSchedulerAdapter` (`crontab`, `launchd`, `schtasks`).
11. [src/notebookbridge/extractors/parsers.py](../../../src/notebookbridge/extractors/parsers.py): Add [BeautifulSoup](https://www.crummy.com/software/BeautifulSoup/) fallback on empty HTML clean (`TD-001`) and return `(text, "")` for DOCX non-heading paragraphs (`TD-002`).
12. [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py): Surface before/after compaction + mutation + per-source size/capacity metrics in `consolidate`/`watch`, and add `--install-schedule`/`--uninstall-schedule`/`--schedule-status`/`--schedule-frequency` to `watch`.
13. [src/notebookbridge/gui/wizard.py](../../../src/notebookbridge/gui/wizard.py), [state.py](../../../src/notebookbridge/gui/state.py), [pipeline.py](../../../src/notebookbridge/gui/pipeline.py), [universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [process_targets.py](../../../src/notebookbridge/gui/workspaces/process_targets.py), [monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py), [state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py): Fix `TD-003`, add WSL/headless `--web` auto-fallback, wire shared `active_notebook`, Quick Ingest drawer, Diff Preview, 1-click re-auth banner, live notebook inventory/merge collision guard, before/after & per-source capacity metrics panel, JSON source import, watchlist CRUD, OS schedule GUI toggle/frequency picker, state upsert, and auth timeout/headless controls.

### Tooling, Documentation & BDD Tests
1. `scripts/measure_lloc.py` + [scripts/validate_all.sh](../../../scripts/validate_all.sh) + [scripts/README.md](../../../scripts/README.md): Add zero-dependency Python LLOC calculator and informational gate.
2. [README.md](../../../README.md), `docs/QUICKSTART_GUI.md`, `docs/QUICKSTART_CLI.md`, [docs/README.md](../../README.md), [docs/architecture/6_Development_View.md](../../architecture/6_Development_View.md): Restructure onboarding docs and add LLOC metrics table.
3. Eight Gherkin `.feature` files across `tests/features/{core_domain,processing_targets,security_resilience,setup_presets,monitoring_diagnostics,packaging_ci}/` paired 1:1 with `tests/step_defs/<domain>/test_*.py`.
4. **Post-Approval Workflow:** Update [docs/architecture/](../../architecture/README.md) (`smart-docs`), create `Planned` `.feature` files, generate Superpowers `writing-plans` implementation plan, and submit Stage C Docs-Only PR (`docs/cap30-cap31-review`) prior to Stage D coding.

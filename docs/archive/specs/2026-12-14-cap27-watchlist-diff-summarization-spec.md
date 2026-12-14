# EGM Technical Design Spec: Capability 27 — Periodic Source Monitoring, Change Diff Engine & NotebookLM Summarization

## Table of Contents

- [1. Capability & Acceptance Criteria](#1-capability--acceptance-criteria)
- [2. Stage B Pre-Mortem Hardening Integration](#2-stage-b-pre-mortem-hardening-integration)
- [3. Architecture & Module Boundaries](#3-architecture--module-boundaries)
- [4. Features, Feature ACs & Full Gherkin Scenarios](#4-features-feature-acs--full-gherkin-scenarios)
  - [Feature 27.1: Source Watchlist Scheduler & Conditional Change-Detection Engine](#feature-271-source-watchlist-scheduler--conditional-change-detection-engine)
  - [Feature 27.2: Content Diff Analyzer & Delta Digest Packaging](#feature-272-content-diff-analyzer--delta-digest-packaging)
  - [Feature 27.3: NotebookLM Change Summarization Gateway & Multi-Channel Alerts](#feature-273-notebooklm-change-summarization-gateway--multi-channel-alerts)
- [5. User Story Decomposition](#5-user-story-decomposition)

---

## 1. Capability & Acceptance Criteria

- **Capability:** Capability 27 — Periodic Source Monitoring, Change Diff Engine & [Google NotebookLM](https://notebooklm.google.com) Summarization
- **Related ADRs:** [ADR 0009](../../adr/0009-wsjf-feature-prioritization-matrix.md), [ADR 0014](../../adr/0014-unified-flet-gui-and-e2e-verification-architecture.md), [ADR 0015](../../adr/0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md)
- **Capability Acceptance Criteria (AC):**
  *Users can register a persistent watchlist of web pages, RSS/Atom feeds, media channels, local directories, and cloud folders for periodic background monitoring; accurately detect newly added, modified, and removed content via SHA-256 + HTTP conditional checks and structural diffing without skipping changed URLs; upload delta/diff bundles to target notebooks; and automatically generate and archive NotebookLM "What's New" summaries via [Playwright](https://playwright.dev) with Tray and Webhook notifications.*

---

## 2. Stage B Pre-Mortem Hardening Integration

All 6 Critical/High findings from the Stage B Pre-Mortem Audit against [tray_scheduler.py](../../../src/notebookbridge/adapters/tray_scheduler.py), [deduplication_service.py](../../../src/notebookbridge/services/deduplication_service.py), [playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py), and GUI/CLI callers are hardened directly into this specification (Medium findings `TD-021` and `TD-022` are logged in [tech-debt-register.md](../../backlog/tech-debt-register.md)):

1. **[CRITICAL-1] Preserve `DeduplicationService.is_duplicate()` Legacy URL Contract:** Feature 9.2 ([test_deduplication_service.py](../../../tests/step_defs/processing_targets/test_deduplication_service.py)) asserts `is_duplicate(doc, state) is True` when a URL matches regardless of content hash. Therefore `DeduplicationService.is_duplicate(source, state, *, allow_url_update: bool = False)` keeps `allow_url_update=False` as default for existing callers ([process_targets.py](../../../src/notebookbridge/gui/workspaces/process_targets.py)) and introduces `classify_source_change(source, state) -> SourceChangeStatus` (`NEW`, `UNCHANGED`, `MODIFIED`) + `allow_url_update=True` mode so changed payloads at existing URLs are detected instead of skipped.
2. **[CRITICAL-2] Dedicated Atomic Watchlist & Snapshot Persistence:** [atomic_json_state.py](../../../src/notebookbridge/adapters/atomic_json_state.py) persists only `state.json` entry hashes (`source_id`, `content_hash`, `notebooklm_id`, `last_synced_at`). Rather than overloading `state.json` with large baseline text payloads, Capability 27 introduces `AtomicWatchlistRepository` (`watchlist.json` + per-entry baseline `.txt` snapshots in `snapshots/` written atomically via temp-file + `os.fsync()` + `Path.replace()`), storing `url`, `source_kind`, `interval_seconds`, `etag`, `last_modified`, `last_content_hash`, `last_checked_at`, and `baseline_snapshot_path`.
3. **[CRITICAL-3] Thread-Safe Background Monitoring Without `_tray_sync` Stale Skip:** [monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py) `_tray_sync` currently skips ingestion whenever `snap_state.ingestion_state.entries` is non-empty. Capability 27 routes periodic monitoring cycles through `WatchlistMonitorService.run_cycle()` guarded by an internal `threading.RLock`, ensuring concurrent GUI/CLI and `TrayScheduler` ticks never corrupt `watchlist.json` or skip modified sources.
4. **[CRITICAL-4] Non-Breaking `SummarizationGatewayProtocol` & `InterfaceDriftError` Fallback Chains:** [protocols.py](../../../src/notebookbridge/domain/protocols.py) `NotebookLMGateway` is `@runtime_checkable`; adding a required method directly to it would break existing mock/non-NotebookLM providers. Capability 27 defines a separate `@runtime_checkable class SummarizationGatewayProtocol(Protocol)` implemented by `PlaywrightNotebookLMGateway.summarize_changes(...)`, registers `"summarize_chat"` and `"summary_output"` chains in `SELECTOR_FALLBACKS`, fails closed with `ValidationError` when unauthenticated, and raises `InterfaceDriftError` with scrubbed DOM snapshots on selector drift.
5. **[HIGH-5] CLI Subcommand Count Lockstep (`test_affinity_docs_semver_mermaid.py`):** Adding the 9th CLI subcommand `notebookbridge watch` updates `COMMAND_HANDLERS` in [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py), adds usage examples in [README.md](../../../README.md) and [USER_GUIDE.md](../../USER_GUIDE.md), and updates `assert len(subcommands) == 9` in [test_affinity_docs_semver_mermaid.py](../../../tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py) atomically.
6. **[HIGH-6] Playwright Sync Thread Affinity & Resource Cleanup:** `sync_playwright()` binds to the thread that starts it. When `WatchlistMonitorService` or GUI `PipelineCoordinator.run_background_task()` invokes `PlaywrightNotebookLMGateway.summarize_changes()` on a worker thread, it accepts a gateway factory `Callable[[], PlaywrightNotebookLMGateway]` (creating and closing the Playwright browser context inside that thread via `try...finally: gateway.close()`).

---

## 3. Architecture & Module Boundaries

### Python Toolchain & Dependency Groups (`modern-python`)
- **Zero new external PyPI dependencies:** Uses standard library `difflib`, `hashlib`, `hmac`, `json`, `os`, `threading`, `datetime`, `pathlib` and existing dependencies (`httpx`, `playwright`, `flet`, `tenacity`).
- Strictly typed Python 3.11+ syntax (`from __future__ import annotations`, built-in generics, `StrEnum`, frozen `dataclass` entities) verified with `uv run ty check`, `uv run ruff check .`, `uv run ruff format --check .`, and `uv run pytest`.

### Module Layout (`src/notebookbridge/`)
1. **Domain Layer (`src/notebookbridge/domain/`):**
   - `src/notebookbridge/domain/watchlist.py` *(New)*:
     - `SourceChangeStatus(StrEnum)`: `NEW`, `UNCHANGED`, `MODIFIED`, `ERROR`.
     - `WatchlistSourceKind(StrEnum)`: `WEB_PAGE`, `RSS_FEED`, `MEDIA_CHANNEL`, `LOCAL_DIR`, `CLOUD_FOLDER`.
     - `WatchlistEntry` (`@dataclass`): `entry_id`, `target_uri`, `title`, `notebook_name`, `source_kind`, `interval_seconds`, `enabled`, `etag`, `last_modified`, `last_content_hash`, `last_checked_at`, `baseline_snapshot_path`, `last_summary_path`.
     - `SectionDiff` (`@dataclass(frozen=True)`): `change_type` (`"added" | "modified" | "removed"`), `heading`, `previous_text`, `current_text`.
     - `ContentDelta` (`@dataclass(frozen=True)`): `entry_id`, `target_uri`, `title`, `change_status`, `added_sections`, `modified_sections`, `removed_sections`, `unified_diff`, `has_changes`.
     - `ChangeSummaryArtifact` (`@dataclass(frozen=True)`): `summary_id`, `notebook_id`, `summary_markdown`, `archive_path`, `generated_at`, `changed_entry_ids`.
   - `src/notebookbridge/domain/protocols.py` *(Modified)*:
     - Add `@runtime_checkable class SummarizationGatewayProtocol(Protocol)` with `summarize_changes(self, notebook_id: str, delta_documents: list[SourceDocument], *, prompt: str = "") -> str`.
2. **Services Layer (`src/notebookbridge/services/`):**
   - `src/notebookbridge/services/deduplication_service.py` *(Modified)*:
     - Extend `is_duplicate(source, state, *, allow_url_update: bool = False)` and add `classify_source_change(source, state) -> SourceChangeStatus`.
   - `src/notebookbridge/services/diff_analyzer.py` *(New)*:
     - `ContentDiffAnalyzer`: Computes section-level & `difflib.unified_diff` deltas between prior baseline text and current payload (enforcing a `max_diff_lines: int = 10_000` CPU guard that truncates oversized payloads cleanly before diffing), returning `ContentDelta`, and `package_delta_bundles(deltas, max_words=500_000, notebook_name="default") -> list[ConsolidatedSource]` packaging focused `"What's New"` bundles for [Google NotebookLM](https://notebooklm.google.com) and [Obsidian](https://obsidian.md) archives.
   - `src/notebookbridge/services/watchlist_monitor.py` *(New)*:
     - `WatchlistMonitorService`: Registers/lists/removes `WatchlistEntry` items (validating `http://` / `https://` schemes for `WEB_PAGE` and `RSS_FEED` entries and rejecting `file://` or unknown schemes with `ValidationError`), performs conditional HTTP `GET` (`If-None-Match` / `If-Modified-Since` with `timeout=15.0`, `follow_redirects=True`, `max_redirects=5`, handling `304 Not Modified`) or local directory / callback reads (classifying HTTP 404/410 or deleted local files as `SourceChangeStatus.ERROR` without clobbering prior baselines), classifies changes via `DeduplicationService`, generates `ContentDelta` via `ContentDiffAnalyzer`, uploads changed delta bundles via `TargetProviderRegistry` / `NotebookLMGateway.upload_source()`, invokes `SummarizationGatewayProtocol.summarize_changes()` (type-narrowed via `isinstance(..., SummarizationGatewayProtocol)` using a concise chat prompt after `upload_source()` so NotebookLM chat length ceilings are never exceeded), archives `"What's New"` Markdown summaries atomically, and dispatches `SystemTrayAdapter.notify()` + `WebhookRelayHub.dispatch_event()` (`change_detected` / `summary_generated` signed via `X-NotebookBridge-Signature: sha256=<hex>`).
3. **Adapters Layer (`src/notebookbridge/adapters/`):**
   - `src/notebookbridge/adapters/watchlist_store.py` *(New)*:
     - `AtomicWatchlistRepository`: Thread-safe (`RLock`) atomic JSON persistence for `watchlist.json` and baseline snapshots (`snapshots/<entry_id>.txt`).
   - `src/notebookbridge/adapters/playwright_gateway.py` *(Modified)*:
     - Add `"summarize_chat"` and `"summary_output"` to `SELECTOR_FALLBACKS`.
     - Implement `summarize_changes(self, notebook_id: str, delta_documents: list[SourceDocument], *, prompt: str = "") -> str` raising `ValidationError` when unauthenticated and `InterfaceDriftError` with scrubbed DOM snapshot if selectors fail.
   - `src/notebookbridge/adapters/tray_scheduler.py` *(Reused)*:
     - Scheduled `WatchlistMonitorService.run_cycle()` callback triggers continuous background watchlist checks without overlapping cycles.
4. **CLI & GUI Layer (`src/notebookbridge/cli/`, `src/notebookbridge/gui/`):**
   - `src/notebookbridge/cli/__init__.py` *(Modified)*:
     - Add 9th subcommand `watch` (`--add`, `--list`, `--remove`, `--interval`, `--notebook`, `--run-once`, `--summarize`, `--watchlist-file`, `--archive-dir`, `--webhook-url`, `--webhook-secret`).
   - `src/notebookbridge/gui/state.py`, `src/notebookbridge/gui/workspaces/sources_discovery.py`, `src/notebookbridge/gui/workspaces/monitor_extract.py` *(Modified)*:
     - Store `watchlist_entries` & `change_summaries` in `GuiWorkspaceState`; expose Watchlist Registration & Polling controls in `SourcesDiscoveryWorkspace` and `"What's New"` Summary Viewer + `"Check Watchlist Now"` controls in `MonitorExtractWorkspace` ([Flet](https://flet.dev) responsive layout safe across desktop & mobile viewports).

---

## 4. Features, Feature ACs & Full Gherkin Scenarios

### Feature 27.1: Source Watchlist Scheduler & Conditional Change-Detection Engine
- **Feature AC:** Persists monitored source watchlists and polling intervals, updates `DeduplicationService` & `PipelineCoordinator` so unchanged hashes are skipped while modified payloads at an existing URL are detected via SHA-256 + `ETag`/`Last-Modified`, and runs continuous monitoring cycles in `TrayScheduler` + GUI/CLI.
- **Target Feature File:** `tests/features/sources_discovery/source_watchlist_change_detection.feature`

```gherkin
Feature: 27.1 Source Watchlist Scheduler & Conditional Change-Detection Engine

  Scenario: Registering monitored sources with polling schedule in persistent watchlist
    Given an AtomicWatchlistRepository backed by a temporary watchlist file
    When registering a web URL and a local directory with polling intervals in WatchlistMonitorService
    Then both watchlist entries should persist across repository reloads with valid intervals and default enabled state

  Scenario: Detecting modified content at an existing URL instead of skipping as duplicate
    Given an IngestionState containing a previously synced source URL with an older content hash
    When DeduplicationService checks a SourceDocument from the same URL with updated content under allow_url_update=True
    Then classify_source_change should return MODIFIED and is_duplicate with allow_url_update=True should return False
    And legacy is_duplicate without allow_url_update should preserve backward-compatible True behavior

  Scenario: Skipping unchanged sources via SHA-256 hash and HTTP ETag conditional checks
    Given a registered watchlist URL with stored ETag and baseline SHA-256 content hash
    When WatchlistMonitorService polls the URL and receives HTTP 304 Not Modified or matching payload hash
    Then the source should be classified as UNCHANGED and skipped without generating delta uploads

  Scenario: Running continuous TrayScheduler monitoring cycle updates changed sources
    Given a WatchlistMonitorService wired to TrayScheduler with a changed monitored source
    When TrayScheduler triggers a monitoring cycle via trigger_now or scheduled tick
    Then WatchlistMonitorService should update the entry baseline hash and record the change cycle without blocking
```

---

### Feature 27.2: Content Diff Analyzer & Delta Digest Packaging
- **Feature AC:** Computes structured line/section-level `difflib` deltas (`added`, `modified`, `removed`) between prior baseline snapshots and newly fetched payloads, packaging focused `"What's New"` delta `ConsolidatedSource` bundles for NotebookLM and local [Obsidian](https://obsidian.md) archives.
- **Target Feature File:** `tests/features/processing_targets/content_diff_delta_packaging.feature`

```gherkin
Feature: 27.2 Content Diff Analyzer & Delta Digest Packaging

  Scenario: Computing structured added, modified, and removed section diffs for updated sources
    Given a baseline Markdown document and an updated version with added, modified, and removed sections
    When ContentDiffAnalyzer computes the delta between baseline and updated content
    Then the resulting ContentDelta should categorize added_sections, modified_sections, and removed_sections accurately with has_changes=True

  Scenario: Packaging detected changes into a focused What's New delta bundle
    Given one or more ContentDelta objects with detected changes
    When ContentDiffAnalyzer packages the deltas into What's New bundles under a max_words cap
    Then the produced ConsolidatedSource bundles should include change headers, diff excerpts, and valid SHA-256 ContentHash values

  Scenario: Reporting zero changes when monitored sources match prior baseline
    Given identical baseline and current document payloads
    When ContentDiffAnalyzer computes the delta and attempts to package delta bundles
    Then ContentDelta.has_changes should be False and zero delta ConsolidatedSource bundles should be emitted
```

---

### Feature 27.3: NotebookLM Change Summarization Gateway & Multi-Channel Alerts
- **Feature AC:** Extends `NotebookLMGateway` and `PlaywrightNotebookLMGateway` with `summarize_changes()` (resilient fallback selectors querying NotebookLM chat / Briefing Doc on new/updated diffs), archives Markdown `"What's New"` summaries locally, and dispatches Tray notifications & HMAC Webhook alerts via CLI and GUI.
- **Target Feature File:** `tests/features/processing_targets/notebooklm_change_summarization.feature`

```gherkin
Feature: 27.3 NotebookLM Change Summarization Gateway & Multi-Channel Alerts

  Scenario: Requesting NotebookLM summary of new and updated source diffs via Playwright gateway
    Given an authenticated PlaywrightNotebookLMGateway with a mock page exposing summarize_chat and summary_output selectors
    When calling summarize_changes with focused What's New delta SourceDocuments
    Then the gateway should submit the summarization prompt, wait for summary output, and return non-empty summary text

  Scenario: Triggering InterfaceDriftError with diagnostic DOM snapshot when summary selectors fail
    Given a PlaywrightNotebookLMGateway whose page exposes none of the summarize_chat fallback selectors
    When calling summarize_changes for a notebook
    Then InterfaceDriftError should be raised containing attempted selectors and a scrubbed DOM snapshot

  Scenario: Archiving generated What's New Markdown summary and dispatching Tray and Webhook notifications
    Given a WatchlistMonitorService cycle detecting modified content wired to SystemTrayAdapter and WebhookRelayHub
    When the cycle completes change summarization and archival
    Then a timestamped What's New Markdown summary file should be written atomically and both Tray and HMAC-signed Webhook alerts should be dispatched

  Scenario: Configuring watchlist monitoring and viewing change summaries in GUI and CLI
    Given the notebookbridge watch CLI subcommand and Universal GUI Sources/Monitor workspaces
    When registering a watchlist entry via CLI or GUI and refreshing change summaries
    Then the CLI watch subcommand should exit cleanly and the GUI should persist watchlist entries and display the latest What's New summary
```

---

## 5. User Story Decomposition

1. **Story 1 (Domain Watchlist Models, Atomic Store & `DeduplicationService` Change Classification — Feature 27.1):** Implement `src/notebookbridge/domain/watchlist.py`, `src/notebookbridge/adapters/watchlist_store.py`, and `DeduplicationService.classify_source_change()` + `allow_url_update` flag (`is_duplicate`), plus unit/BDD tests in `tests/step_defs/sources_discovery/test_source_watchlist_change_detection.py` (Scenarios 1–2).
2. **Story 2 (Content Diff Analyzer & Delta Digest Packaging — Feature 27.2):** Implement `src/notebookbridge/services/diff_analyzer.py` (`ContentDiffAnalyzer`) with section-level + `difflib` diffing and `ConsolidatedSource` `"What's New"` bundle packaging, plus BDD tests in `tests/step_defs/processing_targets/test_content_diff_delta_packaging.py` (all 3 scenarios).
3. **Story 3 (Watchlist Monitor Service, Conditional HTTP ETag Polling & `TrayScheduler` Integration — Feature 27.1):** Implement `src/notebookbridge/services/watchlist_monitor.py` (`WatchlistMonitorService`) with conditional `ETag`/`Last-Modified` HTTP polling (`httpx`), `TrayScheduler` cycle execution, and thread-safe baseline updates, completing `tests/step_defs/sources_discovery/test_source_watchlist_change_detection.py` (Scenarios 3–4).
4. **Story 4 (`PlaywrightNotebookLMGateway.summarize_changes()`, Archival, Tray/Webhook Alerts, CLI `watch` & GUI Watchlist/Summary UI — Feature 27.3):** Add `SummarizationGatewayProtocol` in `src/notebookbridge/domain/protocols.py`, `summarize_changes()` + `SELECTOR_FALLBACKS` in `src/notebookbridge/adapters/playwright_gateway.py`, Markdown archival + Tray/HMAC Webhook dispatch in `WatchlistMonitorService`, `notebookbridge watch` CLI subcommand in `src/notebookbridge/cli/__init__.py` (updating `README.md`, `docs/USER_GUIDE.md`, and `test_affinity_docs_semver_mermaid.py`), and GUI Watchlist/Summary controls in `SourcesDiscoveryWorkspace` & `MonitorExtractWorkspace`, plus BDD tests in `tests/step_defs/processing_targets/test_notebooklm_change_summarization.py` (all 4 scenarios).

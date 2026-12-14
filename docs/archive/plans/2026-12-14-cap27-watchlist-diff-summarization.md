# Capability 27: Periodic Source Monitoring, Change Diff Engine & NotebookLM Summarization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task after the Stage C Docs-Only Review PR (`docs/cap27-docs-review`) is approved and merged into `master`.

## Table of Contents

- [Overview & Prerequisite Documents](#overview--prerequisite-documents)
- [Global Constraints](#global-constraints)
- [Review Focus](#review-focus)
- [Story 1: Watchlist Domain Models, Atomic Store & Deduplication Change Classification](#story-1-watchlist-domain-models-atomic-store--deduplication-change-classification)
- [Story 2: Content Diff Analyzer & Delta Digest Packaging](#story-2-content-diff-analyzer--delta-digest-packaging)
- [Story 3: Watchlist Monitor Service, Conditional HTTP ETag Polling & TrayScheduler Integration](#story-3-watchlist-monitor-service-conditional-http-etag-polling--trayscheduler-integration)
- [Story 4: Playwright Summarization, Markdown Archival, Tray/Webhook Alerts, CLI & GUI](#story-4-playwright-summarization-markdown-archival-traywebhook-alerts-cli--gui)

---

## Overview & Prerequisite Documents

- **Goal:** Enable persistent watchlist monitoring of web/local/feed/cloud sources, structured `difflib` delta packaging, and automated [Google NotebookLM](https://notebooklm.google.com) `"What's New"` summaries with Tray & HMAC Webhook alerts.
- **Architecture:** Isolates watchlist/snapshot persistence (`AtomicWatchlistRepository` in `watchlist.json` + `snapshots/`) from `state.json`, preserves backward-compatible `DeduplicationService.is_duplicate()`, introduces pure-domain `watchlist.py` + `SummarizationGatewayProtocol`, and runs conditional HTTP/local monitoring cycles via `WatchlistMonitorService` + `TrayScheduler`.
- **Tech Stack:** Python 3.11+ (`difflib`, `hashlib`, `hmac`, `httpx`, [Playwright](https://playwright.dev), [Flet](https://flet.dev)), [uv](https://docs.astral.sh/uv/), [Ruff](https://docs.astral.sh/ruff/), [ty](https://docs.astral.sh/ty/), [pytest-bdd](https://pytest-bdd.readthedocs.io).
- **Spec:** [Capability 27 EGM Spec](../specs/2026-12-14-cap27-watchlist-diff-summarization-spec.md)
- **Architecture Views:** [1_Project_Overview.md](../../architecture/1_Project_Overview.md), [4_Logical_View.md](../../architecture/4_Logical_View.md), [5_Process_View.md](../../architecture/5_Process_View.md), [6_Development_View.md](../../architecture/6_Development_View.md), [8_Scenarios_View.md](../../architecture/8_Scenarios_View.md)
- **ADRs:** [ADR 0009](../../adr/0009-wsjf-feature-prioritization-matrix.md), [ADR 0015](../../adr/0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md)
- **Gate Note:** Per [ADR 0015](../../adr/0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md), Stage D implementation halts until the Docs-Only Review PR (`docs/cap27-docs-review` → `master`) is approved and merged on GitHub.

## Global Constraints

- Zero new external PyPI dependencies (`pyproject.toml` dependencies unchanged); zero `requirements.txt` or `setup.py`.
- Pure domain layer ([src/notebookbridge/domain/](../../../src/notebookbridge/domain/)) must have zero third-party imports.
- Keep `DeduplicationService.is_duplicate(source, state)` default (`allow_url_update=False`) backward-compatible with Feature 9.2 ([test_deduplication_service.py](../../../tests/step_defs/processing_targets/test_deduplication_service.py)).
- Keep `NotebookLMGateway` protocol backward-compatible; expose `summarize_changes()` via a separate `@runtime_checkable class SummarizationGatewayProtocol(Protocol)`.
- All tests MUST be `@scenario`-bound `pytest-bdd` tests under `tests/step_defs/<domain>/test_<topic>.py` with 1:1 feature parity, condition-based waiting (no fixed `sleep` calls), and pass `uv run pytest -p randomly --count=5`.

## Review Focus

1. **Modified URL at Existing Entry:** `DeduplicationService.is_duplicate(..., allow_url_update=True)` returns `False` (and `classify_source_change()` returns `MODIFIED`) when URL matches an existing `StateEntry` with a different hash, while `allow_url_update=False` still returns `True`.
2. **Invalid / Unsafe URL Schemes:** `WatchlistMonitorService.register_entry()` rejects `file://` or unknown URI schemes on `WEB_PAGE` / `RSS_FEED` sources with `ValidationError`.
3. **Deleted Local File or HTTP 404/410:** Polling an inaccessible source records `SourceChangeStatus.ERROR` without overwriting the prior baseline snapshot or crashing `TrayScheduler`.
4. **Oversized Minified Payload Diff:** `ContentDiffAnalyzer` enforces `max_diff_lines = 10_000` so pathological inputs never stall background monitoring threads.
5. **Playwright Thread Affinity & Selector Drift:** `PlaywrightNotebookLMGateway.summarize_changes()` creates/closes its browser context safely in the calling thread (or injected `page_factory`), raises `ValidationError` when unauthenticated, and raises `InterfaceDriftError` with a scrubbed DOM snapshot when selectors fail.

---

## Story 1: Watchlist Domain Models, Atomic Store & Deduplication Change Classification

- **Advances:** Feature 27.1
- **Gherkin Scenarios Covered:** [source_watchlist_change_detection.feature](../../../tests/features/sources_discovery/source_watchlist_change_detection.feature) (Scenarios 1 & 2)
- **Files:**
  - Create: `src/notebookbridge/domain/watchlist.py`
  - Create: `src/notebookbridge/adapters/watchlist_store.py`
  - Modify: [src/notebookbridge/services/deduplication_service.py](../../../src/notebookbridge/services/deduplication_service.py)
  - Create: `tests/step_defs/sources_discovery/test_source_watchlist_change_detection.py`
- **Interfaces:**
  - Produces: `SourceChangeStatus`, `WatchlistSourceKind`, `WatchlistEntry`, `SectionDiff`, `ContentDelta`, `ChangeSummaryArtifact`, `AtomicWatchlistRepository(file_path: Path, snapshots_dir: Path | None = None)`, `DeduplicationService.classify_source_change(source: SourceDocument, state: IngestionState) -> SourceChangeStatus`, `DeduplicationService.is_duplicate(source: SourceDocument, state: IngestionState, *, allow_url_update: bool = False) -> bool`.
- **Steps:**
  - [ ] **Step 1:** Write failing `@scenario` BDD steps (Scenarios 1 & 2) in `tests/step_defs/sources_discovery/test_source_watchlist_change_detection.py` testing `AtomicWatchlistRepository` round-trip persistence and `DeduplicationService.classify_source_change()` / `allow_url_update=True` vs `False`.
  - [ ] **Step 2:** Verify Red (`uv run pytest tests/step_defs/sources_discovery/test_source_watchlist_change_detection.py -q --tb=short --no-cov`).
  - [ ] **Step 3:** Implement pure domain dataclasses/enums in `src/notebookbridge/domain/watchlist.py`, thread-safe (`RLock` + `os.fsync` + `Path.replace`) `AtomicWatchlistRepository` in `src/notebookbridge/adapters/watchlist_store.py`, and `classify_source_change()` / `allow_url_update` in [deduplication_service.py](../../../src/notebookbridge/services/deduplication_service.py).
  - [ ] **Step 4:** Verify Green:
    - `uv run pytest -p randomly --count=5 tests/step_defs/sources_discovery/test_source_watchlist_change_detection.py tests/step_defs/processing_targets/test_deduplication_service.py -q --tb=short --no-cov`
    - `uv run ty check src && uv run ruff check --quiet . && uv run ruff format --check .`

---

## Story 2: Content Diff Analyzer & Delta Digest Packaging

- **Advances:** Feature 27.2
- **Gherkin Scenarios Covered:** [content_diff_delta_packaging.feature](../../../tests/features/processing_targets/content_diff_delta_packaging.feature) (all 3 scenarios)
- **Files:**
  - Create: `src/notebookbridge/services/diff_analyzer.py`
  - Create: `tests/step_defs/processing_targets/test_content_diff_delta_packaging.py`
- **Interfaces:**
  - Consumes: `ContentDelta`, `SectionDiff`, `SourceChangeStatus` from `notebookbridge.domain.watchlist`; `ConsolidatedSource`, `ContentHash` from [models.py](../../../src/notebookbridge/domain/models.py).
  - Produces: `ContentDiffAnalyzer(max_diff_lines: int = 10_000)` with `compute_delta(entry_id: str, target_uri: str, title: str, baseline_text: str | None, current_text: str) -> ContentDelta` and `package_delta_bundles(deltas: list[ContentDelta], *, notebook_name: str = "default", max_words: int = 500_000) -> list[ConsolidatedSource]`.
- **Steps:**
  - [ ] **Step 1:** Write failing `@scenario` BDD steps for all 3 scenarios in `tests/step_defs/processing_targets/test_content_diff_delta_packaging.py` (added/modified/removed sections, `"What's New"` bundle word cap + SHA-256 hash, zero-change empty result).
  - [ ] **Step 2:** Verify Red (`uv run pytest tests/step_defs/processing_targets/test_content_diff_delta_packaging.py -q --tb=short --no-cov`).
  - [ ] **Step 3:** Implement `ContentDiffAnalyzer` in `src/notebookbridge/services/diff_analyzer.py` using Markdown heading section splitting + `difflib.unified_diff` with `max_diff_lines` truncation guard.
  - [ ] **Step 4:** Verify Green:
    - `uv run pytest -p randomly --count=5 tests/step_defs/processing_targets/test_content_diff_delta_packaging.py -q --tb=short --no-cov`
    - `uv run ty check src && uv run ruff check --quiet . && uv run ruff format --check .`

---

## Story 3: Watchlist Monitor Service, Conditional HTTP ETag Polling & TrayScheduler Integration

- **Advances:** Feature 27.1
- **Gherkin Scenarios Covered:** [source_watchlist_change_detection.feature](../../../tests/features/sources_discovery/source_watchlist_change_detection.feature) (Scenarios 3 & 4)
- **Files:**
  - Create: `src/notebookbridge/services/watchlist_monitor.py`
  - Modify: `tests/step_defs/sources_discovery/test_source_watchlist_change_detection.py`
- **Interfaces:**
  - Consumes: `AtomicWatchlistRepository`, `DeduplicationService`, `ContentDiffAnalyzer`, `TrayScheduler` ([tray_scheduler.py](../../../src/notebookbridge/adapters/tray_scheduler.py)).
  - Produces: `WatchlistMonitorService` (`register_entry(...)`, `list_entries()`, `remove_entry()`, `poll_entry(...)`, `run_cycle(...) -> WatchlistCycleResult`).
- **Steps:**
  - [ ] **Step 1:** Add Scenarios 3 & 4 BDD steps (`HTTP 304 Not Modified` / unchanged hash skip, `TrayScheduler.trigger_now()` cycle update, invalid scheme rejection, and deleted/404 `SourceChangeStatus.ERROR` handling) to `tests/step_defs/sources_discovery/test_source_watchlist_change_detection.py`.
  - [ ] **Step 2:** Verify Red (`uv run pytest tests/step_defs/sources_discovery/test_source_watchlist_change_detection.py -q --tb=short --no-cov`).
  - [ ] **Step 3:** Implement `WatchlistMonitorService` in `src/notebookbridge/services/watchlist_monitor.py` with `RLock` thread safety, `httpx.get(..., timeout=15.0, follow_redirects=True, max_redirects=5)`, scheme validation (`http`/`https`), and atomic baseline/ETag updates.
  - [ ] **Step 4:** Verify Green:
    - `uv run pytest -p randomly --count=5 tests/step_defs/sources_discovery/test_source_watchlist_change_detection.py -q --tb=short --no-cov`
    - `uv run ty check src && uv run ruff check --quiet . && uv run ruff format --check .`

---

## Story 4: Playwright Summarization, Markdown Archival, Tray/Webhook Alerts, CLI & GUI

- **Advances:** Feature 27.3
- **Gherkin Scenarios Covered:** [notebooklm_change_summarization.feature](../../../tests/features/processing_targets/notebooklm_change_summarization.feature) (all 4 scenarios)
- **Files:**
  - Modify: [src/notebookbridge/domain/protocols.py](../../../src/notebookbridge/domain/protocols.py)
  - Modify: [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py)
  - Modify: `src/notebookbridge/services/watchlist_monitor.py` (upload delta bundles + invoke `SummarizationGatewayProtocol` + atomic `"What's New"` Markdown archive + `SystemTrayAdapter.notify()` + `WebhookRelayHub.dispatch_event()` with HMAC)
  - Modify: [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py) (add 9th subcommand `watch`)
  - Modify: [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py), [src/notebookbridge/gui/workspaces/sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py), [src/notebookbridge/gui/workspaces/monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py)
  - Modify: [README.md](../../../README.md), [docs/USER_GUIDE.md](../../USER_GUIDE.md), [tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py](../../../tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py) (`assert len(subcommands) == 9` + `notebookbridge watch` docs)
  - Create: `tests/step_defs/processing_targets/test_notebooklm_change_summarization.py`
- **Interfaces:**
  - Produces: `SummarizationGatewayProtocol.summarize_changes()`, `PlaywrightNotebookLMGateway.summarize_changes()`, `handle_watch(args)` CLI handler (`notebookbridge watch`).
- **Steps:**
  - [ ] **Step 1:** Write failing `@scenario` BDD steps for all 4 scenarios in `tests/step_defs/processing_targets/test_notebooklm_change_summarization.py`.
  - [ ] **Step 2:** Verify Red (`uv run pytest tests/step_defs/processing_targets/test_notebooklm_change_summarization.py -q --tb=short --no-cov`).
  - [ ] **Step 3:** Implement `SummarizationGatewayProtocol`, `PlaywrightNotebookLMGateway.summarize_changes()` (`SELECTOR_FALLBACKS["summarize_chat"]` / `"summary_output"` + `InterfaceDriftError`), archival + Tray/Webhook alerts in `WatchlistMonitorService`, `notebookbridge watch` CLI, GUI Watchlist & `"What's New"` Summary controls, and affinity docs/test count sync (`9` subcommands).
  - [ ] **Step 4:** Verify Green:
    - `uv run pytest -p randomly --count=5 tests/step_defs/processing_targets/test_notebooklm_change_summarization.py tests/step_defs/packaging_ci/test_affinity_docs_semver_mermaid.py -q --tb=short --no-cov`
    - `uv run python scripts/verify_docs_integrity.py && uv run ty check src && uv run ruff check --quiet . && uv run ruff format --check .`

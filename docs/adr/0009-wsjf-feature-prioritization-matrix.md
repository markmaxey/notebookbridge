# ADR 9: Dependency-First WSJF Capability & Feature Prioritization Matrix

## Context, Taxonomy & WSJF Formula
Work is prioritized by **Prerequisite Dependency Capabilities** then **WSJF** ($\frac{\text{Cost of Delay}}{\text{Job Size}}$, where $\text{CoD} = \text{User Value} + \text{Time Criticality} + \text{Risk Reduction}$; Gemini API token cost = **$0.00**), structured as **Capability** (with Capability AC) -> **Feature** (with Feature AC + Gherkin scenarios) -> **User Story** (TDD slice). Completed Capabilities 0–26 are archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md) (`v1.0.0`–`v3.4.0`).

---

### Capability 28: Nightly MacBook Pro / macOS CI, Cross-Platform Linux Parity & Deterministic E2E Hardening (Integrated — Pending `v3.4.1` Trunk Release)
*Depends on Capability 26 (`v3.4.0`) CI/GUI/E2E baseline; prerequisite stability & MacBook Pro verification gate ahead of Capability 27.*
- **Capability AC:** *MacBook Pro (`macos-latest` Apple Silicon `arm64`) and Intel Mac (`macos-15-intel` `x86_64`) builds and full quality gates run automatically every night at 07:00 UTC without `continue-on-error` (triggering GitHub failure emails without impacting `master`'s CI badge); [release.yml](../../.github/workflows/release.yml) produces properly named `arm64` and `x86_64` macOS binaries; Playwright GUI E2E and BDD suites pass `-p randomly --count=5` deterministically via per-session `NotebookBridgeUniversalApp` isolation and condition-based waits; and Linux CI locally verifies `multiprocessing` `spawn`, symlinked `/private/var` `tmp_path` resolution, mocked `darwin`/`win32` branches, and multi-viewport Playwright sweeps.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **28.1** | **Nightly MacBook Pro / macOS CI Workflow & Release Arch Alignment ([ci_macos_nightly.yml](../../.github/workflows/ci_macos_nightly.yml), [.github/workflows/release.yml](../../.github/workflows/release.yml))** | Adds scheduled `0 7 * * *` + `workflow_dispatch` macOS CI matrix (`macos-latest` Apple Silicon + `macos-15-intel` `x86_64`, `fail-fast: false`, no `continue-on-error`, diagnostics upload) and aligns [release.yml](../../.github/workflows/release.yml) to emit `notebookbridge-macos-arm64` and `notebookbridge-macos-x86_64`. | [tests/features/90_macos_nightly_ci_workflow.feature](../../tests/features/90_macos_nightly_ci_workflow.feature) | 40 | 1 | **40.00** | Integrated (`feat/cap28-macos-nightly-ci` @ `98f2d5e`) |
| **28.2** | **Deterministic Flet Web Session Isolation & Wait Hardening ([universal_app.py](../../src/notebookbridge/gui/universal_app.py), [tests/e2e/gui/](../../tests/e2e/gui/))** | Isolates per-WebSocket-session `NotebookBridgeUniversalApp` instances in `run_universal_app(web=True)`, hardens `test_80`/`test_82` tab & session isolation, fixes [test_74a_gui_state_pipeline.py](../../tests/step_defs/test_74a_gui_state_pipeline.py) `.resolve()`, and replaces fixed `time.sleep`/`wait_for_timeout` calls with condition-based waits so `-p randomly --count=5` passes cleanly. | [tests/features/91_gui_session_determinism.feature](../../tests/features/91_gui_session_determinism.feature) | 42 | 2 | **21.00** | Integrated (`fix/cap28-e2e-determinism` @ `d596b36`) |
| **28.3** | **Cross-Platform Linux Parity Suite & Multi-Viewport Sweeps ([parallel_extractor.py](../../src/notebookbridge/services/parallel_extractor.py), [test_92_gui_viewport_sweep_e2e.py](../../tests/e2e/gui/test_92_gui_viewport_sweep_e2e.py))** | Adds `mp_start_method` (`spawn`) support to `ParallelExtractor`, normalizes `.resolve()` across 4 flagged `tmp_path` test files, adds `/private/var` symlink simulation & mocked `darwin`/`win32` BDD scenarios, and sweeps desktop (`1280x800`, `1440x900`) and mobile (`375x667`, `390x844`, `412x915`) Playwright viewports. | [tests/features/92_cross_platform_linux_parity.feature](../../tests/features/92_cross_platform_linux_parity.feature) | 38 | 2 | **19.00** | Integrated (`feat/cap28-cross-platform-parity` @ `b0c2a78`) |

#### Gherkin Traceability Matrix
- **Feature 28.1: Nightly MacBook Pro / macOS CI Workflow & Release Arch Alignment**
  - **File:** [tests/features/90_macos_nightly_ci_workflow.feature](../../tests/features/90_macos_nightly_ci_workflow.feature) (`Feature: 28.1 Nightly MacBook Pro and macOS CI Workflow and Release Architecture`)
    - `Scenario: Nightly macOS CI triggers at 07:00 UTC on Apple Silicon and Intel without continue-on-error`
    - `Scenario: Release workflow builds properly named arm64 and x86_64 macOS binaries`
- **Feature 28.2: Deterministic Flet Web Session Isolation & Wait Hardening**
  - **File:** [tests/features/91_gui_session_determinism.feature](../../tests/features/91_gui_session_determinism.feature) (`Feature: 28.2 Deterministic Flet Web Session Isolation and Wait Hardening`)
    - `Scenario: Separate Flet web client connections receive isolated NotebookBridgeUniversalApp sessions`
    - `Scenario: Background scheduler and dashboard shutdown verification use condition-based waits`
- **Feature 28.3: Cross-Platform Linux Parity Suite & Multi-Viewport Sweeps**
  - **File:** [tests/features/92_cross_platform_linux_parity.feature](../../tests/features/92_cross_platform_linux_parity.feature) (`Feature: 28.3 Cross-Platform Linux Parity Suite and Multi-Viewport Sweeps`)
    - `Scenario: ParallelExtractor executes batch parsing cleanly under multiprocessing spawn context`
    - `Scenario: Symlinked temporary directory paths simulate macOS /private/var resolution parity`
    - `Scenario: Mocked darwin and win32 platform branches produce valid diagnostics, regex, and installer outputs`
    - `Scenario: Playwright Chromium renders all desktop and mobile viewports without horizontal overflow`

---

### Capability 27: Periodic Source Monitoring, Change Diff Engine & NotebookLM Summarization (Planned)
*Depends on Capability 1 Playwright gateway, Capability 3 `TrayScheduler`, Capability 9–13 deduplication/hash state, and Capability 26 production GUI gateway wiring.*
- **Capability AC:** *Users can register a persistent watchlist of web pages, RSS/Atom feeds, media channels, local directories, and cloud folders for periodic background monitoring; accurately detect newly added, modified, and removed content via SHA-256 + HTTP conditional checks and structural diffing without skipping changed URLs; upload delta/diff bundles to target notebooks; and automatically generate and archive NotebookLM "What's New" summaries via Playwright with Tray and Webhook notifications.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **27.1** | **Source Watchlist Scheduler & Conditional Change-Detection Engine ([tray_scheduler.py](../../src/notebookbridge/adapters/tray_scheduler.py), [deduplication_service.py](../../src/notebookbridge/services/deduplication_service.py))** | Persists monitored source watchlists and polling intervals, updates `DeduplicationService` & `PipelineCoordinator` so unchanged hashes are skipped while modified payloads at an existing URL are detected via SHA-256 + `ETag`/`Last-Modified`, and runs continuous monitoring cycles in `TrayScheduler` + GUI/CLI. | `tests/features/87_source_watchlist_change_detection.feature` | 38 | 2 | **19.00** | Planned |
| **27.2** | **Content Diff Analyzer & Delta Digest Packaging** | Computes structured line/section-level `difflib` deltas (`added`, `modified`, `removed`) between prior baseline snapshots and newly fetched payloads, packaging focused "What's New" delta `ConsolidatedSource` bundles for NotebookLM and local Obsidian archives. | `tests/features/88_content_diff_delta_packaging.feature` | 36 | 2 | **18.00** | Planned |
| **27.3** | **NotebookLM Change Summarization Gateway & Multi-Channel Alerts ([playwright_gateway.py](../../src/notebookbridge/adapters/playwright_gateway.py))** | Extends `NotebookLMGateway` and `PlaywrightNotebookLMGateway` with `summarize_changes()` (resilient fallback selectors querying NotebookLM chat / Briefing Doc on new/updated diffs), archives Markdown "What's New" summaries locally, and dispatches Tray notifications & HMAC Webhook alerts via CLI and GUI. | `tests/features/89_notebooklm_change_summarization.feature` | 36 | 3 | **12.00** | Planned |

#### Gherkin Traceability Matrix
- **Feature 27.1: Source Watchlist Scheduler & Conditional Change-Detection Engine ([tray_scheduler.py](../../src/notebookbridge/adapters/tray_scheduler.py), [deduplication_service.py](../../src/notebookbridge/services/deduplication_service.py))**
  - **File:** `tests/features/87_source_watchlist_change_detection.feature` (`Feature: 27.1 Source Watchlist Scheduler & Conditional Change-Detection Engine`)
    - `Scenario: Registering monitored sources with polling schedule in persistent watchlist`
    - `Scenario: Detecting modified content at an existing URL instead of skipping as duplicate`
    - `Scenario: Skipping unchanged sources via SHA-256 hash and HTTP ETag conditional checks`
    - `Scenario: Running continuous TrayScheduler monitoring cycle updates changed sources`
- **Feature 27.2: Content Diff Analyzer & Delta Digest Packaging**
  - **File:** `tests/features/88_content_diff_delta_packaging.feature` (`Feature: 27.2 Content Diff Analyzer & Delta Digest Packaging`)
    - `Scenario: Computing structured added, modified, and removed section diffs for updated sources`
    - `Scenario: Packaging detected changes into a focused What's New delta bundle`
    - `Scenario: Reporting zero changes when monitored sources match prior baseline`
- **Feature 27.3: NotebookLM Change Summarization Gateway & Multi-Channel Alerts ([playwright_gateway.py](../../src/notebookbridge/adapters/playwright_gateway.py))**
  - **File:** `tests/features/89_notebooklm_change_summarization.feature` (`Feature: 27.3 NotebookLM Change Summarization Gateway & Multi-Channel Alerts`)
    - `Scenario: Requesting NotebookLM summary of new and updated source diffs via Playwright gateway`
    - `Scenario: Triggering InterfaceDriftError with diagnostic DOM snapshot when summary selectors fail`
    - `Scenario: Archiving generated What's New Markdown summary and dispatching Tray and Webhook notifications`
    - `Scenario: Configuring watchlist monitoring and viewing change summaries in GUI and CLI`

## Status
Accepted (Updated for Capabilities 0 through 28 alignment with Domain Taxonomy, ADR 14, and Requirements Hierarchy).

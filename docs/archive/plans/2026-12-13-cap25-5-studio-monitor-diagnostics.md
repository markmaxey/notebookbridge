# Feature 25.5: Audio Studio, Monitor, Tray, State Inspector & Diagnostics GUI Workspace Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Wire the remaining production backend services across the **Audio Studio**, **Monitor & Extract**, and **State, Settings & Diagnostics** workspaces (`PodcastHostProfile` + `AudioStudioService` + `AudioDownloaderService` + `CitationVerificationService`, live `HardenedEventHub` + `SessionRecoveryEngine` + `TrayScheduler`/`SystemTrayAdapter` + `LocalNotebookExporter`, `SourceInspectorDashboard` backed by `AtomicJsonStateRepository` + optional `TargetProvider` retry + sync history JSON export, PII-scrubbed Config JSON portability, `PreflightValidator.check_session_health`, `DiagnosticExporter`, `GitHubBugReporter` `markmaxey/notebookbridge`, `FriendlyErrorTranslator`, and `HelpLinker` with Flet `1.1.4` `page.show_dialog`/`ft.UrlLauncher`), and verify all 6 scenarios in [tests/features/78_gui_studio_monitor_diagnostics.feature](../../../tests/features/78_gui_studio_monitor_diagnostics.feature).

**Architecture:** Implement backend parity extensions in [src/notebookbridge/services/validation.py](../../../src/notebookbridge/services/validation.py), [src/notebookbridge/gui/dashboard.py](../../../src/notebookbridge/gui/dashboard.py), and [src/notebookbridge/cli/bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py) while keeping all existing tests (`test_19`, `test_27`, `test_55`, `test_74`, `test_74a`) backward-compatible. Upgrade the modular Flet `1.1.4` workspace builders ([audio_studio.py](../../../src/notebookbridge/gui/workspaces/audio_studio.py), [monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py), [state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py)) to share `GuiWorkspaceState` and offload blocking calls through `PipelineCoordinator.run_background_task`.

**Tech Stack:** Python 3.11+, `uv`, `flet>=1.1.4`, `httpx`, `pytest-bdd>=9.0.1`, `ruff`, `ty`.

**Spec:** [docs/superpowers/specs/2026-12-12-cap25-universal-gui-parity-e2e-spec.md](../specs/2026-12-12-cap25-universal-gui-parity-e2e-spec.md) and [docs/superpowers/specs/2026-12-12-cap25-pre-mortem-audit.md](../specs/2026-12-12-cap25-pre-mortem-audit.md).

## Global Constraints

- **Toolchain:** Use `uv` exclusively (`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check`). Python 3.11+ idioms (`pathlib`, built-in generics, `X | Y`).
- **BDD Mandate:** ALL new and updated tests MUST use Gherkin `.feature` files (`tests/features/*.feature`) and `pytest-bdd` step definitions (`tests/step_defs/test_*.py`).
- **Flet `1.1.4` APIs:** Use `ft.Tabs(length=..., content=ft.Column([ft.TabBar(...), ft.TabBarView(...)]))`, `field.error`, `page.show_dialog()` / `page.pop_dialog()`, and `ft.UrlLauncher` on `page.services`.
- **Strict Scope:** Only modify the files assigned to Feature 25.5. Preserve all existing `test_74` and `test_74a` button labels and control contracts.

## User Story & Scenario Mapping

- **Story 25.5.1** (*Scenario 1 — Audio Studio & Citation Lineage*): Full `PodcastHostProfile` form (`focus_prompt`, `tone`, `target_length_minutes`, `language`), `AudioStudioService` + `AudioDownloaderService` via `coordinator.run_background_task`, and `CitationVerificationService.build_lineage_graph` in [src/notebookbridge/gui/workspaces/audio_studio.py](../../../src/notebookbridge/gui/workspaces/audio_studio.py).
- **Story 25.5.2** (*Scenarios 2 & 3 — Live Monitor, Tray, Checkpoints & Notebook Extractor*): Live `HardenedEventHub` feed, `SessionRecoveryEngine` inspect/resume/purge, `TrayScheduler` + `SystemTrayAdapter` (`Start Tray`, `Pause Tray`, `Trigger Now` + `coordinator.attach_tray_scheduler`), `Launch WebDashboard`, and `LocalNotebookExporter` (`--compact`, `max_words`) in [src/notebookbridge/gui/workspaces/monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py).
- **Story 25.5.3** (*Scenarios 4, 5 & 6 — State Inspector, Config Portability, Preflight & Diagnostics*): `PreflightValidator.check_session_health`, `SourceInspectorDashboard` (`retry_handler`, `state_repo`), `GitHubBugReporter` (`markmaxey/notebookbridge`), and full UI wiring in [src/notebookbridge/gui/workspaces/state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py).

---

### Task 1: Backend Contracts (`validation.py`, `dashboard.py`, `bug_reporter.py`) & Feature 25.5 Failing BDD Suite

**Files:**
- Modify: [src/notebookbridge/services/validation.py](../../../src/notebookbridge/services/validation.py)
- Modify: [src/notebookbridge/gui/dashboard.py](../../../src/notebookbridge/gui/dashboard.py)
- Modify: [src/notebookbridge/cli/bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py)
- Modify: [tests/features/layer11_6_bug_reporter.feature](../../../tests/features/layer11_6_bug_reporter.feature)
- Create: `tests/features/78_gui_studio_monitor_diagnostics.feature`
- Create: `tests/step_defs/test_78_gui_studio_monitor_diagnostics.py`

**Interfaces:**
- `PreflightValidator.check_session_health(self, endpoint: str = "https://notebooklm.google.com", user_data_dir: str | Path = "~/.config/notebooklm/playwright", timeout: float = 0.5) -> ValidationResult`
- `SourceInspectorDashboard.__init__(self, state: IngestionState | None = None, retry_handler: Callable[[str], str] | None = None, state_repo: StateRepository | None = None) -> None`
- `GitHubBugReporter.build_github_issue_url(..., repo: str = "markmaxey/notebookbridge", ...)`

- [ ] **Step 1: Write `tests/features/78_gui_studio_monitor_diagnostics.feature` and `tests/step_defs/test_78_gui_studio_monitor_diagnostics.py` covering all 6 scenarios from Spec Section 3.5, and update `tests/features/layer11_6_bug_reporter.feature` for `markmaxey/notebookbridge`.**

- [ ] **Step 2: Run the failing tests (`test_78` and `test_layer11_6_bug_reporter`) to verify TDD red state.**

Run:
```bash
uv run pytest tests/step_defs/test_78_gui_studio_monitor_diagnostics.py tests/step_defs/test_layer11_6_bug_reporter.py --no-cov -v
```
Expected: FAIL on missing `check_session_health`, `retry_handler`/`state_repo` parameters, `markmaxey/notebookbridge` URL, and unwired GUI workspace controls.

- [ ] **Step 3: Implement `PreflightValidator.check_session_health`, `SourceInspectorDashboard` `retry_handler`/`state_repo` hooks, and `GitHubBugReporter` default `repo="markmaxey/notebookbridge"`.**

1. In [src/notebookbridge/services/validation.py](../../../src/notebookbridge/services/validation.py):
   - Add `check_session_health(self, endpoint: str = "https://notebooklm.google.com", user_data_dir: str | Path = "~/.config/notebooklm/playwright", timeout: float = 0.5) -> ValidationResult` extracting cookies from `user_data_dir`, performing `httpx.Client(timeout=timeout, follow_redirects=False).get(endpoint, cookies=cookies)`, measuring `latency_ms`, detecting HTTP redirect status codes (`301`, `302`, `303`, `307`, `308`), and populating `metrics` (`endpoint`, `user_data_dir`, `status_code`, `latency_ms`, `redirected`, `redirect_location`, `cookies_count`).
   - Keep `check_google_session` backward-compatible.
2. In [src/notebookbridge/gui/dashboard.py](../../../src/notebookbridge/gui/dashboard.py):
   - Add optional `retry_handler: Callable[[str], str] | None = None` and `state_repo: StateRepository | None = None` to `SourceInspectorDashboard.__init__`.
   - In `retry_sync_entry(source_id)`, invoke `retry_handler(source_id)` when provided (recording `"FAILED"` event and returning `False` on exception) and persist via `state_repo.save(self.state)` when `state_repo` is provided.
3. In [src/notebookbridge/cli/bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py):
   - Update `repo: str = "markmaxey/notebookbridge"` in `GitHubBugReporter.build_github_issue_url`.

- [ ] **Step 4: Run backward-compatibility and backend tests (`test_layer11_6_bug_reporter`, `test_19`, `test_27`, `test_55`).**

Run:
```bash
uv run pytest tests/step_defs/test_layer11_6_bug_reporter.py tests/step_defs/test_19_gui_dashboard.py tests/step_defs/test_27_source_inspector_dashboard.py tests/step_defs/test_55_preflight_session_health.py --no-cov -v
```
Expected: PASS.

---

### Task 2: Wire `AudioStudioWorkspace` (`audio_studio.py`) — Story 25.5.1

**Files:**
- Modify: [src/notebookbridge/gui/workspaces/audio_studio.py](../../../src/notebookbridge/gui/workspaces/audio_studio.py)

- [ ] **Step 1: Upgrade Studio Generator tab in [src/notebookbridge/gui/workspaces/audio_studio.py](../../../src/notebookbridge/gui/workspaces/audio_studio.py).**

1. Add `target_length_minutes` (`ft.TextField` with positive-integer `field.error` validation) and `language` (`ft.TextField`, default `"en"`) alongside `notebook_id_field`, `focus_prompt_field`, and `tone_dropdown` to construct full `PodcastHostProfile`.
2. Execute `AudioStudioService.generate_overview` + `AudioDownloaderService.download` via `self.coordinator.run_background_task(..., page=page, on_complete=..., on_error=...)`, appending the resulting `AudioDownloadArtifact` to `self.state.audio_artifacts` and displaying artifact paths/size/segment count.

- [ ] **Step 2: Upgrade Citation Lineage tab in [src/notebookbridge/gui/workspaces/audio_studio.py](../../../src/notebookbridge/gui/workspaces/audio_studio.py).**

1. Add minimum confidence field (`min_confidence_field`, default `"0.2"`), `"Verify Citation Lineage"` button, and a `lineage_edges_col` container.
2. Invoke `CitationVerificationService().build_lineage_graph(self.state.audio_artifacts[-1].transcript_segments, self.state.extracted_documents, min_confidence=...)` and render verified `CitationEdge` items (`transcript_node_id -> source_node_id | link_type | confidence`) plus unanchored segment counts.

- [ ] **Step 3: Run Scenario 1 of `test_78_gui_studio_monitor_diagnostics.py` and `test_74`.**

Run:
```bash
uv run pytest tests/step_defs/test_78_gui_studio_monitor_diagnostics.py -k "Audio" --no-cov -v
```
Expected: PASS.

---

### Task 3: Wire `MonitorExtractWorkspace` (`monitor_extract.py`) — Story 25.5.2

**Files:**
- Modify: [src/notebookbridge/gui/workspaces/monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py)

- [ ] **Step 1: Wire Live Event Feed, `SessionRecoveryEngine` checkpoint inspector/resume/purge, and `TrayScheduler` + `SystemTrayAdapter` in Live Monitor & Tray tab.**

1. Subscribe to `self.coordinator.event_hub` (loop-safe via `page.run_task` when `is_page_loop_running(page)`, direct when headless) to stream live `PipelineEvent` entries into a scrollable event feed list and update `progress_text`, `progress_bar`, and `status_text`.
2. Add `"Inspect Checkpoint"` and `"Resume Session"` buttons backed by `SessionRecoveryEngine(self.state.state_dir / "session_checkpoint.json")` alongside `"Purge Checkpoint"`.
3. Create/bind `TrayScheduler` + `SystemTrayAdapter`, attach to `self.coordinator.attach_tray_scheduler(scheduler)`, and add `"Start Tray"`, `"Pause Tray"`, and `"Trigger Now"` controls updating a live tooltip/icon status readout (`tray_adapter.get_tooltip_text()`).

- [ ] **Step 2: Wire `LocalNotebookExporter` in Notebook Extractor tab.**

1. Add `max_words_field` (`field.error` positive-integer validation when compaction is enabled).
2. Invoke `LocalNotebookExporter().extract_notebook_sources(notebook_name_or_id=..., output_dir=..., compact=bool(compact_chk.value), max_words=..., sources=self.state.extracted_documents or None)` inside error-safe handling (`self.record_error(exc, extract_status)`), displaying the written YAML-enriched Markdown file paths.

- [ ] **Step 3: Run Scenarios 2 & 3 of `test_78_gui_studio_monitor_diagnostics.py` and `test_74a`.**

Run:
```bash
uv run pytest tests/step_defs/test_78_gui_studio_monitor_diagnostics.py tests/step_defs/test_74a_gui_state_pipeline.py --no-cov -v
```
Expected: PASS for Scenarios 1–3 and all `test_74a` tests.

---

### Task 4: Wire `StateDiagnosticsWorkspace` (`state_diagnostics.py`) & Verify All Gates — Story 25.5.3

**Files:**
- Modify: [src/notebookbridge/gui/workspaces/state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py)

- [ ] **Step 1: Upgrade State Inspector tab in [src/notebookbridge/gui/workspaces/state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py).**

1. Bind `SourceInspectorDashboard` to `AtomicJsonStateRepository(self.state.state_dir / "state.json")` and an optional `TargetProvider` retry callback (when configured via `app._retry_handler`, `app._target_gateway`, or local/REST backend).
2. Wire `filter_dropdown` (`ALL`, `SYNCED`, `PENDING`, `FAILED`), `search_field` (`Search State Entries`), rendered `entries_column` with word/token stats and per-entry `"Retry"` actions, batch `"Retry Failed Entries"`, and `"Export Sync History JSON"` writing valid JSON to disk (`sync_history.json`).

- [ ] **Step 2: Upgrade Settings & Overrides tab in [src/notebookbridge/gui/workspaces/state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py).**

1. Remove the legacy `_build_settings_overrides_view` override so the full Settings & Overrides tab renders `max_words` (with positive-integer `field.error`), `state_dir`, `downloads_dir`, `log_level`, `auto_compaction`, `target_backend`, and `Reset to Defaults`.
2. Add PII-scrubbed Config JSON Export/Import (`Export Config JSON` scrubbing secrets/emails/paths/tokens/IPs via `sanitize_pii` and redacting `target_api_key`; `Import Config JSON` restoring overrides cleanly and validating `max_words`).

- [ ] **Step 3: Upgrade Preflight & Diagnostics tab in [src/notebookbridge/gui/workspaces/state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py).**

1. Add `session_endpoint_field` and `session_dir_field` + `"Check Session Health"` button invoking `PreflightValidator().check_session_health(...)` and displaying latency, HTTP status code, and redirect metrics alongside `"Run Preflight Check"`.
2. Render `FriendlyErrorTranslator` banner for `self.state.last_error`, `"Export Diagnostics Bundle"` (`DiagnosticExporter` creating PII-scrubbed `diagnostics.zip`), `"Report Bug on GitHub"` (`GitHubBugReporter` generating `markmaxey/notebookbridge` URL + markdown preview), and `HelpLinker` (`"View Help"` modal via `page.show_dialog` + `"Open Help in Browser"` via `ft.UrlLauncher` on `page.services`).

- [ ] **Step 4: Run all Feature 25.5 verification checks, linters, type checker, and full pytest suite.**

Run:
```bash
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pytest tests/step_defs/test_78_gui_studio_monitor_diagnostics.py tests/step_defs/test_layer11_6_bug_reporter.py tests/step_defs/test_19_gui_dashboard.py tests/step_defs/test_27_source_inspector_dashboard.py tests/step_defs/test_55_preflight_session_health.py tests/step_defs/test_74_gui_6workspace_web_dashboard.py tests/step_defs/test_74a_gui_state_pipeline.py --no-cov -v
uv run pytest
```
Expected: ALL tests and quality gates pass with >= 80% coverage.

- [ ] **Step 5: Commit implementation cleanly on `feat/cap25-5-studio-monitor-diagnostics`.**

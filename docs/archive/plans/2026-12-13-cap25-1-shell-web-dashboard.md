# Feature 25.1: Universal GUI 6-Workspace Shell, Packaging Cleanup & Live `WebDashboard` UI Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the legacy Capability 24 placeholder stub views in [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) with the unified 6-workspace Flet `1.1.4` shell, shared `GuiWorkspaceState`, event-loop-safe `PipelineCoordinator`, thread-safe `HardenedEventHub`, live `WebDashboard` UI with dynamic versioning, `web-dashboard` / `gui --web` CLI flags, and cleaned-up PyInstaller packaging.

**Architecture:** Decompose GUI state and async orchestration into [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py), [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py), and modular builders under `src/notebookbridge/gui/workspaces/`, composed by `NotebookBridgeUniversalApp`. Bridge worker threads to WebSocket `asyncio.Queue` subscribers via `loop.call_soon_threadsafe` in [src/notebookbridge/services/hardened_event_hub.py](../../../src/notebookbridge/services/hardened_event_hub.py), and expose `WebDashboard` both standalone (`notebookbridge web-dashboard`) and in-process from the **Monitor & Extract** workspace.

**Tech Stack:** Python 3.11+, `uv`, `flet>=1.1.4`, `flet-web>=1.1.4`, `fastapi>=0.166.0`, `uvicorn>=0.34.0`, `pytest-bdd>=9.0.1`, `ruff`, `ty`.

**Spec:** [docs/superpowers/specs/2026-12-12-cap25-universal-gui-parity-e2e-spec.md](../specs/2026-12-12-cap25-universal-gui-parity-e2e-spec.md) and [docs/superpowers/specs/2026-12-12-cap25-pre-mortem-audit.md](../specs/2026-12-12-cap25-pre-mortem-audit.md).

## Global Constraints

- **Toolchain:** Use `uv` exclusively (`uv add`, `uv sync`, `uv run`). Python 3.11+ idioms (`StrEnum`, `pathlib`, `list[str]`, `X | Y`). Pass `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check`, and `uv run pytest` (coverage >= 80%).
- **BDD Mandate:** ALL new and updated tests MUST use Gherkin `.feature` files (`tests/features/*.feature`) and `pytest-bdd` step definitions (`tests/step_defs/test_*.py`).
- **Flet `1.1.4` APIs:** Use `ft.Tabs(length=N, content=ft.Column([ft.TabBar(...), ft.TabBarView(...)]))`, `page.show_dialog()` / `page.pop_dialog()`, `field.error`, and `ft.UrlLauncher` / `ft.FilePicker` on `page.services` — never Flet 0.x `Tabs(tabs=...)`, `page.launch_url()`, `field.error_text`, or `page.overlay.append(dialog)` for dialogs.
- **Backwards Compatibility:** Preserve all existing `NotebookBridgeUniversalApp` public method names and signatures (`test_70`–`test_73`), plus `VIEW_ALIASES` mapping legacy Capability 24 view names to `(WorkspaceName, subtab_index)`.
- **Version Policy:** Keep [pyproject.toml](../../../pyproject.toml) at `3.2.0` during Feature 25.1 execution; [src/notebookbridge/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py) dynamically reads `notebookbridge.__version__`.
- **Non-Goals:** Do not expose internal CI/build tools (`CISecurityGate`, `CVEAuditService`, `ASTSecurityService`, `SystemBenchmarkRunner`, `SPDXSBOMGenerator`, `PackageDistributionMatrix`).

## Review Focus

1. **Cross-thread `HardenedEventHub.publish_sync` to active `asyncio.Queue` subscribers:** Calling `publish_sync()` from a worker thread (`asyncio.to_thread`) when a WebSocket client's `asyncio.Queue` lives on a different event loop must schedule `loop.call_soon_threadsafe(queue.put_nowait, event)` instead of mutating the queue directly across threads (pinned in Task 1).
2. **Legacy `VIEW_ALIASES` routing:** Callers passing legacy Capability 24 view titles (e.g., `"Settings & Overrides"`, `"Notebook Extractor"`) to `navigate_to_view()` must route to the corresponding new ADR 0014 workspace and set `active_subtabs[workspace]` without raising `ValueError` (pinned in Task 3).
3. **`WebDashboard` CORS hardening when `allow_origins` is default vs `"*"`:** Default configuration must restrict origins to `localhost`/`127.0.0.1` via `allow_origin_regex` (`allow_credentials=True`), and if wildcard `"*"` is explicitly configured, `allow_credentials` must be `False` so browsers do not reject responses (pinned in Task 4).
4. **In-process `WebDashboard` `uvicorn.Server` startup/shutdown on `page.on_disconnect`:** Clicking the WebDashboard launcher in **Monitor & Extract** on an ephemeral port must start `uvicorn.Server` with signal handlers disabled (`install_signal_handlers = lambda: None`), serve `GET /health`, and shut down cleanly via `server.should_exit = True` when `coordinator.shutdown()` or `page.on_disconnect` fires (pinned in Task 5).
5. **PyInstaller spec generation without `flet_web` import failure or legacy `desktop_app`/`notebooklm` leaks:** Generating [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec) must include `flet_web`, `uvicorn`, and all live `notebookbridge.gui.*` modules, exclude `notebookbridge.gui.desktop_app` and `notebooklm/cli.py`, and set `name="notebookbridge"` (pinned in Task 5).

---

### Task 1: Dependencies, Pytest `gui_e2e` Marker & Thread-Safe `HardenedEventHub`

**Files:**
- Modify: [pyproject.toml](../../../pyproject.toml) and [uv.lock](../../../uv.lock)
- Modify: [src/notebookbridge/services/hardened_event_hub.py](../../../src/notebookbridge/services/hardened_event_hub.py)
- Modify: [tests/features/40_hardened_event_hub.feature](../../../tests/features/40_hardened_event_hub.feature)
- Modify: [tests/step_defs/test_40_hardened_event_hub.py](../../../tests/step_defs/test_40_hardened_event_hub.py)

**Interfaces:**
- Produces on `HardenedEventHub`:
  - `subscribe(listener: Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]) -> None` (records running event loop for `asyncio.Queue` if available)
  - `async subscribe_async(listener: Callable[[PipelineEvent], Any] | asyncio.Queue[PipelineEvent]) -> None` (records running event loop)
  - `publish_sync(event: PipelineEvent) -> None` (dispatches to `asyncio.Queue` via `loop.call_soon_threadsafe(queue.put_nowait, event)` when loop is running and differs from current thread/loop)
- Produces in [pyproject.toml](../../../pyproject.toml): `flet-web>=1.1.4`, `uvicorn>=0.34.0`, marker `gui_e2e`.

- [ ] **Step 1: Add `flet-web>=1.1.4` and `uvicorn>=0.34.0` via `uv add` and register `gui_e2e` marker**

Run:
```bash
uv add "flet-web>=1.1.4" "uvicorn>=0.34.0"
```
Then add `"gui_e2e: Playwright rendered-UI end-to-end verification tests"` to `[tool.pytest].markers` in [pyproject.toml](../../../pyproject.toml) and run `uv sync --all-groups`.

- [ ] **Step 2: Write the failing BDD scenario for cross-thread `publish_sync` to `asyncio.Queue`**

In [tests/features/40_hardened_event_hub.feature](../../../tests/features/40_hardened_event_hub.feature), add:
```gherkin
  Scenario: Publishing synchronously from worker thread delivers event safely to async queue subscriber
    Given a HardenedEventHub with an async queue subscriber bound to a running event loop
    When a background worker thread calls publish_sync with event "worker_progress"
    Then the async queue subscriber should receive "worker_progress" on its event loop
```
Implement step definitions in [tests/step_defs/test_40_hardened_event_hub.py](../../../tests/step_defs/test_40_hardened_event_hub.py) running an event loop in a background thread (or `asyncio.new_event_loop()` on thread A while calling `publish_sync` from thread B, asserting `loop.call_soon_threadsafe` delivers the event to `queue.get()`).

- [ ] **Step 3: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_40_hardened_event_hub.py -v --no-cov`
Expected: FAIL because `HardenedEventHub` does not track subscriber loops or call `loop.call_soon_threadsafe`.

- [ ] **Step 4: Implement loop-aware `HardenedEventHub` in `src/notebookbridge/services/hardened_event_hub.py`**

Maintain `self._queue_loops: dict[asyncio.Queue[PipelineEvent], asyncio.AbstractEventLoop] = {}`. In `subscribe()` and `subscribe_async()`, capture `asyncio.get_running_loop()` (ignoring `RuntimeError` when no loop is running). In `unsubscribe()` / `unsubscribe_async()` / pruning, pop from `self._queue_loops`. In `publish_sync()`, when `isinstance(listener, asyncio.Queue)`, look up `target_loop = self._queue_loops.get(listener)`; if `target_loop is not None and target_loop.is_running()`, check if the current running loop differs (or no loop on worker thread) and dispatch via `target_loop.call_soon_threadsafe(listener.put_nowait, event)`; otherwise `listener.put_nowait(event)`.

- [ ] **Step 5: Run tests and quality checks**

Run: `uv run pytest tests/step_defs/test_40_hardened_event_hub.py -v --no-cov && uv run ruff check src/notebookbridge/services/hardened_event_hub.py tests/step_defs/test_40_hardened_event_hub.py && uv run ty check`
Expected: PASS

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml uv.lock src/notebookbridge/services/hardened_event_hub.py tests/features/40_hardened_event_hub.feature tests/step_defs/test_40_hardened_event_hub.py
git commit -m "feat(cap25.1): add flet-web/uvicorn deps, gui_e2e marker, and thread-safe HardenedEventHub"
```

---

### Task 2: Shared GUI State, `FriendlyErrorTranslator`, `PipelineCoordinator` & Modular `workspaces/` Package

**Files:**
- Create: `src/notebookbridge/gui/state.py`
- Create: `src/notebookbridge/gui/pipeline.py`
- Create: `src/notebookbridge/gui/workspaces/__init__.py`
- Create: `src/notebookbridge/gui/workspaces/setup_presets.py`
- Create: `src/notebookbridge/gui/workspaces/sources_discovery.py`
- Create: `src/notebookbridge/gui/workspaces/process_targets.py`
- Create: `src/notebookbridge/gui/workspaces/audio_studio.py`
- Create: `src/notebookbridge/gui/workspaces/monitor_extract.py`
- Create: `src/notebookbridge/gui/workspaces/state_diagnostics.py`
- Create: `tests/features/74_gui_6workspace_web_dashboard.feature` (initial scenarios or dedicated steps)
- Create: `tests/step_defs/test_74_gui_6workspace_web_dashboard.py` (with real in-memory Flet `Session`/`Page` helper)

**Interfaces:**
- Produces in `src/notebookbridge/gui/state.py`:
  - `class WorkspaceName(StrEnum)`: `SETUP_PRESETS = "Setup & Presets"`, `SOURCES_DISCOVERY = "Sources & Discovery"`, `PROCESS_TARGETS = "Process & Targets"`, `AUDIO_STUDIO = "Audio Studio"`, `MONITOR_EXTRACT = "Monitor & Extract"`, `STATE_SETTINGS_DIAGNOSTICS = "State, Settings & Diagnostics"`
  - `VIEW_ALIASES: Final[dict[str, tuple[str, int]]]`
  - `@dataclass(frozen=True) class FriendlyErrorReport`: `title: str`, `user_guidance: str`, `technical_summary: str`, `traceback_text: str`
  - `class FriendlyErrorTranslator`: `@classmethod def translate(cls, exc: BaseException) -> FriendlyErrorReport`
  - `@dataclass class GuiWorkspaceState`: `state_dir: Path`, `downloads_dir: Path`, `active_profile: GatedRegistrationProfile | None = None`, `target_backend: str = "NotebookLM"`, `target_endpoint: str = ""`, `target_api_key: str = ""`, `consolidation_mode: ConsolidationMode = ConsolidationMode.FULL_SYNC`, `max_words: int = 500_000`, `log_level: str = "INFO"`, `auto_compaction: bool = True`, `candidate_sources: list[dict[str, Any]]`, `extracted_documents: list[SourceDocument]`, `consolidated_bundles: list[ConsolidatedSource]`, `ingestion_state: IngestionState`, `audio_artifacts: list[AudioDownloadArtifact]`, `last_error: FriendlyErrorReport | None = None`, `active_subtabs: dict[str, int]`, plus `sync_state_dir(new_dir: Path | str) -> None` and `merge_candidates(items: list[dict[str, Any]]) -> int`.
- Produces in `src/notebookbridge/gui/pipeline.py`:
  - `class ObsidianTargetProvider(TargetProvider)`: `__init__(self, vault_dir: Path | str, exporter: ObsidianExporter | None = None)`
  - `def build_target_provider(backend: str, *, base_url: str = "", api_key: str = "", vault_dir: Path | None = None, gateway: NotebookLMGateway | None = None) -> TargetProvider`
  - `class UnconfiguredAudioGateway` (implements `AudioGatewayProtocol`, raises `ValidationError` on `trigger_audio_overview`)
  - `class UnconfiguredAudioDownloadGateway` (implements `AudioDownloadGatewayProtocol`, raises `ValidationError` on `download_audio_and_transcript`)
  - `class PipelineCoordinator`:
    - `__init__(self, event_hub: HardenedEventHub | None = None, metrics_collector: SystemMetricsCollector | None = None)`
    - `event_hub: HardenedEventHub`, `metrics_collector: SystemMetricsCollector`, `dashboard_url: str | None`
    - `run_background_task(fn, *args, page=None, on_complete=None, on_error=None, **kwargs)`
    - `run_ingestion(workspace_state: GuiWorkspaceState, *, target_gateway: NotebookLMGateway | None = None, progress_callback: Callable[[int, str], None] | None = None) -> dict[str, Any]`
    - `start_dashboard_server(host: str = "127.0.0.1", port: int = 0) -> str`
    - `stop_dashboard_server() -> None`
    - `attach_tray_scheduler(scheduler: Any) -> None`
    - `shutdown() -> None`
- Produces in `src/notebookbridge/gui/workspaces/`:
  - Each workspace module exports a class (`SetupPresetsWorkspace`, `SourcesDiscoveryWorkspace`, `ProcessTargetsWorkspace`, `AudioStudioWorkspace`, `MonitorExtractWorkspace`, `StateDiagnosticsWorkspace`) with `__init__(self, app: Any)` and `build() -> ft.Control` returning valid Flet `1.1.4` `ft.Tabs` + interactive controls (no `"View: ..."` placeholder stubs). `MonitorExtractWorkspace` includes the `Launch WebDashboard` button, runtime mode selector, progress bar, and stage label; `SourcesDiscoveryWorkspace`, `MonitorExtractWorkspace`, and `StateDiagnosticsWorkspace` delegate existing Cap 24 controls/hooks cleanly.

- [ ] **Step 1: Write the failing tests for `GuiWorkspaceState`, `FriendlyErrorTranslator`, `ObsidianTargetProvider`, `PipelineCoordinator`, and `74_gui_6workspace_web_dashboard.feature` (Scenarios 1 & 2)**

Create [tests/features/74_gui_6workspace_web_dashboard.feature](../../../tests/features/74_gui_6workspace_web_dashboard.feature) with all 5 scenarios from the Cap 25 spec Section 3.1, and create [tests/step_defs/test_74_gui_6workspace_web_dashboard.py](../../../tests/step_defs/test_74_gui_6workspace_web_dashboard.py) including a real Flet in-memory `Session`/`Page` mount helper (`InMemoryConnection` + `Session` + `sess.get_page_patch()`) and control-tree inspection helpers (no `MagicMock` `Page`).

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_74_gui_6workspace_web_dashboard.py -v --no-cov`
Expected: FAIL with `ModuleNotFoundError` for `notebookbridge.gui.state` / `pipeline` / `workspaces`.

- [ ] **Step 3: Implement `src/notebookbridge/gui/state.py`, `src/notebookbridge/gui/pipeline.py`, and `src/notebookbridge/gui/workspaces/*.py`**

Implement:
1. `src/notebookbridge/gui/state.py` with `WorkspaceName`, `VIEW_ALIASES`, `FriendlyErrorReport`, `FriendlyErrorTranslator` (scrubbing every error string via `sanitize_pii`), and `GuiWorkspaceState` (with `AtomicJsonStateRepository` sync on `sync_state_dir` and deduplicated `merge_candidates`).
2. `src/notebookbridge/gui/pipeline.py` with `ObsidianTargetProvider`, `build_target_provider`, `UnconfiguredAudioGateway`, `UnconfiguredAudioDownloadGateway`, and `PipelineCoordinator` (loop-safe `run_background_task`, real `run_ingestion` pipeline with `SessionRecoveryEngine` checkpoint create/record/purge + `ConsolidationService` + `TargetProviderRegistry` + `AtomicJsonStateRepository` + `HardenedEventHub` events, and in-process `uvicorn.Server` start/stop using `create_dashboard_server(..., install_signals=False)`).
3. `src/notebookbridge/gui/workspaces/__init__.py` and the 6 workspace modules using verified Flet `1.1.4` `ft.Tabs(length=..., content=ft.Column([ft.TabBar(...), ft.TabBarView(...)]))` with real interactive controls and zero `"View: ..."` placeholder text.

- [ ] **Step 4: Run `ruff` and `ty check` on the new modules**

Run: `uv run ruff check src/notebookbridge/gui/state.py src/notebookbridge/gui/pipeline.py src/notebookbridge/gui/workspaces/ && uv run ty check src/notebookbridge/gui/state.py src/notebookbridge/gui/pipeline.py src/notebookbridge/gui/workspaces/`
Expected: PASS (0 errors). Note: `test_74` still fails on `universal_app.py` / `web_dashboard.py` / `cli` / `packaging` until Tasks 3–5 complete.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/gui/state.py src/notebookbridge/gui/pipeline.py src/notebookbridge/gui/workspaces/
git commit -m "feat(cap25.1): add GuiWorkspaceState, FriendlyErrorTranslator, PipelineCoordinator, and 6-workspace scaffolds"
```

---

### Task 3: Refactor `NotebookBridgeUniversalApp` to 6-Workspace Shell & Reconcile Cap 24 Tests

**Files:**
- Modify: [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py)
- Modify: [tests/features/70_universal_cross_platform_gui.feature](../../../tests/features/70_universal_cross_platform_gui.feature)
- Modify: [tests/step_defs/test_70_universal_cross_platform_gui.py](../../../tests/step_defs/test_70_universal_cross_platform_gui.py)

**Interfaces:**
- Consumes: `WorkspaceName`, `VIEW_ALIASES`, `GuiWorkspaceState`, `PipelineCoordinator`, and the 6 workspace builders from `notebookbridge.gui.workspaces`.
- Produces on `NotebookBridgeUniversalApp`:
  - `__init__(self, form_factor: str = "DESKTOP", headless: bool = False, *, audio_gateway: Any = None, audio_download_gateway: Any = None, target_gateway: Any = None, imap_factory: Any = None)`
  - `VIEW_NAMES` matching `[w.value for w in WorkspaceName]`
  - `navigate_to_view(view_name: str)` supporting canonical names AND `VIEW_ALIASES`
  - `run_universal_app(desktop: bool = True, *, web: bool = False, host: str = "127.0.0.1", port: int = 8550, open_browser: bool = True) -> None`
  - `page.on_disconnect` registering `self.coordinator.shutdown()`.
  - `page.show_dialog()` / `page.pop_dialog()` in `_show_preview_dialog()` / `_close_dialog()`.

- [ ] **Step 1: Update `tests/features/70_universal_cross_platform_gui.feature` & `tests/step_defs/test_70_universal_cross_platform_gui.py` for 6-workspace taxonomy + `VIEW_ALIASES` using real Flet `Session`/`Page`**

Update [70_universal_cross_platform_gui.feature](../../../tests/features/70_universal_cross_platform_gui.feature) to assert the 6 canonical ADR 0014 workspace names (`"Setup & Presets"`, `"Sources & Discovery"`, `"Process & Targets"`, `"Audio Studio"`, `"Monitor & Extract"`, `"State, Settings & Diagnostics"`), add a scenario verifying legacy alias routing (`"Settings & Overrides"` -> `"State, Settings & Diagnostics"` subtab `1`), and update [test_70_universal_cross_platform_gui.py](../../../tests/step_defs/test_70_universal_cross_platform_gui.py) to mount on a real Flet `Session`/`Page` (no `MagicMock` `Page`) and verify `--web` / `--no-browser` dispatch in `run_universal_app`.

- [ ] **Step 2: Run `test_70` and `test_74` (Scenarios 1 & 2) to verify they fail**

Run: `uv run pytest tests/step_defs/test_70_universal_cross_platform_gui.py tests/step_defs/test_74_gui_6workspace_web_dashboard.py -k "70 or rendering_6_workspace or navigating_across_all_6" -v --no-cov`
Expected: FAIL because `universal_app.py` still exposes legacy `VIEW_NAMES` and placeholder `ft.Text("View: ...")`.

- [ ] **Step 3: Refactor `src/notebookbridge/gui/universal_app.py`**

Implement the 6-workspace shell in [universal_app.py](../../../src/notebookbridge/gui/universal_app.py):
- Replace `VIEW_NAMES` and `VIEW_ICONS` with the 6 canonical `WorkspaceName` values and Material icons (`ft.Icons.TUNE`, `ft.Icons.TRAVEL_EXPLORE`, `ft.Icons.ACCOUNT_TREE`, `ft.Icons.GRAPHIC_EQ`, `ft.Icons.MONITOR_HEART`, `ft.Icons.ADMIN_PANEL_SETTINGS`).
- Initialize `self.workspace_state = GuiWorkspaceState()` and `self.coordinator = PipelineCoordinator()`, and bind legacy properties/fields (`_candidate_sources`, `_config_overrides`) to `self.workspace_state` so `test_71`, `test_72`, and `test_73` remain 100% green.
- In `populate_mock_candidate_sources()`, tag items with `"is_mock": True`; in `execute_ingestion_job_async()`, execute `self.coordinator.run_ingestion(...)` when non-mock selected sources exist, while keeping the instant `100%` / `"Ingestion complete"` path when only mock candidates exist.
- In `navigate_to_view()`, resolve `VIEW_ALIASES` before validating against `self._views`, updating `workspace_state.active_subtabs[target_workspace]`.
- In `_build_active_view_content()`, render the corresponding workspace builder from `self._workspaces` (zero `"View: ..."` stubs).
- Update `main(page)` to attach `page.on_disconnect = lambda _e: self.coordinator.shutdown()` and use `page.show_dialog()` / `page.pop_dialog()`.
- Update `run_universal_app(...)` to support `web: bool = False`, `host: str = "127.0.0.1"`, `port: int = 8550`, `open_browser: bool = True` (`ft.AppView.WEB_BROWSER` vs `ft.AppView.FLET_APP_WEB`).

- [ ] **Step 4: Run tests `test_70`–`test_73` and `test_74` (Scenarios 1 & 2)**

Run: `uv run pytest tests/step_defs/test_70_universal_cross_platform_gui.py tests/step_defs/test_71_source_discovery_checklist.py tests/step_defs/test_72_config_overrides_manager.py tests/step_defs/test_73_dual_mode_runtime_progress.py -v --no-cov`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/gui/universal_app.py tests/features/70_universal_cross_platform_gui.feature tests/step_defs/test_70_universal_cross_platform_gui.py
git commit -m "feat(cap25.1): refactor NotebookBridgeUniversalApp to 6-workspace shell with VIEW_ALIASES"
```

---

### Task 4: Live `WebDashboard` UI Upgrade, Dynamic Versioning, Exports & `sync_version.py`

**Files:**
- Modify: [src/notebookbridge/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py)
- Modify: [src/notebookbridge/gui/__init__.py](../../../src/notebookbridge/gui/__init__.py)
- Modify: [scripts/sync_version.py](../../../scripts/sync_version.py)
- Modify: [tests/features/34_web_dashboard.feature](../../../tests/features/34_web_dashboard.feature)
- Modify: [tests/step_defs/test_34_web_dashboard.py](../../../tests/step_defs/test_34_web_dashboard.py)

**Interfaces:**
- Produces in [src/notebookbridge/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py):
  - `create_app(event_hub: EventHub | None = None, metrics_collector: SystemMetricsCollector | None = None, *, allow_origins: list[str] | None = None) -> FastAPI`
  - `create_dashboard_server(host: str = "127.0.0.1", port: int = 8000, dashboard: WebDashboard | None = None, *, install_signals: bool = True) -> uvicorn.Server`
  - `serve_web_dashboard(host: str = "127.0.0.1", port: int = 8000, dashboard: WebDashboard | None = None) -> None`
- Exports from [src/notebookbridge/gui/\_\_init\_\_.py](../../../src/notebookbridge/gui/__init__.py): `WorkspaceName`, `GuiWorkspaceState`, `FriendlyErrorTranslator`, `create_dashboard_server`, `serve_web_dashboard`.

- [ ] **Step 1: Update `tests/features/34_web_dashboard.feature` & `tests/step_defs/test_34_web_dashboard.py`**

Update line 42 of [34_web_dashboard.feature](../../../tests/features/34_web_dashboard.feature) from `"NotebookLM Web Dashboard"` to `"NotebookBridge Web Dashboard"`, and add a scenario asserting localhost-safe CORS headers (allowing `http://localhost:8550` with credentials, while avoiding `Access-Control-Allow-Credentials: true` when wildcard origins are explicitly passed).

- [ ] **Step 2: Run `test_34_web_dashboard.py` to verify it fails**

Run: `uv run pytest tests/step_defs/test_34_web_dashboard.py -v --no-cov`
Expected: FAIL because `web_dashboard.py` still serves `"NotebookLM Web Dashboard"` and wildcard CORS.

- [ ] **Step 3: Upgrade `web_dashboard.py`, `gui/__init__.py`, and `scripts/sync_version.py`**

1. In [src/notebookbridge/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py):
   - Import `__version__` from `notebookbridge`.
   - Use `__version__` in `FastAPI(title="NotebookBridge Web Dashboard", version=__version__)`, `/health`, `/api/v1/status`, and `GET /` HTML.
   - Configure `CORSMiddleware`: when `allow_origins is None`, use `allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"` and `allow_credentials=True`; when `allow_origins` contains `"*"`, set `allow_credentials=False`.
   - Upgrade `GET /` HTML to render `NotebookBridge Web Dashboard`, `v{__version__}`, live status badge, CPU/RAM metrics elements updated by JS `WebSocket` on `/ws/metrics` (with `/api/v1/metrics` fetch hydration), live event feed updated by JS `WebSocket` on `/ws/status` (with `/api/v1/events` fetch hydration), and an interactive event-emit form (`POST /api/v1/events/emit`).
   - Implement `create_dashboard_server(...)` returning `uvicorn.Server` (clearing `server.install_signal_handlers = lambda: None` when `install_signals=False`) and `serve_web_dashboard(...)`.
2. Export `WorkspaceName`, `GuiWorkspaceState`, `FriendlyErrorTranslator`, `create_dashboard_server`, `serve_web_dashboard` in [src/notebookbridge/gui/\_\_init\_\_.py](../../../src/notebookbridge/gui/__init__.py).
3. Update [scripts/sync_version.py](../../../scripts/sync_version.py) to remove the two hardcoded regex checks on `web_dashboard.py` (which now imports `__version__` dynamically).

- [ ] **Step 4: Run `test_34_web_dashboard.py` and `scripts/sync_version.py`**

Run: `uv run pytest tests/step_defs/test_34_web_dashboard.py -v --no-cov && uv run python scripts/sync_version.py`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/gui/web_dashboard.py src/notebookbridge/gui/__init__.py scripts/sync_version.py tests/features/34_web_dashboard.feature tests/step_defs/test_34_web_dashboard.py
git commit -m "feat(cap25.1): upgrade WebDashboard live JS UI, dynamic __version__, CORS, and sync_version"
```

---

### Task 5: CLI `web-dashboard` / `gui --web` Flags, PyInstaller Packaging Cleanup & Full Feature 25.1 BDD Verification

**Files:**
- Modify: [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py)
- Modify: [src/notebookbridge/utils/packaging.py](../../../src/notebookbridge/utils/packaging.py)
- Modify: [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec)
- Complete: [tests/step_defs/test_74_gui_6workspace_web_dashboard.py](../../../tests/step_defs/test_74_gui_6workspace_web_dashboard.py)

**Interfaces:**
- Produces in [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py):
  - `gui` flags: `--mobile`, `--web`, `--no-browser`, `--host` (`"127.0.0.1"`), `--port` (`8550`)
  - `web-dashboard` subcommand: `--host` (`"127.0.0.1"`), `--port` (`8000`), `--no-browser`
  - `handle_web_dashboard(args: argparse.Namespace) -> int` in `COMMAND_HANDLERS["web-dashboard"]`

- [ ] **Step 1: Complete `tests/step_defs/test_74_gui_6workspace_web_dashboard.py` steps for Scenarios 3, 4, and 5 (CLI flags, in-process Monitor `Launch WebDashboard` live HTTP check, WebDashboard HTML/API, and PyInstaller spec)**

Ensure Scenario 3 tests `build_parser()` for `web-dashboard --host --port --no-browser` and `gui --web --no-browser --host --port`, AND clicks the real `Launch WebDashboard` button inside the mounted **Monitor & Extract** workspace on an ephemeral port (`0`), verifies `GET /health` returns 200 over real HTTP, and shuts the server down via `coordinator.shutdown()`.

- [ ] **Step 2: Run `test_74` and `test_26` to verify Scenario 3 and Scenario 5 fail**

Run: `uv run pytest tests/step_defs/test_74_gui_6workspace_web_dashboard.py tests/step_defs/test_26_ci_pyinstaller.py -v --no-cov`
Expected: FAIL on missing `web-dashboard` CLI subcommand, missing `gui --web`, and `desktop_app` / missing `flet_web` / `uvicorn` in PyInstaller spec.

- [ ] **Step 3: Implement CLI updates and PyInstaller packaging cleanup**

1. In [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py):
   - Add `--web`, `--no-browser`, `--host` (default `"127.0.0.1"`), `--port` (type `int`, default `8550`) to `gui_parser`, and pass them to `run_universal_app(...)` inside `handle_gui`.
   - Add `web-dashboard` subparser (`--host` default `"127.0.0.1"`, `--port` type `int`, default `8000`, `--no-browser` action `"store_true"`) and `handle_web_dashboard` (opening `webbrowser.open(f"http://{args.host}:{args.port}")` only when not `args.no_browser`, then calling `serve_web_dashboard(host=args.host, port=args.port)`). Register `"web-dashboard": handle_web_dashboard` in `COMMAND_HANDLERS`.
2. In [src/notebookbridge/utils/packaging.py](../../../src/notebookbridge/utils/packaging.py) and [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec):
   - Remove `"notebookbridge.gui.desktop_app"` and legacy `src/notebooklm/cli.py` path branches.
   - Add `flet_web` data collection (`try: from PyInstaller.utils.hooks import collect_data_files; flet_web_datas = collect_data_files("flet_web") except Exception: flet_web_datas = []`) passed as `datas=flet_web_datas`.
   - Add all live hiddenimports: `notebookbridge.gui.state`, `notebookbridge.gui.pipeline`, `notebookbridge.gui.workspaces`, `notebookbridge.gui.workspaces.setup_presets`, `notebookbridge.gui.workspaces.sources_discovery`, `notebookbridge.gui.workspaces.process_targets`, `notebookbridge.gui.workspaces.audio_studio`, `notebookbridge.gui.workspaces.monitor_extract`, `notebookbridge.gui.workspaces.state_diagnostics`, `notebookbridge.gui.web_dashboard`, `notebookbridge.gui.bookmark_wizard`, `notebookbridge.gui.desktop_installer`, `notebookbridge.adapters.web`, `notebookbridge.adapters.web.routers`, `notebookbridge.adapters.web.routers.ws`, `notebookbridge.adapters.web.routers.metrics`, `notebookbridge.presets`, `notebookbridge.packaging`, `uvicorn`, `uvicorn.logging`, `uvicorn.loops.auto`, `uvicorn.protocols.http.auto`, `uvicorn.protocols.websockets.auto`, `uvicorn.lifespan.on`, `flet_web`.
   - Set `name="notebookbridge"` in `EXE(...)` inside `DEFAULT_SPEC_CONTENT` in [packaging.py](../../../src/notebookbridge/utils/packaging.py).

- [ ] **Step 4: Run full Feature 25.1 tests and full validation suite**

Run:
```bash
uv run pytest tests/step_defs/test_74_gui_6workspace_web_dashboard.py tests/step_defs/test_26_ci_pyinstaller.py tests/step_defs/test_34_web_dashboard.py tests/step_defs/test_70_universal_cross_platform_gui.py -v --no-cov
./scripts/validate_all.sh
```
Expected: ALL gates pass (`uv sync --all-groups`, `sync_version.py`, `ruff check`, `ruff format --check`, `ty check`, full `pytest` >= 80% coverage, `CISecurityGate`, `validate-mermaid`, `verify_published_packages.py --mock`).

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/cli/__init__.py src/notebookbridge/utils/packaging.py packaging/notebookbridge.spec tests/features/74_gui_6workspace_web_dashboard.feature tests/step_defs/test_74_gui_6workspace_web_dashboard.py
git commit -m "feat(cap25.1): add web-dashboard CLI, gui --web flags, packaging cleanup, and 25.1 BDD suite"
```

---

## Self-Review Check

- **Spec coverage:** Covers Feature 25.1 Stories 25.1.1, 25.1.2, 25.1.3 and Pre-Mortem PM-1 (`flet-web`, `uvicorn`), PM-2 (Flet `1.1.4` APIs), PM-3 (6-workspace taxonomy + `VIEW_ALIASES`), PM-5 (PyInstaller cleanup), PM-6 (`WebDashboard` versioning, CORS, `sync_version.py`), PM-7 (`PipelineCoordinator` + thread-safe `HardenedEventHub` + `on_disconnect`), PM-10 (`gui_e2e` marker), and PM-11 (`web-dashboard` + `gui --web` CLI flags).
- **Type & signature consistency:** `WorkspaceName`, `VIEW_ALIASES`, `GuiWorkspaceState`, `FriendlyErrorTranslator`, `PipelineCoordinator`, `ObsidianTargetProvider`, `build_target_provider`, `create_dashboard_server`, and `serve_web_dashboard` match Section 4.2 of the EGM spec verbatim.
- **BDD compliance:** Every new/modified test uses Gherkin `.feature` files + `pytest-bdd` step definitions.

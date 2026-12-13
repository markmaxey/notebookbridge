# Feature 26.1: Production GUI Gateway Wiring, `auth` Flow, `REMOTE_SERVER` Dispatch & UX Parity Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make 100% of NotebookBridge Flet GUI and CLI authentication, NotebookLM sync, Audio Studio, `REMOTE_SERVER` dispatch, `FilePicker` browse controls, share-link import, detailed source inspection, and global cross-workspace error banners work out of the box without manual gateway injection.

**Architecture:** Update `NotebookLMGateway` and `PlaywrightNotebookLMGateway` to support interactive/persistent authentication, fast unauthenticated session guards, resource cleanup (`close()`), and `AudioDownloadGatewayProtocol`; wire default gateways in `NotebookBridgeUniversalApp` via an `_UNSET` sentinel so explicit `None` test contracts stay valid; break circular imports between `pipeline.py` and `web_dashboard.py` by extracting `src/notebookbridge/gui/targets.py`; add `POST /api/v1/jobs/ingest` with injectable `job_executor`; and centralize `FilePicker` helpers and global `_error_banner_container` updates across all 6 workspaces.

**Tech Stack:** Python 3.11+, `uv`, `flet>=1.1.4`, `playwright`, `fastapi`, `uvicorn`, `httpx`, `pydantic`, `pytest-bdd`, `ty`, `ruff`.

**Spec:** [docs/superpowers/specs/2026-12-13-cap26-production-parity-bdd-sbom-docs-spec.md](../specs/2026-12-13-cap26-production-parity-bdd-sbom-docs-spec.md)

## Global Constraints

- Exclusive `uv` usage (`uv run pytest`, `uv run ty check`, `uv run ruff check .`, `uv run ruff format --check .`); never invoke bare `python` or `pip`.
- 100% Gherkin BDD: every test must live in `tests/features/81_gui_production_parity_ux.feature` and `@scenario`-decorated functions in `tests/step_defs/test_81_gui_production_parity_ux.py`.
- Preserve backward compatibility for existing unit tests calling `build_target_provider("NotebookLM", gateway=None)`, `UnconfiguredAudioGateway`, `WebDashboard()`, and minimal test host stubs (`_HostAppStub`, `_MinimalHost`, `_FallbackHost`).
- Keep `Playwright` lazy-imported inside `handle_auth()` so `notebookbridge --help` and CLI unit tests never import `playwright.sync_api` eagerly.
- Isolate `NOTEBOOKLM_USER_DATA_DIR` to an empty temporary directory in [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py) and [tests/step_defs/test_74_gui_6workspace_web_dashboard.py](../../../tests/step_defs/test_74_gui_6workspace_web_dashboard.py).
- Use `"Clear Error"` (never `"Dismiss"`) on the global error banner action button, and tighten Playwright drawer scrim locators to `re.compile(r"^Dismiss$")`.

## Review Focus

- Calling `select_notebook()`, `upload_source()`, `trigger_audio_overview()`, or `download_audio_and_transcript()` without `page_factory` and without saved session cookies in `user_data_dir` must fail fast with `ValidationError` rather than launching headless Chromium on `about:blank` -> pinned in Task 2.
- Calling `WebDashboard()` with zero constructor arguments must still succeed, and `POST /api/v1/jobs/ingest` with invalid backend/empty gateway must return HTTP `400` rather than `500` -> pinned in Task 3.
- Triggering `BaseWorkspace.record_error()` on a minimal stub host lacking `_sync_error_banner` or `_error_banner_container` must not raise `AttributeError` -> pinned in Task 4.
- Calling `_sync_error_banner()` on `NotebookBridgeUniversalApp` must update `_error_banner_container` without rebuilding `_content_container` (preserving control identity) -> pinned in Task 4.
- Passing `target_gateway=None` explicitly to `NotebookBridgeUniversalApp(...)` must preserve `None`, whereas omitting it must auto-wire `PlaywrightNotebookLMGateway` -> pinned in Task 2.

---

### Task 1: Story 26.1.1 — `notebookbridge auth` CLI Subcommand, Protocol Alignment & Interactive GUI Auth

**Files:**
- Modify: [src/notebookbridge/domain/protocols.py](../../../src/notebookbridge/domain/protocols.py) (`NotebookLMGateway.authenticate` lines 12-14)
- Modify: [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py) (`__init__`, `_get_page`, `close`, `authenticate` lines 52-116)
- Modify: [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py) (`build_parser`, `handle_auth`, `COMMAND_HANDLERS` lines 145-295)
- Modify: [src/notebookbridge/gui/workspaces/state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py) (`_build_preflight_diagnostics_tab` `"Authenticate NotebookLM"` button)
- Create: `tests/features/81_gui_production_parity_ux.feature` (Scenario 1)
- Create: `tests/step_defs/test_81_gui_production_parity_ux.py` (Scenario 1 bindings)

**Interfaces:**
- Consumes: `NOTEBOOKLM_BASE_URL`, `PlaywrightNotebookLMGateway` in [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py); `PipelineCoordinator.run_background_task` in [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py).
- Produces:
  - `NotebookLMGateway.authenticate(self) -> bool | None`
  - `PlaywrightNotebookLMGateway(user_data_dir: str | Path | None = None, *, headless: bool = True, page_factory: Callable[[], Any] | None = None)`
  - `PlaywrightNotebookLMGateway.close(self) -> None`
  - `PlaywrightNotebookLMGateway.authenticate(self, *, timeout_ms: int = 120_000) -> bool`
  - `handle_auth(args: argparse.Namespace) -> int` in [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py)

- [ ] **Step 1: Write failing Scenario 1 in `tests/features/81_gui_production_parity_ux.feature` and `tests/step_defs/test_81_gui_production_parity_ux.py`**

Create `tests/features/81_gui_production_parity_ux.feature` containing the Feature header and Scenario 1 (`Scenario: Authenticating Google NotebookLM session via notebookbridge auth and GUI button`), and write `@scenario` bindings testing:
  - `build_parser().parse_args(["auth", "--user-data-dir", str(tmp_dir), "--headless", "--timeout", "15"])`
  - `main(["auth", "--user-data-dir", str(tmp_dir), "--headless"])` invoking a patched/injected `PlaywrightNotebookLMGateway` and closing it in `finally`
  - Clicking `"Authenticate NotebookLM"` in mounted `StateDiagnosticsWorkspace` (`Preflight & Diagnostics` tab) invokes `authenticate()` with `headless=False` against the configured session path and updates status.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_81_gui_production_parity_ux.py -k "auth" -v`
Expected: FAIL (`argparse` unrecognized argument `auth` / missing `"Authenticate NotebookLM"` button).

- [ ] **Step 3: Implement protocol, gateway `close()` / `authenticate()`, CLI `auth` subcommand, and GUI button**

1. In [src/notebookbridge/domain/protocols.py](../../../src/notebookbridge/domain/protocols.py), update `NotebookLMGateway.authenticate(self) -> bool | None: ...`.
2. In [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py):
   - Change `__init__` parameter `user_data_dir: str | Path | None = None`; resolve `Path(user_data_dir or os.getenv("NOTEBOOKLM_USER_DATA_DIR") or "~/.config/notebooklm/playwright").expanduser()`.
   - Track `self._playwright: Any = None` and `self._context: Any = None` in `_get_page()`.
   - Add `close(self) -> None` closing `self._context` and stopping `self._playwright` with `contextlib.suppress(Exception)` and resetting `_page`, `_context`, `_playwright` to `None`.
   - Implement `authenticate(self, *, timeout_ms: int = 120_000) -> bool`: calls `self._get_page()`, navigates to `NOTEBOOKLM_BASE_URL`, waits for authenticated notebook selector (`",".join(SELECTOR_FALLBACKS["select_notebook"])`) up to `timeout_ms` when `not self.headless` and `hasattr(page, "wait_for_selector")`, persists `storage_state` if supported, closes via `try/finally: self.close()`, and returns `True`.
3. In [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py):
   - Add `auth` subparser with `--user-data-dir` (default `"~/.config/notebooklm/playwright"`), `--headless` (`action="store_true"`), and `--timeout` (`type=float, default=120.0`).
   - Add `handle_auth(args)` lazy-importing `PlaywrightNotebookLMGateway` inside the function, running `gateway.authenticate(timeout_ms=int(args.timeout * 1000))` inside `try/finally: gateway.close()`, catching `DomainError` to print to `stderr` and return `1`, else `0`. Register `"auth": handle_auth` in `COMMAND_HANDLERS`.
4. In [src/notebookbridge/gui/workspaces/state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py):
   - Add `"Authenticate NotebookLM"` `ft.FilledButton` inside `_build_preflight_diagnostics_tab()` using the session directory field value, constructing `PlaywrightNotebookLMGateway(user_data_dir=..., headless=False)` and running `.authenticate()` via `self.coordinator.run_background_task`.

- [ ] **Step 4: Run tests and quality checks**

Run: `uv run pytest tests/step_defs/test_81_gui_production_parity_ux.py -k "auth" -v && uv run ty check && uv run ruff check src/notebookbridge/domain/protocols.py src/notebookbridge/adapters/playwright_gateway.py src/notebookbridge/cli/__init__.py src/notebookbridge/gui/workspaces/state_diagnostics.py tests/step_defs/test_81_gui_production_parity_ux.py`
Expected: PASS, 0 errors.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/domain/protocols.py src/notebookbridge/adapters/playwright_gateway.py src/notebookbridge/cli/__init__.py src/notebookbridge/gui/workspaces/state_diagnostics.py tests/features/81_gui_production_parity_ux.feature tests/step_defs/test_81_gui_production_parity_ux.py
git commit -m "feat(cap26.1): add notebookbridge auth CLI subcommand, GUI login trigger, and gateway close/auth lifecycle"
```

---

### Task 2: Story 26.1.2 — Default Gateway Auto-Wiring, Session Guard & `AudioDownloadGatewayProtocol`

**Files:**
- Modify: [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py) (`has_saved_session`, `_ensure_authenticated_or_page_factory`, `download_audio_and_transcript`, `"download_audio"` fallback selectors)
- Modify: [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`_UNSET`, `__init__`, `main` `on_disconnect`, `run_universal_app`)
- Modify: [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py) (isolate `NOTEBOOKLM_USER_DATA_DIR` in server subprocesses)
- Modify: [tests/step_defs/test_74_gui_6workspace_web_dashboard.py](../../../tests/step_defs/test_74_gui_6workspace_web_dashboard.py) (isolate `NOTEBOOKLM_USER_DATA_DIR` via `monkeypatch` in offline Tier 1 tests)
- Modify: `tests/features/81_gui_production_parity_ux.feature` (Scenario 2)
- Modify: `tests/step_defs/test_81_gui_production_parity_ux.py` (Scenario 2 bindings + `Review Focus` checks)

**Interfaces:**
- Consumes: `AudioDownloadGatewayProtocol` in [src/notebookbridge/services/audio_downloader.py](../../../src/notebookbridge/services/audio_downloader.py); `AudioOverviewArtifactHandle`, `TranscriptSegment` in [src/notebookbridge/domain/audio_studio.py](../../../src/notebookbridge/domain/audio_studio.py).
- Produces:
  - `PlaywrightNotebookLMGateway.has_saved_session(self) -> bool`
  - `PlaywrightNotebookLMGateway.download_audio_and_transcript(self, handle: AudioOverviewArtifactHandle, target_dir: Path) -> tuple[Path, Path, list[TranscriptSegment]]`
  - `NotebookBridgeUniversalApp(..., audio_gateway: Any = _UNSET, audio_download_gateway: Any = _UNSET, target_gateway: Any = _UNSET, imap_factory: Any = None)`

- [ ] **Step 1: Append Scenario 2 to `tests/features/81_gui_production_parity_ux.feature` and bindings in `tests/step_defs/test_81_gui_production_parity_ux.py`**

Verify:
  - Default `NotebookBridgeUniversalApp()` auto-wires `PlaywrightNotebookLMGateway` across `_target_gateway`, `_audio_gateway`, and `_audio_download_gateway`.
  - Explicit `NotebookBridgeUniversalApp(target_gateway=None, audio_gateway=None, audio_download_gateway=None)` preserves `None` on all three attributes.
  - Calling `select_notebook()`, `upload_source()`, `trigger_audio_overview()`, or `download_audio_and_transcript()` on an unauthenticated `PlaywrightNotebookLMGateway` (empty `user_data_dir`, `page_factory=None`) raises `ValidationError` immediately without launching Chromium.
  - `download_audio_and_transcript()` with a mock page/audio URL writes `<artifact_id>.mp3` and `<artifact_id>_transcript.json` atomically into `target_dir` and returns `(audio_path, transcript_path, segments)`.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_81_gui_production_parity_ux.py -k "default wired gateways" -v`
Expected: FAIL (`_target_gateway is None` / `has_saved_session` missing / `download_audio_and_transcript` missing).

- [ ] **Step 3: Implement `has_saved_session()`, `download_audio_and_transcript()`, `_UNSET` gateway auto-wiring, and test env isolation**

1. In [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py):
   - Add `"download_audio"` tuple to `SELECTOR_FALLBACKS`.
   - Add `has_saved_session(self) -> bool`: checks `self.user_data_dir / name` exists and is non-empty for `("storage_state.json", "cookies.json", "Default/Cookies", "Default/Network/Cookies")`.
   - Enforce unauthenticated guard inside `_get_page()` (or helper `_require_session()`): if `self.page_factory is None and not self.has_saved_session()` (outside `authenticate()`), raise `ValidationError("NotebookLM session is not authenticated. Run 'notebookbridge auth' or click 'Authenticate NotebookLM'.")`.
   - Implement `download_audio_and_transcript(self, handle: AudioOverviewArtifactHandle, target_dir: Path) -> tuple[Path, Path, list[TranscriptSegment]]` resolving `"download_audio"` fallback selectors or fetching `handle.audio_url` via `httpx.get`, writing `<artifact_id>.mp3` and `<artifact_id>_transcript.json`, and returning parsed `TranscriptSegment` items.
2. In [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py):
   - Add `_UNSET: Final[Any] = object()` sentinel; when all three gateway kwargs are `_UNSET`, instantiate one shared `PlaywrightNotebookLMGateway()` for `_target_gateway`, `_audio_gateway`, and `_audio_download_gateway` (or per-parameter default if partially omitted); preserve explicit `None`.
   - Close any gateway with callable `.close()` inside `page.on_disconnect` alongside `self.coordinator.shutdown()`.
3. In [tests/e2e/gui/conftest.py](../../../tests/e2e/gui/conftest.py) and [tests/step_defs/test_74_gui_6workspace_web_dashboard.py](../../../tests/step_defs/test_74_gui_6workspace_web_dashboard.py), isolate `NOTEBOOKLM_USER_DATA_DIR` to an empty temporary directory.

- [ ] **Step 4: Run tests and quality checks**

Run: `uv run pytest tests/step_defs/test_81_gui_production_parity_ux.py tests/step_defs/test_74_gui_6workspace_web_dashboard.py -v && uv run ty check && uv run ruff check src/notebookbridge/adapters/playwright_gateway.py src/notebookbridge/gui/universal_app.py tests/e2e/gui/conftest.py tests/step_defs/test_74_gui_6workspace_web_dashboard.py tests/step_defs/test_81_gui_production_parity_ux.py`
Expected: PASS, 0 errors.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/adapters/playwright_gateway.py src/notebookbridge/gui/universal_app.py tests/e2e/gui/conftest.py tests/step_defs/test_74_gui_6workspace_web_dashboard.py tests/features/81_gui_production_parity_ux.feature tests/step_defs/test_81_gui_production_parity_ux.py
git commit -m "feat(cap26.1): auto-wire default Playwright gateways, session guards, and audio download protocol"
```

---

### Task 3: Story 26.1.3 — Decoupled `targets.py` & Real `REMOTE_SERVER` Dispatch to `WebDashboard`

**Files:**
- Create: `src/notebookbridge/gui/targets.py` (`ObsidianTargetProvider`, `build_target_provider`)
- Modify: [src/notebookbridge/utils/packaging.py](../../../src/notebookbridge/utils/packaging.py) & [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec) (add `"notebookbridge.gui.targets"` to `hiddenimports`)
- Modify: [src/notebookbridge/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py) (`RemoteIngestRequest`, `job_executor`, `POST /api/v1/jobs/ingest`)
- Modify: [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py) (re-export `ObsidianTargetProvider`, `build_target_provider`; add `run_remote_ingestion`; inject `job_executor` in `start_dashboard_server`)
- Modify: [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`execute_ingestion_job_async` branching on `_runtime_mode == "REMOTE_SERVER"`)
- Modify: `tests/features/81_gui_production_parity_ux.feature` (Scenario 3)
- Modify: `tests/step_defs/test_81_gui_production_parity_ux.py` (Scenario 3 bindings + `Review Focus` checks)

**Interfaces:**
- Consumes: `ConsolidationService`, `TargetProviderRegistry`, `HardenedEventHub`, `PipelineEvent`.
- Produces:
  - `ObsidianTargetProvider` & `build_target_provider(...)` in `src/notebookbridge/gui/targets.py` (re-exported in `pipeline.py`)
  - `RemoteIngestRequest(BaseModel)` & `POST /api/v1/jobs/ingest` in [src/notebookbridge/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py)
  - `WebDashboard(event_hub=None, metrics_collector=None, *, allow_origins=None, job_executor: Callable[[RemoteIngestRequest], dict[str, Any]] | None = None)`
  - `PipelineCoordinator.run_remote_ingestion(self, workspace_state: GuiWorkspaceState, endpoint: str, *, progress_callback: Callable[[int, str], None] | None = None) -> dict[str, Any]`

- [ ] **Step 1: Append Scenario 3 to `tests/features/81_gui_production_parity_ux.feature` and bindings in `tests/step_defs/test_81_gui_production_parity_ux.py`**

Verify:
  - Bare `WebDashboard()` instantiation succeeds with zero args.
  - `POST /api/v1/jobs/ingest` with `"Obsidian"` + `vault_dir` returns HTTP `200`, writes markdown bundle, and emits `pipeline_progress`/`pipeline_completed` events; invalid/unauthenticated `"NotebookLM"` backend returns HTTP `400` (`DomainError`).
  - `NotebookBridgeUniversalApp` in `REMOTE_SERVER` mode targeting an in-process `PipelineCoordinator.start_dashboard_server()` dispatches via `httpx.post` to `/api/v1/jobs/ingest`, streams/polls `/api/v1/events`, and transitions progress `0 -> 100`.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_81_gui_production_parity_ux.py -k "REMOTE_SERVER" -v`
Expected: FAIL (`404 Not Found` on `/api/v1/jobs/ingest` / local run instead of remote HTTP dispatch).

- [ ] **Step 3: Implement `targets.py`, `WebDashboard` `POST /api/v1/jobs/ingest`, `run_remote_ingestion`, and `REMOTE_SERVER` branch**

1. Extract `ObsidianTargetProvider` and `build_target_provider` into `src/notebookbridge/gui/targets.py` and re-export both in [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py). Add `"notebookbridge.gui.targets"` to `hiddenimports` in [src/notebookbridge/utils/packaging.py](../../../src/notebookbridge/utils/packaging.py) and [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec).
2. In [src/notebookbridge/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py):
   - Add `RemoteIngestRequest(BaseModel)` (`target_backend: str`, `target_endpoint: str = ""`, `target_api_key: str = ""`, `vault_dir: str | None = None`, `max_words: int = 500_000`, `consolidation_mode: str = "full_sync"`, `documents: list[dict[str, str]]`).
   - Accept optional `job_executor: Callable[[RemoteIngestRequest], dict[str, Any]] | None = None` on `WebDashboard.__init__` and `create_app()`.
   - Add `@app.post("/api/v1/jobs/ingest")`: runs `job_executor(request)` or fallback (`ConsolidationService` + `build_target_provider` from `targets.py`), publishes `pipeline_progress` & `pipeline_completed` to `hub`, and catches `DomainError` -> `HTTPException(status_code=400, detail=str(exc))`.
3. In [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py):
   - Add `run_remote_ingestion(...)` serializing `_collect_documents(workspace_state)`, calling `httpx.post(f"{endpoint.rstrip('/')}/api/v1/jobs/ingest", json=...)`, polling `/api/v1/events`, forwarding events to `self.event_hub`, and raising `ValidationError` on HTTP >= 400 or `httpx.HTTPError`.
   - Pass a `job_executor` callback from `PipelineCoordinator.start_dashboard_server()` to `WebDashboard(...)`.
4. In [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py):
   - Branch `_run_real()` in `execute_ingestion_job_async()` on `self._runtime_mode == "REMOTE_SERVER"` to call `self.coordinator.run_remote_ingestion(self.workspace_state, self._server_endpoint, progress_callback=_on_progress)`.

- [ ] **Step 4: Run tests and quality checks**

Run: `uv run pytest tests/step_defs/test_81_gui_production_parity_ux.py tests/step_defs/test_34_web_dashboard.py -v && uv run ty check && uv run ruff check src/notebookbridge/gui/ src/notebookbridge/utils/packaging.py tests/step_defs/test_81_gui_production_parity_ux.py`
Expected: PASS, 0 errors.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/gui/targets.py src/notebookbridge/utils/packaging.py packaging/notebookbridge.spec src/notebookbridge/gui/web_dashboard.py src/notebookbridge/gui/pipeline.py src/notebookbridge/gui/universal_app.py tests/features/81_gui_production_parity_ux.feature tests/step_defs/test_81_gui_production_parity_ux.py
git commit -m "feat(cap26.1): decouple targets.py and implement real REMOTE_SERVER dispatch to WebDashboard"
```

---

### Task 4: Story 26.1.4 — Share Link Import, Token Inspection Modal, Shared `FilePicker` Helpers & Global Error Banner

**Files:**
- Modify: [src/notebookbridge/gui/workspaces/\_base.py](../../../src/notebookbridge/gui/workspaces/_base.py) (`_ensure_file_picker`, `_open_directory_picker`, `_open_file_picker`, `_open_save_file_picker`, defensive `_sync_error_banner` call in `update_page` / `record_error`)
- Modify: [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`_error_banner_container`, `_sync_error_banner`, `"Clear Error"`, `_update_ui`)
- Modify: [src/notebookbridge/gui/workspaces/setup_presets.py](../../../src/notebookbridge/gui/workspaces/setup_presets.py) (reuse `BaseWorkspace` pickers + add `"Import Shared Preset URL"` & `"Import Share Link"` button)
- Modify: [src/notebookbridge/gui/workspaces/sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py) (`"Browse Scan Dir"` button)
- Modify: [src/notebookbridge/gui/workspaces/monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py) (`"Browse Export Dir"` button)
- Modify: [src/notebookbridge/gui/workspaces/state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py) (`"Inspect"` modal + `"Browse History Export"` / `"Browse Import Config"` / `"Browse Export Config"` buttons)
- Modify: [tests/e2e/gui/test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py) (tighten drawer `"Dismiss"` locator to `re.compile(r"^Dismiss$")`)
- Modify: `tests/features/81_gui_production_parity_ux.feature` (Scenarios 4 & 5)
- Modify: `tests/step_defs/test_81_gui_production_parity_ux.py` (Scenarios 4 & 5 bindings + `Review Focus` checks)

**Interfaces:**
- Consumes: `ViralityShareEngine.decode_share_link` in [src/notebookbridge/presets/virality.py](../../../src/notebookbridge/presets/virality.py); `SourceInspectorDashboard.get_detailed_source_inspection` in [src/notebookbridge/gui/dashboard.py](../../../src/notebookbridge/gui/dashboard.py).
- Produces:
  - `BaseWorkspace._ensure_file_picker(self) -> ft.FilePicker | None`
  - `BaseWorkspace._open_directory_picker(...)`, `_open_file_picker(...)`, `_open_save_file_picker(...)`
  - `NotebookBridgeUniversalApp._sync_error_banner(self) -> None`

- [ ] **Step 1: Append Scenarios 4 & 5 to `tests/features/81_gui_production_parity_ux.feature` and bindings in `tests/step_defs/test_81_gui_production_parity_ux.py`**

Verify:
  - Importing a `ViralityShareEngine` URL registers the preset, updates active `target_backend`, and surfaces friendly error on malformed link.
  - Clicking `"Inspect"` on a State Inspector entry opens `ft.AlertDialog` displaying `char_count`, `word_count`, `estimated_tokens`, `content_hash`, `file_type`, `sync_attempts`, and `content_preview`.
  - Global `_error_banner_container` mounts across all 6 workspaces when `last_error` is set, clears when clicking `"Clear Error"`, does not rebuild `_content_container`, and handles minimal host stubs without `_sync_error_banner`.
  - `FilePicker` browse buttons (`"Browse Scan Dir"`, `"Browse Export Dir"`, `"Browse History Export"`, `"Browse Import Config"`, `"Browse Export Config"`) attach `ft.FilePicker` cleanly on a real `ft.Session` and populate target fields.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_81_gui_production_parity_ux.py -v`
Expected: FAIL (missing `"Import Share Link"`, `"Inspect"`, `"Clear Error"` banner, and browse buttons).

- [ ] **Step 3: Implement shared `FilePicker` helpers, UX widgets, and global error banner**

1. Move `_ensure_file_picker`, `_open_directory_picker`, `_open_file_picker` onto `BaseWorkspace` in [src/notebookbridge/gui/workspaces/\_base.py](../../../src/notebookbridge/gui/workspaces/_base.py) and add `_open_save_file_picker`; call `sync_fn = getattr(self.app, "_sync_error_banner", None); if callable(sync_fn): sync_fn()` in `record_error()` and `update_page()`.
2. In [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py), mount `_error_banner_container` above `_content_container` in `main()`, implement `_sync_error_banner()` (button text `"Clear Error"`), and invoke it in `_update_ui()` without replacing `_content_container`.
3. Add `"Import Shared Preset URL"` + `"Import Share Link"` in [setup_presets.py](../../../src/notebookbridge/gui/workspaces/setup_presets.py), `"Browse Scan Dir"` in [sources_discovery.py](../../../src/notebookbridge/gui/workspaces/sources_discovery.py), `"Browse Export Dir"` in [monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py), and `"Inspect"` modal + `"Browse History Export"` / `"Browse Import Config"` / `"Browse Export Config"` in [state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py).
4. Tighten `"Dismiss"` drawer locator in [tests/e2e/gui/test_80_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_80_gui_playwright_browser_e2e.py) to `re.compile(r"^Dismiss$")`.

- [ ] **Step 4: Run full GUI & unit verification**

Run: `uv run pytest tests/step_defs/test_81_gui_production_parity_ux.py tests/step_defs/test_74_gui_6workspace_web_dashboard.py tests/step_defs/test_75_gui_setup_presets_vault.py tests/step_defs/test_78_gui_studio_monitor_diagnostics.py tests/step_defs/test_79_gui_control_tree_e2e_matrix.py -v && uv run ty check && uv run ruff check . && uv run ruff format --check .`
Expected: PASS, 0 warnings/errors.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/gui/workspaces/_base.py src/notebookbridge/gui/universal_app.py src/notebookbridge/gui/workspaces/setup_presets.py src/notebookbridge/gui/workspaces/sources_discovery.py src/notebookbridge/gui/workspaces/monitor_extract.py src/notebookbridge/gui/workspaces/state_diagnostics.py tests/e2e/gui/test_80_gui_playwright_browser_e2e.py tests/features/81_gui_production_parity_ux.feature tests/step_defs/test_81_gui_production_parity_ux.py
git commit -m "feat(cap26.1): add global error banner, FilePicker browse controls, share-link import, and source inspect modal"
```

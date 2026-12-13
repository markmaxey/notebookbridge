# Pre-Mortem Fragility Audit: Capability 25 — Full-Capability Universal GUI Parity & Automated E2E Verification Suite

**Date:** 2026-12-12
**Capability:** Capability 25 (Features 25.1–25.7)
**Target Version:** v3.3.0
**Scope:** [src/notebookbridge/gui/](../../../src/notebookbridge/gui/), [src/notebookbridge/cli/](../../../src/notebookbridge/cli/), [src/notebookbridge/utils/packaging.py](../../../src/notebookbridge/utils/packaging.py), [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec), [pyproject.toml](../../../pyproject.toml), [scripts/sync_version.py](../../../scripts/sync_version.py)
**Governing ADRs:** [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md), [docs/adr/0014-unified-flet-gui-and-e2e-verification-architecture.md](../../adr/0014-unified-flet-gui-and-e2e-verification-architecture.md)

---

## 1. Executive Summary

A deep code audit of the existing GUI ([universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py), [wizard.py](../../../src/notebookbridge/gui/wizard.py), [bookmark_wizard.py](../../../src/notebookbridge/gui/bookmark_wizard.py), [dashboard.py](../../../src/notebookbridge/gui/dashboard.py), [help_linker.py](../../../src/notebookbridge/gui/help_linker.py), [desktop_installer.py](../../../src/notebookbridge/gui/desktop_installer.py)), CLI ([src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py), [bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py)), and PyInstaller packaging ([packaging.py](../../../src/notebookbridge/utils/packaging.py), [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec)) uncovered **11 concrete fragility modes** (3 Critical, 5 High, 3 Medium/Low). Every Critical and High finding is mapped to a mandatory hardening action in the Capability 25 EGM Technical Specification.

---

## 2. Pre-Mortem Incident Reports

### PM-1: Missing `flet-web` & `uvicorn` Dependencies Trigger Runtime `pip` Trap in Web Mode and `WebDashboard`

**Severity:** Critical
**Component:** [pyproject.toml](../../../pyproject.toml), [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`run_universal_app`), [src/notebookbridge/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py), [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py)
**Fragility type:** Version-coupled assumptions & Load-bearing defaults

#### What happened
When CI or end-users launched the Flet web browser view (`ft.AppView.WEB_BROWSER`) for Playwright E2E tests or ran `notebookbridge web-dashboard`, the application crashed at startup. `flet.app.run` detected that `flet_web` was absent and attempted a runtime `pip install flet-web`, which failed in `uv`-managed virtualenvs lacking `pip` and offline CI sandboxes. Simultaneously, launching `WebDashboard` failed with `ModuleNotFoundError: No module named 'uvicorn'`.

#### The change that caused it
Implementing Feature 25.1 (`web-dashboard` CLI/GUI launcher) and Feature 25.7 (`Flet --web` browser rendering) assumed `flet>=1.1.4` and `fastapi>=0.166.0` already bundled their web server dependencies.

#### Why it broke
In `flet==1.1.4`, `flet-desktop` is installed alongside `flet`, whereas `flet_web` is an external package checked by `flet.utils.pip.ensure_flet_web_package_installed()`, which shells out to `sys.executable -m pip`. Neither `flet-web` nor `uvicorn` is listed in `[project].dependencies` in [pyproject.toml](../../../pyproject.toml).

#### How it was caught
Verified locally via `uv run python -c "import uvicorn"` (`ModuleNotFoundError`) and `uv pip list` (`flet-web` absent). Existing unit tests mocked `flet.app.run` (`patch("flet.app.run")`) and used FastAPI `TestClient`, so neither caught the missing runtime servers.

#### Hardening Action
Declare `flet-web>=1.1.4` and `uvicorn>=0.34.0` in `[project].dependencies` via `uv add`, regenerate [uv.lock](../../../uv.lock) with `uv sync --all-groups`, and add `uvicorn` and `flet_web` hiddenimports to [src/notebookbridge/utils/packaging.py](../../../src/notebookbridge/utils/packaging.py) and [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec).

---

### PM-2: Flet 1.1.4 Breaking Widget APIs (`ft.Tabs`, `ft.Page.launch_url`, `ft.FilePicker`) Crash Real Control Trees

**Severity:** Critical
**Component:** [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py)
**Fragility type:** Version-coupled assumptions & Coincidental correctness

#### What happened
Once Capability 25 replaced placeholder `ft.Text` stubs with multi-tabbed 6-workspace Flet views and native file/directory pickers, instantiating `app.main(real_page)` raised `TypeError: Tabs.__init__() got an unexpected keyword argument 'tabs'` and `AttributeError: 'Page' object has no attribute 'launch_url'`.

#### The change that caused it
A developer added inner sub-tabs using Flet 0.x syntax (`ft.Tabs(tabs=[ft.Tab(...)])`), opened documentation links with `page.launch_url(...)`, and appended `ft.FilePicker` to `page.overlay`.

#### Why it broke
In Flet `1.1.4` (installed in `.venv`), `ft.Tabs` requires `length: int` and `content: Control` wrapping `ft.TabBar` and `ft.TabBarView`, `ft.Page` has no `launch_url` method (replaced by `ft.UrlLauncher()`), and `ft.FilePicker` is a `Service` rather than an overlay visual control. Existing tests ([tests/step_defs/test_70_universal_cross_platform_gui.py](../../../tests/step_defs/test_70_universal_cross_platform_gui.py)) passed a `MagicMock()` page and only built 3 simple views without `Tabs`, `FilePicker`, or `UrlLauncher`.

#### How it was caught
Verified against `flet 1.1.4` signatures using `inspect.signature(ft.Tabs.__init__)` and `hasattr(ft.Page, "launch_url")`. Would have failed immediately during Tier 1 control-tree instantiation.

#### Hardening Action
Standardize all Capability 25 Flet widgets on verified Flet `1.1.4` constructors (`ft.Tabs(length=..., content=ft.Column([ft.TabBar(...), ft.TabBarView(...)]))`, `ft.Page.show_dialog()` / `pop_dialog()`, `ft.UrlLauncher` and `ft.FilePicker` attached to `page.services` via `async` handlers paired with explicit `ft.TextField` path inputs for synchronous Tier 1 control-tree and Playwright automation). Normalize `ft.Dropdown` handlers to inspect both `e.data` and `e.control.value`.

---

### PM-3: Legacy View Names vs. ADR 0014 Six-Workspace Taxonomy Breaks Navigation Contracts

**Severity:** Critical
**Component:** [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`VIEW_NAMES`, `navigate_to_view`), [tests/features/70_universal_cross_platform_gui.feature](../../../tests/features/70_universal_cross_platform_gui.feature), [tests/step_defs/test_70_universal_cross_platform_gui.py](../../../tests/step_defs/test_70_universal_cross_platform_gui.py)
**Fragility type:** Stringly-typed contracts & Implicit ordering dependencies

#### What happened
Replacing `VIEW_NAMES` in [universal_app.py](../../../src/notebookbridge/gui/universal_app.py) with the six ADR 0014 workspace names (`"Setup & Presets"`, `"Sources & Discovery"`, `"Process & Targets"`, `"Audio Studio"`, `"Monitor & Extract"`, `"State, Settings & Diagnostics"`) broke `test_70_universal_cross_platform_gui.py`, which asserted the legacy Capability 24 list (`"Source Checklist"`, `"Progress Monitor"`, `"Notebook Extractor"`, `"State Inspector"`, `"Settings & Overrides"`, `"Diagnostics"`) and relied on drawer index `1` resolving to `"Progress Monitor"` and index `2` to `"Notebook Extractor"`.

#### The change that caused it
Updating `VIEW_NAMES` to fulfill [ADR 14](../../adr/0014-unified-flet-gui-and-e2e-verification-architecture.md) and Feature 25.1 without reconciling Capability 24 BDD tests or providing alias mapping.

#### Why it broke
[70_universal_cross_platform_gui.feature](../../../tests/features/70_universal_cross_platform_gui.feature) (line 6) and [test_70_universal_cross_platform_gui.py](../../../tests/step_defs/test_70_universal_cross_platform_gui.py) (lines 88, 107) hardcode both exact view title strings and positional drawer/nav-bar indices (`1` and `2`).

#### How it was caught
Code inspection of `VIEW_NAMES` in [universal_app.py](../../../src/notebookbridge/gui/universal_app.py) alongside [test_70_universal_cross_platform_gui.py](../../../tests/step_defs/test_70_universal_cross_platform_gui.py).

#### Hardening Action
Adopt the six canonical ADR 0014 workspace names in `VIEW_NAMES`, update [70_universal_cross_platform_gui.feature](../../../tests/features/70_universal_cross_platform_gui.feature) and [test_70_universal_cross_platform_gui.py](../../../tests/step_defs/test_70_universal_cross_platform_gui.py) to reflect the unified 6-workspace shell, AND maintain `VIEW_ALIASES` inside `navigate_to_view()` so programmatic callers passing legacy Capability 24 names route cleanly to the corresponding workspace + inner sub-tab without `ValueError`.

---

### PM-4: Silent Mock Fallback in `load_candidate_sources_from_path()` Masks Missing/Unsupported Files

**Severity:** High
**Component:** [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`load_candidate_sources_from_path`, lines 113–159)
**Fragility type:** Coincidental correctness & Assumptions baked into data transformations

#### What happened
A user pointed the **Sources & Discovery** workspace at a folder containing `.pdf` and `.docx` files (or an empty/invalid directory), and the GUI silently populated 3 synthetic `/mock/path/doc_1.txt` items instead of parsing the real files or reporting an empty-directory/parse-error banner. Downstream ingestion then failed trying to read `/mock/path/doc_1.txt`.

#### The change that caused it
Wiring real `CompositeDocumentParser` / `OCREngineAdapter` scanning into `load_candidate_sources_from_path` while leaving lines 154–156 (`if not found_sources: self.populate_mock_candidate_sources(3)`) intact.

#### Why it broke
Currently `tests/fixtures/sample_sources` does not exist on disk; [test_71_source_discovery_checklist.py](../../../tests/step_defs/test_71_source_discovery_checklist.py) passes only because line 156 silently generates 3 mock items whenever `found_sources` is empty. Additionally, lines 137–141 read binary `.pdf`/`.mp3` files with `p.read_text(encoding="utf-8", errors="ignore")` instead of `CompositeDocumentParser` or `OCREngineAdapter`.

#### How it was caught
Inspected `load_candidate_sources_from_path()` lines 122–159 and confirmed `tests/fixtures/sample_sources` does not exist via `glob`.

#### Hardening Action
Create real sample fixture files under `tests/fixtures/sample_sources/` (e.g., `.txt`, `.html`, `.md`), replace raw `read_text` scanning with `CompositeDocumentParser` + `OCREngineAdapter` + `extract_file_metadata`, and remove unconditional mock fallback in `load_candidate_sources_from_path()` (replacing it with explicit empty-state UI feedback and error reporting).

---

### PM-5: Dead `desktop_app` HiddenImport & Stale `notebooklm` Name in PyInstaller Spec

**Severity:** High
**Component:** [src/notebookbridge/utils/packaging.py](../../../src/notebookbridge/utils/packaging.py) (lines 24–72), [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec) (lines 20–68)
**Fragility type:** Implicit ordering dependencies & Version-coupled assumptions

#### What happened
Frozen PyInstaller binaries crashed at launch when users opened the Web Dashboard or Bookmark Wizard, and the Windows/Linux packaging step attempted to bundle a non-existent `notebookbridge.gui.desktop_app` module while emitting an executable named `notebooklm` instead of `notebookbridge` in `DEFAULT_SPEC_CONTENT`.

#### The change that caused it
Capability 24/25 retired `desktop_app.py` and added `web_dashboard.py`, `bookmark_wizard.py`, `desktop_installer.py`, `adapters.web.routers.*`, `flet_web`, and `uvicorn`, without updating [packaging.py](../../../src/notebookbridge/utils/packaging.py) or [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec).

#### Why it broke
Line 43 of [packaging.py](../../../src/notebookbridge/utils/packaging.py) and line 39 of [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec) still list `"notebookbridge.gui.desktop_app"`, omit all new GUI/web/preset/packaging modules, and [packaging.py](../../../src/notebookbridge/utils/packaging.py) line 71 sets `name="notebooklm"` (plus legacy `src/notebooklm/cli.py` fallbacks).

#### How it was caught
Direct inspection of [src/notebookbridge/utils/packaging.py](../../../src/notebookbridge/utils/packaging.py) and [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec), plus confirming `src/notebooklm/` no longer exists.

#### Hardening Action
Remove `"notebookbridge.gui.desktop_app"` and dead `notebooklm/cli.py` paths from both [src/notebookbridge/utils/packaging.py](../../../src/notebookbridge/utils/packaging.py) and [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec), add all live `notebookbridge.gui.*`, `notebookbridge.adapters.web.*`, `notebookbridge.presets.*`, `notebookbridge.packaging.*`, `uvicorn` dynamic submodules, and `flet_web` hiddenimports + data files, set `name="notebookbridge"`, and verify via [tests/features/26_ci_pyinstaller.feature](../../../tests/features/26_ci_pyinstaller.feature) + Feature 25.1 scenarios.

---

### PM-6: `WebDashboard` Version Hardcoding, `scripts/sync_version.py` Regex Coupling, and Wildcard CORS

**Severity:** High
**Component:** [src/notebookbridge/gui/web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py) (lines 50–127), [scripts/sync_version.py](../../../scripts/sync_version.py) (lines 35–44), [tests/features/34_web_dashboard.feature](../../../tests/features/34_web_dashboard.feature) (line 42)
**Fragility type:** Invisible invariants & Stringly-typed contracts

#### What happened
Replacing hardcoded `"3.2.0"` and `"Version: 1.1.0"` literals in [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py) with `notebookbridge.__version__` and updating the HTML title to `"NotebookBridge Web Dashboard"` caused [scripts/validate_all.sh](../../../scripts/validate_all.sh) ([scripts/sync_version.py](../../../scripts/sync_version.py)) and [test_34_web_dashboard.py](../../../tests/step_defs/test_34_web_dashboard.py) to fail on the commit gate. Additionally, `CORSMiddleware` with `allow_origins=["*"]` and `allow_credentials=True` caused modern Chromium browsers in Playwright E2E tests to reject credentialed requests.

#### The change that caused it
Upgrading [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py) per Feature 25.1 without updating [scripts/sync_version.py](../../../scripts/sync_version.py) and [tests/features/34_web_dashboard.feature](../../../tests/features/34_web_dashboard.feature).

#### Why it broke
[scripts/sync_version.py](../../../scripts/sync_version.py) lines 36–44 assert literal regex matches `version="3.2.0"` and `"version": "3.2.0"` in [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py). Meanwhile, [34_web_dashboard.feature](../../../tests/features/34_web_dashboard.feature) line 42 asserts `"NotebookLM Web Dashboard"` in `GET /` HTML output.

#### How it was caught
Cross-referencing [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py), [scripts/sync_version.py](../../../scripts/sync_version.py), and [tests/features/34_web_dashboard.feature](../../../tests/features/34_web_dashboard.feature) before implementation.

#### Hardening Action
Import `__version__` from `notebookbridge` dynamically in [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py), update [scripts/sync_version.py](../../../scripts/sync_version.py) to allow dynamic `__version__` import (removing brittle literal regexes on [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py)), update [34_web_dashboard.feature](../../../tests/features/34_web_dashboard.feature) to assert `"NotebookBridge Web Dashboard"`, and configure CORS safely (`allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"` with `allow_credentials=False` when `"*"` is explicitly passed).

---

### PM-7: Active Event-Loop Collision & Non-Atomic Progress Updates in GUI Pipeline Execution

**Severity:** High
**Component:** [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`execute_ingestion_job_async`, `_update_ui`)
**Fragility type:** Non-atomic compound operations & Implicit resource lifecycle

#### What happened
When `execute_ingestion_job_async()` was wired to real `DynamicWebScraper` (async Playwright) and `ConsolidationService` / `TargetProvider` pipelines, running it from a Flet `--web` button click either froze the UI event loop or raised `RuntimeError: asyncio.run() cannot be called from a running event loop`. Concurrent `TrayScheduler` / `EventHub` callbacks mutated Flet controls from background threads without synchronization, triggering intermittent WebSocket disconnects.

#### The change that caused it
Replacing the 2-line stub (`self._job_progress = 100`) with real backend pipeline invocation without an event-loop-aware execution coordinator.

#### Why it broke
In desktop/web `ft.run` mode, Flet runs an active `asyncio` event loop on the main session thread, whereas direct Tier 1 control-tree unit tests call `app.execute_ingestion_job_async()` synchronously with no running loop. Moreover, `self._page` has no disconnect lifecycle cleanup for background `TrayScheduler` timers or `WebDashboard` server threads.

#### How it was caught
Inspected `execute_ingestion_job_async` in [universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [event_hub.py](../../../src/notebookbridge/services/event_hub.py), and [tray_scheduler.py](../../../src/notebookbridge/adapters/tray_scheduler.py).

#### Hardening Action
Implement an event-loop-safe `PipelineCoordinator` inside the GUI controller layer: when a running Flet loop exists (`self._page` with `page.run_task`), schedule async execution non-blockingly (`asyncio.to_thread` for sync extractors/parsers); when invoked synchronously in headless/control-tree tests (`headless=True` or no running loop), run deterministically inline to completion. Route all progress/stage events through `HardenedEventHub`, and register `page.on_disconnect` cleanup for active schedulers/servers.

---

### PM-8: Silent Input Swallowing, Bypassed Wizard Step Validation, and Fake Retry State

**Severity:** High
**Component:** [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`_on_max_words_change`), [src/notebookbridge/gui/bookmark_wizard.py](../../../src/notebookbridge/gui/bookmark_wizard.py) (`VisualSetupWizard.advance_visual_step`), [src/notebookbridge/gui/dashboard.py](../../../src/notebookbridge/gui/dashboard.py) (`retry_sync_entry`), [src/notebookbridge/cli/bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py)
**Fragility type:** Coincidental correctness & Assumptions baked into data transformations

#### What happened
Users entering `"abc"` or `"-100"` in `max_words` saw no validation error until `ConsolidationService` crashed later. In `VisualSetupWizard.advance_visual_step()`, invalid non-writable `state_dir` or low-disk errors were silently skipped because validation only checked `ACCOUNT_CREDENTIALS`. Clicking "Retry" in State Inspector marked failed items `SUCCESS` with a fabricated `remote_{id}` without calling `TargetProvider` or persisting to `state.json`. And 1-click GitHub bug report links pointed to `notebooklm/notebookbridge` instead of `markmaxey/notebookbridge`.

#### The change that caused it
Wiring existing helper controllers (`VisualSetupWizard`, `SourceInspectorDashboard`, `GitHubBugReporter`) directly into the 6-workspace Flet UI exposed gaps that were invisible when only tested in isolation.

#### Why it broke
- `_on_max_words_change` catches `ValueError` and returns silently, and accepts `<= 0`.
- `VisualSetupWizard.advance_visual_step()` only calls `validate_current_step()` for `WizardStep.ACCOUNT_CREDENTIALS` (line 246).
- `SourceInspectorDashboard.retry_sync_entry()` fabricates `f"remote_{source_id}"` in memory without invoking a `TargetProvider` or `JsonStateRepository.save()`.
- `GitHubBugReporter.build_github_issue_url()` defaults `repo="notebooklm/notebookbridge"` (line 74), and `DesktopInstallerGenerator` / `VisualSetupWizard._instructions` still emit `"NotebookLM"` branding.

#### How it was caught
Line-by-line review of [universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [bookmark_wizard.py](../../../src/notebookbridge/gui/bookmark_wizard.py), [dashboard.py](../../../src/notebookbridge/gui/dashboard.py), [desktop_installer.py](../../../src/notebookbridge/gui/desktop_installer.py), and [bug_reporter.py](../../../src/notebookbridge/cli/bug_reporter.py).

#### Hardening Action
Enforce positive integer validation with `field.error` in Flet `1.1.4` GUI inputs; fix [VisualSetupWizard.advance_visual_step()](../../../src/notebookbridge/gui/bookmark_wizard.py) to validate `STATE_STORAGE` and `HEALTH_PREFLIGHT` steps; provide an optional real `retry_handler` + `JsonStateRepository` persistence callback on [SourceInspectorDashboard](../../../src/notebookbridge/gui/dashboard.py) (keeping backward-compatible unit behavior when omitted); update [GitHubBugReporter](../../../src/notebookbridge/cli/bug_reporter.py) default repo to `"markmaxey/notebookbridge"` (plus matching [tests/features/layer11_6_bug_reporter.feature](../../../tests/features/layer11_6_bug_reporter.feature)) and update [VisualSetupWizard](../../../src/notebookbridge/gui/bookmark_wizard.py) copy to `"NotebookBridge"` (plus matching [tests/features/layer11_4_bookmark_wizard.feature](../../../tests/features/layer11_4_bookmark_wizard.feature)); surface all exceptions via a `FriendlyErrorTranslator` linked to [DiagnosticExporter](../../../src/notebookbridge/utils/diagnostics.py) and [GitHubBugReporter](../../../src/notebookbridge/cli/bug_reporter.py).

---

### PM-9: Cross-Workspace Mutable State Desynchronization

**Severity:** Medium
**Component:** [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [src/notebookbridge/gui/wizard.py](../../../src/notebookbridge/gui/wizard.py), [src/notebookbridge/gui/dashboard.py](../../../src/notebookbridge/gui/dashboard.py)
**Fragility type:** Semantic coupling through shared mutable state

#### What happened
After a user set custom `state_dir` and `downloads_dir` in **Setup & Presets**, **State, Settings & Diagnostics** still read `state.json` from `~/.notebookbridge/state` and **Monitor & Extract** wrote extracted archives to `./extracted_sources` instead of the configured workspace. Similarly, importing bookmarks in **Setup & Presets** could be overwritten when scanning local files in **Sources & Discovery**.

#### The change that caused it
Adding 6 workspaces that share `state_dir`, `downloads_dir`, `candidate_sources`, and `IngestionState` without a single synchronized workspace state object.

#### Why it broke
`SetupWizardController`, `NotebookBridgeUniversalApp._config_overrides`, and `SourceInspectorDashboard` each hold independent copies of paths and state dictionaries.

#### How it was caught
Inspected state fields across `NotebookBridgeUniversalApp.__init__`, `SetupWizardController.__init__`, and `SourceInspectorDashboard.__init__`.

#### Hardening Action
Centralize cross-workspace state in a shared `GuiWorkspaceState` / synchronized controller bindings inside `NotebookBridgeUniversalApp`, propagating `state_dir`, `downloads_dir`, `active_profile`, `target_backend`, and `IngestionState` updates atomically across all 6 workspaces, and merging/deduplicating imported bookmarks, local scans, crawled URLs, and recommender results by canonical ID/URI.

---

### PM-10: Unregistered `gui_e2e` Marker, Missing Local `libatomic.so.1` Guard, and Hardcoded Port Collisions

**Severity:** Medium
**Component:** [pyproject.toml](../../../pyproject.toml), [.github/workflows/ci.yml](../../../.github/workflows/ci.yml), Tier 2 E2E fixtures
**Fragility type:** Implicit resource lifecycle & Load-bearing defaults

#### What happened
Running `uv run pytest` locally failed on Playwright Tier 2 tests due to missing `libatomic.so.1` (while CI succeeded because CI runs `playwright install --with-deps chromium`), and parallel test runs collided on hardcoded port `8000` when launching `Flet --web` and `WebDashboard`.

#### The change that caused it
Adding Playwright rendered-UI tests (`@pytest.mark.gui_e2e`) without registering the marker, allocating ephemeral ports (`127.0.0.1:0`), or implementing [ADR 14](../../adr/0014-unified-flet-gui-and-e2e-verification-architecture.md) Decision 4's explicit local browser-dependency guard.

#### Why it broke
Currently `[tool.pytest].markers` in [pyproject.toml](../../../pyproject.toml) lacks `gui_e2e`, and probing Playwright Chromium locally fails with `error while loading shared libraries: libatomic.so.1`.

#### How it was caught
Verified locally by launching Playwright Chromium (`libatomic.so.1` missing) and inspecting `[tool.pytest].markers` in [pyproject.toml](../../../pyproject.toml).

#### Hardening Action
Register `gui_e2e` in [pyproject.toml](../../../pyproject.toml); bind `Flet --web` and `WebDashboard` test servers to OS-assigned free ports (`127.0.0.1:0`) with health-check polling and guaranteed `try/finally` shutdown; implement a dedicated `gui_e2e` browser-launch preflight check matching [ADR 14](../../adr/0014-unified-flet-gui-and-e2e-verification-architecture.md) Decision 4 (running unconditionally in CI and failing/reporting explicitly with remediation steps when `-m gui_e2e` is forced locally without OS Chromium libs).

---

### PM-11: Missing CLI `web-dashboard` Subcommand & `gui --web` / `--port` Flags

**Severity:** Medium
**Component:** [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py)
**Fragility type:** Implicit ordering dependencies

#### What happened
Users and E2E test harnesses could not start `WebDashboard` or `Flet --web` via the CLI (`notebookbridge web-dashboard` / `notebookbridge gui --web`), forcing brittle `python -c` inline invocations.

#### The change that caused it
Feature 25.1 and 25.7 depend on CLI entrypoints for both `WebDashboard` and `Flet --web`, which do not yet exist in `build_parser()` or `COMMAND_HANDLERS`.

#### Why it broke
[src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py) only registers `test-health`, `consolidate`, `sync-state`, `bug-report`, `extract-notebook`, and `gui` (with only `--mobile`).

#### How it was caught
Direct inspection of `build_parser()` and `COMMAND_HANDLERS` in [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py).

#### Hardening Action
Add `web-dashboard` subcommand (`--host`, `--port`, `--no-browser`) and extend `gui` subcommand (`--mobile`, `--web`, `--no-browser`, `--host`, `--port`) in [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py), backed by `uvicorn.run` and `ft_app.run(..., view=ft.AppView.WEB_BROWSER)` (or `ft.AppView.FLET_APP_WEB` when `--no-browser` is passed).

---

## 3. Hardening Checklist for Capability 25 EGM Design Spec

- [x] **PM-1:** Add `flet-web>=1.1.4` and `uvicorn>=0.34.0` to [pyproject.toml](../../../pyproject.toml) and update [uv.lock](../../../uv.lock)
- [x] **PM-2:** Use verified Flet `1.1.4` APIs (`ft.Tabs(length=..., content=...)`, `ft.TabBar`, `ft.TabBarView`, `ft.UrlLauncher`, `ft.FilePicker` + text path fallback)
- [x] **PM-3:** Adopt 6 ADR 0014 workspace names + `VIEW_ALIASES` compatibility + update [70_universal_cross_platform_gui.feature](../../../tests/features/70_universal_cross_platform_gui.feature)
- [x] **PM-4:** Create real `tests/fixtures/sample_sources/` files and wire `CompositeDocumentParser` + `OCREngineAdapter` in `load_candidate_sources_from_path()`
- [x] **PM-5:** Purge `desktop_app` hiddenimport and stale `notebooklm` binary name from [packaging.py](../../../src/notebookbridge/utils/packaging.py) and [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec)
- [x] **PM-6:** Dynamic `__version__` in [web_dashboard.py](../../../src/notebookbridge/gui/web_dashboard.py), sync [scripts/sync_version.py](../../../scripts/sync_version.py) & [34_web_dashboard.feature](../../../tests/features/34_web_dashboard.feature), tighten CORS
- [x] **PM-7:** Event-loop-safe `PipelineCoordinator` + `HardenedEventHub` + `on_disconnect` cleanup
- [x] **PM-8:** Input validation (`max_words > 0`), `VisualSetupWizard` full-step validation, real `SourceInspectorDashboard` persistence/retry hooks, `markmaxey/notebookbridge` bug reporter default, `FriendlyErrorTranslator`
- [x] **PM-9:** Synchronized `GuiWorkspaceState` across all 6 workspaces and deduplicated source merging
- [x] **PM-10:** Registered `gui_e2e` pytest marker, ephemeral port binding, and `libatomic.so.1` preflight handling per ADR 0014
- [x] **PM-11:** Add `web-dashboard` CLI subcommand and `gui --web --host --port` flags in [src/notebookbridge/cli/\_\_init\_\_.py](../../../src/notebookbridge/cli/__init__.py)

# ADR 14: Unified Flet Universal GUI and Two-Tier Automated E2E Verification Architecture

## Table of Contents

- [Context and Problem Statement](#context-and-problem-statement)
- [Decision](#decision)
- [Considered Options](#considered-options)
- [Consequences](#consequences)
- [Status](#status)

## Context and Problem Statement

Prior roadmap iterations introduced two competing desktop GUI specifications in [docs/adr/0009-wsjf-feature-prioritization-matrix.md](0009-wsjf-feature-prioritization-matrix.md):
- **Capability 23 (`Planned`)**: a `CustomTkinter` desktop application (`desktop_app.py`) that was never implemented.
- **Capability 24 (`Completed`)**: a [Flet](https://flet.dev) cross-platform application ([src/notebookbridge/gui/universal_app.py](../../src/notebookbridge/gui/universal_app.py)) wired to `notebookbridge-gui` and `notebookbridge gui` in [pyproject.toml](../../pyproject.toml) and [src/notebookbridge/cli/__init__.py](../../src/notebookbridge/cli/__init__.py).

An audit of [src/notebookbridge/gui/universal_app.py](../../src/notebookbridge/gui/universal_app.py), [src/notebookbridge/gui/web_dashboard.py](../../src/notebookbridge/gui/web_dashboard.py), and [tests/step_defs/](../../tests/step_defs/) revealed three critical gaps:
1. Three of the six Flet views (`Notebook Extractor`, `State Inspector`, `Diagnostics`) are placeholder `ft.Text` stubs, `execute_ingestion_job_async()` is a stub setting progress to `100` without invoking backend services, and earlier end-user capabilities (Capabilities 0–22) are not wired into the GUI.
2. Existing GUI tests (`test_70_*`–`test_73_*`, `test_18_*`–`test_20_*`, `test_27_*`, `test_34_*`, `test_35_*`, `test_52_*`) only exercise Python state/controller objects with `headless=True` or `MagicMock` `Page` objects, never testing real rendered widgets, real backend service pipelines through the GUI, or browser DOM interactions.
3. [src/notebookbridge/gui/web_dashboard.py](../../src/notebookbridge/gui/web_dashboard.py) serves static HTML (`Version: 1.1.0`) with no live WebSocket/fetch JavaScript client and no CLI or GUI launcher.

## Decision

1. **Single Canonical Cross-Platform GUI (Flet):** Standardize on [src/notebookbridge/gui/universal_app.py](../../src/notebookbridge/gui/universal_app.py) (`Flet`) as the sole primary Desktop and Mobile GUI, superseding Capability 23 (`CustomTkinter` `desktop_app.py`) and removing the dead `desktop_app` hiddenimport from [src/notebookbridge/utils/packaging.py](../../src/notebookbridge/utils/packaging.py).
2. **Optional Remote Monitoring UI (`WebDashboard`):** Retain [src/notebookbridge/gui/web_dashboard.py](../../src/notebookbridge/gui/web_dashboard.py) strictly as the optional browser-accessible live monitoring dashboard and `REMOTE_SERVER` REST/WebSocket endpoint, upgraded with live JS WebSocket/metrics/event rendering, dynamic `NotebookBridge` branding/version, and a `web-dashboard` CLI subcommand + Flet Monitor launcher.
3. **Six-Workspace Full-Capability Information Architecture:** Expose 100% of end-user functional capabilities (Capabilities 0–22, excluding internal developer/CI build-pipeline tools) inside six top-level Flet workspaces with inner sub-tabs/panels:
   - **Setup & Presets**
   - **Sources & Discovery**
   - **Process & Targets**
   - **Audio Studio**
   - **Monitor & Extract**
   - **State, Settings & Diagnostics**
4. **Two-Tier Unmocked Automated GUI Verification (`pytest-bdd`):**
   - **Tier 1 — Flet Control-Tree & Real-Backend Integration Tests (Unconditional in `uv run pytest` and [scripts/validate_all.sh](../../scripts/validate_all.sh)):** Instantiate real Flet control trees across all six workspaces, invoke real widget callbacks (`on_click`, `on_change`, `on_select`), and execute real `notebookbridge` services/extractors/pipelines end-to-end with deterministic test doubles injected strictly at outermost external I/O boundaries (local HTTP fixture server, temporary filesystem targets, mock SaaS/IMAP gateway adapters).
   - **Tier 2 — Playwright Rendered-UI E2E Tests (`@pytest.mark.gui_e2e`):** Drive rendered `Flet --web` (`ft.AppView.WEB_BROWSER`) and `WebDashboard` UI in headless Chromium via [Playwright](https://playwright.dev) across desktop and mobile viewports. Executed unconditionally in [.github/workflows/ci.yml](../../.github/workflows/ci.yml) (which runs `uv run playwright install --with-deps chromium`), while failing cleanly/explicitly when OS browser driver dependencies (e.g., `libatomic.so.1`) are missing locally unless forced with `-m gui_e2e`.

## Considered Options

- **Maintain Dual Desktop GUIs (`CustomTkinter` + `Flet`):** Rejected due to duplicated UI maintenance, packaging bloat, and lack of mobile support in CustomTkinter.
- **Keep Existing Headless State-Only Unit Tests (`headless=True` + `MagicMock`):** Rejected because stubbed views (`ft.Text("View: ...")`) and no-op ingestion stubs passed 100% of unit tests while leaving end-user GUI workflows completely broken.

## Consequences

- **Positive:** Single cross-platform GUI codebase supporting Windows, macOS, Linux, iOS, and Android; 100% end-user feature parity between CLI and GUI; automated regression protection against stubbed views, unwired callbacks, or broken browser rendering.
- **Negative:** Requires maintaining deterministic local I/O boundary fixtures for external SaaS/IMAP/media endpoints and running Playwright Chromium E2E tests in CI.

## Status

Accepted.

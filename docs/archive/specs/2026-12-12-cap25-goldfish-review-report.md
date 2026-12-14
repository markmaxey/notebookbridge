# Goldfish Review Report: Capability 25 — Universal GUI Parity & Automated E2E Verification Suite

**Date:** 2026-12-12
**Spec Reviewed:** [docs/superpowers/specs/2026-12-12-cap25-universal-gui-parity-e2e-spec.md](2026-12-12-cap25-universal-gui-parity-e2e-spec.md)
**Pre-Mortem Reviewed:** [docs/superpowers/specs/2026-12-12-cap25-pre-mortem-audit.md](2026-12-12-cap25-pre-mortem-audit.md)
**Final Verdict:** **CLEAN (Round 2)**

---

## Round 1 Findings & Resolutions

Two isolated zero-context Goldfish reviewers (Zoom-Out & Design Critic; Comprehension & Implementation Readiness) evaluated the initial Capability 25 specification and flagged the following Blockers and Majors, all of which were resolved in Round 2:

1. **Existing BDD Contract Impacts & Fixture Cap (Resolved):** Added [tests/features/layer11_4_bookmark_wizard.feature](../../../tests/features/layer11_4_bookmark_wizard.feature) and [tests/features/layer11_6_bug_reporter.feature](../../../tests/features/layer11_6_bug_reporter.feature) to the File Manifest alongside [70_universal_cross_platform_gui.feature](../../../tests/features/70_universal_cross_platform_gui.feature) and [34_web_dashboard.feature](../../../tests/features/34_web_dashboard.feature); strictly capped `tests/fixtures/sample_sources/` at 3 files for [71_source_discovery_checklist.feature](../../../tests/features/71_source_discovery_checklist.feature); tagged mock candidates `is_mock=True` to preserve [test_73_dual_mode_runtime_progress.py](../../../tests/step_defs/test_73_dual_mode_runtime_progress.py).
2. **Tier 2 E2E Fixture Co-Location & CI Guard (Resolved):** Co-located `tests/e2e/gui/conftest.py` and `tests/e2e/gui/test_80_gui_playwright_browser_e2e.py`, added `gui_e2e` marker registration in [pyproject.toml](../../../pyproject.toml), ephemeral `127.0.0.1:0` port allocation, and fail-fast semantics when `CI` is truthy or `-m gui_e2e` is passed.
3. **Missing Backend Contracts (Resolved):** Added `PreflightValidator.check_session_health` in [validation.py](../../../src/notebookbridge/services/validation.py), `HardenedEventHub` `call_soon_threadsafe` dispatch in [hardened_event_hub.py](../../../src/notebookbridge/services/hardened_event_hub.py), `UnconfiguredAudioGateway` / `UnconfiguredAudioDownloadGateway`, `ObsidianTargetProvider`, `build_target_provider`, and `LocalNotebookExporter` source passing.
4. **Event-Loop Safety & In-Process `WebDashboard` Server (Resolved):** Generalized `PipelineCoordinator.run_background_task` for all blocking and `sync_playwright()` workspace actions, and specified in-process `uvicorn.Server` with disabled signal handlers, shared `event_hub`, and `page.on_disconnect` shutdown.
5. **Flet `1.1.4` API Verification (Resolved):** Replaced Flet 0.x APIs with verified Flet `1.1.4` constructors (`ft.Tabs(length=..., content=...)`, `ft.TabBar`, `ft.TabBarView`, `field.error`, `page.show_dialog()`, `FilePicker`/`UrlLauncher` on `page.services`, `ft_app.run()`, `ft.AppView.FLET_APP_WEB`).
6. **CLI Flags, CORS, State, Packaging & Link Integrity (Resolved):** Standardized CLI flags (`--mobile`, `--web`, `--no-browser`, `--host`, `--port`), localhost regex CORS, `GuiWorkspaceState.active_profile: GatedRegistrationProfile | None = None`, PyInstaller `uvicorn` dynamic submodules + `collect_data_files("flet_web")`, and `0` broken document-relative hyperlinks.

---

## Round 2 Verification Verdict

- **Status:** **CLEAN** — All Round 1 Blockers and Majors verified resolved; 7/7 Features and 33/33 Gherkin Scenarios trace 1:1 to [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md); `validate-mermaid` passed; all Markdown document-relative hyperlinks verified valid.

# Goldfish Review & Resolution Report: Capability 39 Technical Design Specification

**Target Spec:** [2026-12-19-cap39-gui-polish-packaging-spec.md](2026-12-19-cap39-gui-polish-packaging-spec.md)
**Pre-Mortem Reference:** [2026-12-19-cap39-pre-mortem-audit.md](2026-12-19-cap39-pre-mortem-audit.md)
**WSJF Matrix:** [ADR 9](../../adr/0009-wsjf-feature-prioritization-matrix.md)
**Date:** 2026-12-19

---

## Table of Contents

- [Final Verdict](#final-verdict)
- [Consolidated Goldfish Review Passes](#consolidated-goldfish-review-passes)
- [Findings & Concrete Resolutions](#findings--concrete-resolutions)
  - [Critical & Blocker Resolutions](#critical--blocker-resolutions)
  - [Important & Major Resolutions](#important--major-resolutions)
  - [Minor Resolutions & Existing Test Impact](#minor-resolutions--existing-test-impact)
- [Checklist Verification](#checklist-verification)

---

## Final Verdict

**`APPROVED / READY FOR STAGE C ARTIFACTS`** (re-verified after resolving **all** Critical, Blocker, Major, Important, and Minor findings across 3 independent fresh-context Goldfish review passes).

---

## Consolidated Goldfish Review Passes

1. **Pass 1 — Spec & Safeguard Completeness (`ses_d7120fb07f...`):** Audited traceability to [ADR 9](../../adr/0009-wsjf-feature-prioritization-matrix.md), all 9 pre-mortem items (`PM-39-01`–`PM-39-09`), and all 6 proactive QA safeguards.
2. **Pass 2 — Implementation Readiness & Gherkin Parity (`ses_d712037a2f...`):** Audited typed contracts, exception hierarchies, `AppConfig` fields, `verify_docs_integrity.py` compliance, and impacted existing tests.
3. **Pass 3 — Architecture, Codebase Signatures & [Flet](https://flet.dev) `1.1.4` / UX Compliance (`ses_d712038a8f...`):** Cross-checked every method signature, widget parameter, dialog/file-picker call site, and packaging path against live files in [src/notebookbridge/](../../../src/notebookbridge/), [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec), and [.github/workflows/](../../../.github/workflows/ci.yml).

---

## Findings & Concrete Resolutions

### Critical & Blocker Resolutions

| Finding ID | Source Pass | Issue Identified | Resolution Applied in Spec / Docs |
| :--- | :--- | :--- | :--- |
| **GF-CRIT-01** | Pass 1 & 2 | `docs/HELP_GUI.md` was hyperlinked before creation, and `[Flet]`/`[pytest]` lacked first-mention homepage links (`verify_docs_integrity.py`). | Created [docs/HELP_GUI.md](../../HELP_GUI.md) in Stage C; added `[Flet](https://flet.dev)` in the spec and `[pytest](https://docs.pytest.org)` in the pre-mortem audit. |
| **GF-CRIT-02** | Pass 1 & 3 | Spec line 278 used `Container(scroll=...)` (invalid in Flet `1.1.4`) and `ListView(expand=True)` inside a scrollable `Column` (height collapse). | Updated Feature `39.4` to specify explicit-height `ft.ListView(height=360, item_extent=..., scroll=ft.ScrollMode.ALWAYS)` (or `expand=True` strictly inside non-scrolling fixed-height container) and align `compact_notebook.py`, `merge_notebooks.py`, and `source_library.py` to `ft.ScrollMode.ALWAYS`. |
| **GF-CRIT-03** | Pass 1 | `scripts/audit_ux_patterns.py` omitted `universal_app.py` heavy imports, `"STT"` / `"Scan Path"` / `"Add to Wizard"` / `"dry_run=True"` / `"ST-2"` / `"ST-3"`, `expand=True` layout checks, and `time.sleep`/`wait_for_timeout` E2E checks. | Expanded Feature `39.5` AST gate contract with the full `cli/__init__.py` + `universal_app.py` import banlist, full legacy string banlist, Flet layout AST rule, and E2E sleep ban. |
| **GF-BLK-01** | Pass 2 | `MediaTranscriptionWaterfall` class, `__init__` dependencies, and `transcribe(...) -> TranscriptionWaterfallResult` signature were omitted in Feature `39.3`. | Added explicit `MediaTranscriptionWaterfall` constructor and `transcribe(...)` contract plus `MediaExtractionError` import/translation path. |
| **GF-BLK-02** | Pass 3 | `PDFParser` OCR fallback specified nonexistent `ocr_adapter.extract_text_from_image(...)` instead of `OCREngineAdapter.extract_text(bytes)`. | Updated Feature `39.2` to encode `page.to_image(resolution=150).original` to PNG `bytes` via `io.BytesIO` and invoke `ocr_adapter.extract_text(image_bytes)`. |
| **GF-BLK-03** | Pass 2 & 3 | `ContextMetadata` lacked `origin_group`, `ocr_applied`, `transcription_tier`, and `jit_fallback_notice` fields, and `PDFParser.parse()` manually reconstructed only 5 fields. | Added [models.py](../../../src/notebookbridge/domain/models.py) to Section 4 with typed defaults (`origin_group: str = ""`, `ocr_applied: bool = False`, `transcription_tier: str = ""`, `jit_fallback_notice: str = ""`) and `dataclasses.replace(...)` in `PDFParser.parse()`. |

### Important & Major Resolutions

| Finding ID | Source Pass | Issue Identified | Resolution Applied in Spec / Docs |
| :--- | :--- | :--- | :--- |
| **GF-MAJ-01** | Pass 2 & 3 | `AppConfig` lacked `gemini_api_key` and `whisper_model_size` fields, validation, and diagnostic redaction. | Added [config.py](../../../src/notebookbridge/gui/config.py) and [diagnostics.py](../../../src/notebookbridge/utils/diagnostics.py) to Section 4 with explicit field types/defaults (`whisper_model_size: Literal["base", "small", "medium"] = "base"`) and redaction rules. |
| **GF-MAJ-02** | Pass 1, 2 & 3 | `BrowserRuntimeResolver` / `BrowserRuntimeMissingError` lacked frozen dataclass, `timeout_ms` default (`30_000`), sync `BrowserContext` return type, and `install_playwright_chromium` owner. | Specified `@dataclass(frozen=True) BrowserChannelCandidate`, `BrowserRuntimeMissingError(DomainError)` in `exceptions.py`, `timeout_ms: int = 30_000`, and `BrowserRuntimeResolver.install_playwright_chromium(...) -> Path`. |
| **GF-MAJ-03** | Pass 1 & 2 | `CrawlErrorRecord`, `SupportsIsSet`, `NetworkError`, `crawl_with_report`, and OneDrive `FolderScanResult` were under-specified. | Defined `SupportsIsSet`, `CrawlErrorRecord`, `CrawlOutcome`, `NetworkError(DomainError)`, `crawl_with_report(...)`, preserved `crawl()` backward compatibility, and added `FolderScanResult(candidates, skipped_placeholders)`. |
| **GF-MAJ-04** | Pass 1 & 2 | CLI `--ingestion-mode` scope (`consolidate`/`sync`, `dry_run`) and non-TTY fail-fast behavior were ambiguous. | Clarified shared `--ingestion-mode` / `--sync-mode` parity (`dry_run` sets `dry_run=True`) and fail-fast `[ERROR]`/`[NEXT STEP]` when `not sys.stdin.isatty()`. |
| **GF-MAJ-05** | Pass 1, 2 & 3 | `open_dialog`/`close_dialog` `modal` configurability, chained `on_dismiss`, re-entrancy guard, and `SettingsToolsView._open_file_picker` / `SourceLibraryView` `overlay.append` sites needed explicit inclusion. | Specified configurable `modal: bool = False`, chained `on_dismiss`, `_active_dialogs` re-entrancy guard, and explicit replacement of `settings_tools.py:271`, `source_library.py:632,973,1210`, and `universal_app.py` direct dialog/overlay calls. |
| **GF-MAJ-06** | Pass 1 | Step 3 `Google NotebookLM` `>50` bundle behavior was ambiguous. | Specified inline warning banner + explicit confirmation/re-compact prompt inside `Preview & Confirm` before executing `Sync to Targets`. |
| **GF-MAJ-07** | Pass 3 | `packaging/notebookbridge.spec` `hiddenimports` used `onedrive_placeholders` instead of `notebookbridge.utils.cloud_placeholders`, and `desktop_installer.py` `DmgConfig` / WiX `--onedir` layout needed explicit coverage. | Aligned dotted `hiddenimports` paths and updated Feature `39.1` to rebrand `DmgConfig` + all `DesktopInstallerGenerator` defaults and emit WiX `<ComponentGroup>` / `_internal/` `--onedir` layout. |
| **GF-MAJ-08** | Pass 2 & 3 | Existing `tests/step_defs/` and `tests/e2e/gui/` suites coupled to retired labels (`Scan Path`, `Seed Web URL`, `Consolidation Mode`, `[? Guide]`, `Add to Wizard`, `Enable STT Fallback`, `load_bookmark_checklist` defaults) were omitted from Section 4. | Added impacted `tests/step_defs/` and `tests/e2e/gui/` suites to Section 4 and Feature `39.5`. |

### Minor Resolutions & Existing Test Impact

- **Async `auth_sessions._execute_signin_flow` (`PM-39-05`):** Explicitly routed through `PipelineCoordinator.run_background_task` in Feature `39.4`.
- **OS-specific `--onedir` `package-smoke` paths:** Specified `./dist/notebookbridge/notebookbridge` (POSIX) and `dist\notebookbridge\notebookbridge.exe` (Windows) in Feature `39.5`.
- **Explicit `@scenario` binding:** Added explicit `@scenario` / `scenarios` binding requirement on `tests/e2e/gui/test_gui_cold_start_and_faults_e2e.py` (zero standalone `def test_*`).
- **Docs & Index Synchronization:** Created [docs/HELP_GUI.md](../../HELP_GUI.md), scrubbed legacy `UC-*`/`ST-*`/`Consolidation Mode` drift from [docs/USE_CASES_GUI.md](../../USE_CASES_GUI.md) and [docs/USER_GUIDE.md](../../USER_GUIDE.md) (retaining HTML `<a id="...">` compatibility anchors until Stage D updates `HelpLinker`), and updated [docs/README.md](../../README.md) and [docs/superpowers/specs/README.md](README.md).
- **Existing Test Impact Map (Stage D Lockstep Updates):** Synchronized in the Stage D Implementation Plan (`test_jit_setup_wizard_and_bookmarks.py`, `test_gui_inputs_and_layout_parity.py`, `test_gui_state_pipeline.py`, `test_gui_control_tree_e2e_matrix.py`, `test_media_stt_google_passthrough.py`, `test_gui_sources_discovery_media.py`, `test_wizard_navigation_and_scroll.py`, `test_multi_platform_media_scraper.py`, `test_media_transcripts.py`, `test_uc_import_process_export_e2e.py`, `test_docs_guides_and_real_e2e.py`, `test_use_case_docs_and_diagrams.py`, `test_uc_gui_playwright_e2e.py`, `test_gui_playwright_browser_e2e.py`, `test_gui_full_matrix_e2e.py`, `flet_helpers.py`).

---

## Checklist Verification

| Audit Dimension | Status | Notes |
| :--- | :---: | :--- |
| **1. ADR 9 Traceability** | Pass | All 5 Features, ACs, `.feature` paths, and 10 Scenario titles match [ADR 9](../../adr/0009-wsjf-feature-prioritization-matrix.md). |
| **2. Pre-Mortem (`PM-39-01`–`09` + 3 Bugs)** | Pass | All 9 PMs and 3 live bugs/stubs hardened with exact signatures and AST gates. |
| **3. 6 Proactive QA Safeguards** | Pass | Cold-start E2E, 8-boundary fault matrix, timing/scale budgets, AST UX/import gate, CLI parity + non-TTY fail-fast, and clean-room `--onedir` `package-smoke` fully specified. |
| **4. [Flet](https://flet.dev) `1.1.4` & UX Heuristics** | Pass | Explicit-height `ListView`, `ScrollMode.ALWAYS`, centralized `open_dialog`/`close_dialog` + `FilePicker`, `ProgressBar(0.0)` resets, empty/in-flight locks, and plain-English copy verified. |
| **5. `modern-python` / `ty` / `ruff` / `cp1252` / BDD** | Pass | Exact typed dataclasses (`ContextMetadata`, `AppConfig`, `CrawlOutcome`, `TranscriptionWaterfallResult`, `FolderScanResult`) and 100% Gherkin `@scenario` bindings verified. |
| **6. Documentation Standards** | Pass | [docs/HELP_GUI.md](../../HELP_GUI.md) created; TOC, [Mermaid](https://mermaid.js.org), third-party links, and relative links verified cleanly via `scripts/verify_docs_integrity.py`. |

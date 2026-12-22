# Capabilities 40, 41 & 42: Joint Stage D TDD Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking. This joint plan supersedes [2026-12-20-cap40-windows-ingestion-gui-hardening-plan.md](2026-12-20-cap40-windows-ingestion-gui-hardening-plan.md).

**Goal:** Deliver **Capabilities 40, 41, and 42** in one conflict-free, wave-parallelized Stage D TDD sequence—combining Windows/ingestion/GUI hardening with NotebookLM-parity extraction fidelity, exhaustive `@journey:*` verification and fault/fidelity golden corpora, and core reliability/performance tech-debt hygiene (`TD-004`, `TD-006`–`TD-011`, `TD-013`, `TD-024`–`TD-026`, `TD-031`, `TD-033`, `TD-037`, `TD-041`).

**Architecture:** Independent backend foundations, media extractors, browser runtime + crawl throttling, coverage/AST tooling, and small P2/P3 hygiene fixes run in parallel across disjoint files in Wave 1. NotebookLM-parity document parsing, shared [Flet](https://flet.dev) `1.1.4` primitives (plus `TD-024`), and the incremental `SourceLibraryService` index run in Wave 2. Wave 3 clears the pre-existing static AST UX gate violations early (`40.4b`) in parallel with the shared fault and golden fidelity corpora (`41.2`). Waves 4–6 complete all-view hardening, live [Playwright](https://playwright.dev) Tier 1 `@journey:*` backfills, Tier 2 invariant fuzzing + CI evidence bundles, and the final verification gate.

**Tech Stack:** Python 3.11+, [uv](https://docs.astral.sh/uv/), [Flet](https://flet.dev) `1.1.4`, [Playwright](https://playwright.dev), [pytest](https://docs.pytest.org) / [pytest-bdd](https://pytest-bdd.readthedocs.io), [ty](https://docs.astral.sh/ty/), [Ruff](https://docs.astral.sh/ruff/).

**Specs & References:**
- WSJF Matrix: [0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md)
- Cap 40 UX Contract (`UX APPROVED`): [2026-12-20-cap40-ux-contract.md](../specs/2026-12-20-cap40-ux-contract.md)
- Cap 40 Spec: [2026-12-20-cap40-windows-ingestion-gui-hardening-design.md](../specs/2026-12-20-cap40-windows-ingestion-gui-hardening-design.md)
- Cap 41 Spec: [2026-12-20-cap41-exhaustive-journey-verification-design.md](../specs/2026-12-20-cap41-exhaustive-journey-verification-design.md)
- Cap 42 Spec: [2026-12-20-cap42-core-reliability-performance-hygiene-design.md](../specs/2026-12-20-cap42-core-reliability-performance-hygiene-design.md)
- Canonical Journey Catalog: [USER_JOURNEYS_GUI.md](../../USER_JOURNEYS_GUI.md)
- Tech Debt Register: [tech-debt-register.md](../../backlog/tech-debt-register.md)

## Table of Contents

- [Global Constraints](#global-constraints)
- [Review Focus](#review-focus)
- [Parallel Execution, Isolation & Model-Tiering Matrix](#parallel-execution-isolation--model-tiering-matrix)
- [Wave 1: Parallel Backend Foundations, Tooling & Hygiene](#wave-1-parallel-backend-foundations-tooling--hygiene)
  - [Task 1: 40.1 + TD-007 + TD-008 — `.doc` Magic Bytes, Missing-Path Guard, Table Pipe Escape & OneDrive Hydration](#task-1-401--td-007--td-008--doc-magic-bytes-missing-path-guard-table-pipe-escape--onedrive-hydration)
  - [Task 2: 40.2b — Candidate Contract, Podcasting 2.0 & Structured Media Transcripts](#task-2-402b--candidate-contract-podcasting-20--structured-media-transcripts)
  - [Task 3: 40.3 + 42.3 + TD-006 + TD-013 — Browser `UserChoice`, Non-Automated Sign-In & Crawl Delay Throttling](#task-3-403--423--td-006--td-013--browser-userchoice-non-automated-sign-in--crawl-delay-throttling)
  - [Task 4: 41.1 + TD-041 — Journey Coverage Gate, Glossary Alignment & AST Gate Extension](#task-4-411--td-041--journey-coverage-gate-glossary-alignment--ast-gate-extension)
  - [Task 5: 42.1 + TD-033 — Domain State Coverage & Probe Cleanup](#task-5-421--td-033--domain-state-coverage--probe-cleanup)
  - [Task 6: 42.2 + TD-009 + TD-010 + TD-025 — Lossless Bundle Capacity, Oversize Warnings & Opt-In Wikilinks](#task-6-422--td-009--td-010--td-025--lossless-bundle-capacity-oversize-warnings--opt-in-wikilinks)
  - [Task 7: 42.5 + TD-011 + TD-026 — Dashboard Emit Error Handling & Watchlist Webhook Persistence](#task-7-425--td-011--td-026--dashboard-emit-error-handling--watchlist-webhook-persistence)
- [Wave 2: Extraction Fidelity, Shared Flet Primitives & Incremental Index](#wave-2-extraction-fidelity-shared-flet-primitives--incremental-index)
  - [Task 8: 40.2a — NotebookLM-Parity PDF, DOCX, PPTX & XLSX Extraction](#task-8-402a--notebooklm-parity-pdf-docx-pptx--xlsx-extraction)
  - [Task 9: 40.4a + TD-024 — Flet `1.1.4` Primitives, Config Resilience, Safe Subprocesses & Recursive Scan](#task-9-404a--td-024--flet-114-primitives-config-resilience-safe-subprocesses--recursive-scan)
  - [Task 10: 42.4a + 40.4b (Service) + TD-031 — Incremental Source Library Index & Headless I/O Helpers](#task-10-424a--404b-service--td-031--incremental-source-library-index--headless-io-helpers)
- [Wave 3: Clear Baseline AST Gate Early & Shared Golden/Fault Corpora](#wave-3-clear-baseline-ast-gate-early--shared-goldenfault-corpora)
  - [Task 11: 40.4b (GUI) — View Monolith I/O Extraction & AST Gate Zero](#task-11-404b-gui--view-monolith-io-extraction--ast-gate-zero)
  - [Task 12: 41.2 — Deterministic Fault & Golden Fidelity Corpora + GUI–CLI Parity](#task-12-412--deterministic-fault--golden-fidelity-corpora--guicli-parity)
- [Wave 4: All-View Hardening, Dark Mode Contrast & Off-Thread Refresh](#wave-4-all-view-hardening-dark-mode-contrast--off-thread-refresh)
  - [Task 13: 40.5a + 42.4b (GUI) + TD-037 — `SemanticPalette` Dark Mode, Copy Cleanup, Resets & Off-Thread Refresh](#task-13-405a--424b-gui--td-037--semanticpalette-dark-mode-copy-cleanup-resets--off-thread-refresh)
  - [Task 14: 40.5b — Wizard, Source Library, Settings & Diagnostics Hardening](#task-14-405b--wizard-source-library-settings--diagnostics-hardening)
- [Wave 5: Live E2E Parity, Tier 1 Journey Backfill, Fuzzing & CI Evidence](#wave-5-live-e2e-parity-tier-1-journey-backfill-fuzzing--ci-evidence)
  - [Task 15a: 41.3a — `ADD` Per-Click Playwright Journeys (12 Journeys, 8×6 Input–Preview–Output Matrix, `#16` & `#18`)](#task-15a-413a--add-per-click-playwright-journeys-12-journeys-86-inputpreviewoutput-matrix-16--18)
  - [Task 15b: 41.3b — `LIB` Per-Click Playwright Journeys (6 Journeys)](#task-15b-413b--lib-per-click-playwright-journeys-6-journeys)
  - [Task 15c: 41.3c — `CMP` & `MRG` Per-Click Playwright Journeys (9 Journeys)](#task-15c-413c--cmp--mrg-per-click-playwright-journeys-9-journeys)
  - [Task 15d: 40.5c + 41.3d — `SET` & `NAV` Journeys (11 Journeys, `#19`), `R8-04` & Vision Goldfish](#task-15d-405c--413d--set--nav-journeys-11-journeys-19-r8-04--vision-goldfish)
  - [Task 15e: 41.3e — CLI End-to-End Journeys & 117-Handler Coverage Audit](#task-15e-413e--cli-end-to-end-journeys--117-handler-coverage-audit)
  - [Task 16: 41.4 + 41.5 — Invariant Fuzzing, Journey-Aware Bug Context & CI Evidence Gates](#task-16-414--415--invariant-fuzzing-journey-aware-bug-context--ci-evidence-gates)
- [Wave 6: Final Verification Gate & OS Parity Disclosure](#wave-6-final-verification-gate--os-parity-disclosure)
- [Risks & Mitigations](#risks--mitigations)

## Global Constraints

- **100% Gherkin BDD:** Zero standalone `def test_*` functions; every test is paired 1:1 with a `.feature` file via `@scenario` under the 9-domain taxonomy (`tests/features/<domain>/<topic>.feature` + `tests/step_defs/<domain>/test_<topic>.py`).
- **Toolchain (`uv` exclusively):** Never invoke bare `python`, `pip`, `pipx`, `poetry`, or `virtualenv`. Emit ASCII-only stdout in `src/` and `scripts/` for Windows `cp1252` parity.
- **Determinism:** Run `uv run pytest -p randomly --count=5 <touched_tests>` on every created or modified test file. Replace fixed `time.sleep(...)` / `wait_for_timeout(...)` with condition-based waiting or injectable clocks/waiters.
- **Static Gates:**
  - `uv run python scripts/audit_ux_patterns.py` MUST exit with **0 violations** once Task 11 completes (baseline: 10 violations across `add_sync_wizard.py`, `compact_notebook.py`, `merge_notebooks.py`, and `source_library.py`, causing `tests/e2e/gui/test_gui_cold_start_and_faults_e2e.py::test_cold_start_fault_matrix_cli_parity_and_visual_qa` to fail).
  - `PYTHONIOENCODING=cp1252 uv run python scripts/verify_journey_coverage.py` MUST exit with **0** once Tasks 4 and 15 complete.
  - `uv run python scripts/verify_docs_integrity.py`, `uv run ty check src`, `uv run ruff check .`, and `uv run ruff format --check .` MUST pass.
- **Flet `1.1.4` API Invariants:** Wrap non-supporting controls with `with_semantics(label, control)` (`ft.Semantics`); put bottom padding on enclosing `ft.Container` (never `padding=` on `ft.Column`); size `Source Preview` via `ft.Container(width=880)` inside `ft.AlertDialog` (never `max_width=`); register `ft.Clipboard()` via `page.services.append(...)`; open URLs via `ft.UrlLauncher().launch_url()`; show Undo snackbars via `page.show_dialog(ft.SnackBar(...))`.
- **Per-Click Playwright E2E Contract:** Every interactive control touched by a journey test MUST be exercised via real user interactions (`scroll_into_view_if_needed()`, real click, real keyboard typing, `bounding_box()` non-zero check) asserting observable state changes and persisted on-disk outcomes (`config.json`, `sync_ledger.json`, Markdown bundles) with zero console/page/stderr errors. Never bypass with `el.evaluate("el => el.click()")` or assert `is_visible()` alone.
- **Large-File Read Discipline:** On files `> 300` LOC (e.g., `add_sync_wizard.py`, `universal_app.py`, `settings_tools.py`, `compact_notebook.py`, `merge_notebooks.py`, `source_library.py`, `parsers.py`), run `graphify outline` / `graphify callers` or `grep` first and use bounded `read` slices (`<= 250` lines).
- **Stage D Execution Hold:** Do **not** begin implementing `src/` code until the user approves this joint plan.

## Review Focus

1. **Silent extraction loss vs. NotebookLM parity:** PDF tables/outlines/annotations, low-yield 200+ DPI OCR fallback, DOCX headers/footers/footnotes/endnotes/hyperlinks/lists/emphasis/image captions, PPTX speaker notes/grouped shapes/charts, XLSX comments/uncalculated formulas/hidden sheets, and podcast/video `<podcast:transcript>` / speaker-paragraph structure must never silently collapse or truncate, and degraded extractions must carry explicit `extraction_quality`/`fidelity_warnings`.
2. **OLE2 `.doc` renamed to `.docx` & non-existent string paths (`TD-007`):** `DocxParser` must sniff header magic bytes before `python-docx` and rewind to offset `0`; `_read_source_content` must raise instead of returning a missing path string as text payload.
3. **Table pipe collisions (`TD-008`) & lossless bundle packing (`TD-009`, `42.2`):** Literal `|` in table cells must escape to `\|`; `BundleOptimizer` must count header + separator tokens and preserve document bodies byte-for-byte.
4. **Stale `linked_notebooks` or dropped fidelity metadata in `SourceLibraryService` cache (`42.4`):** Cache entries keyed by `(path, st_mtime_ns, st_size)` must retain `extraction_quality`/`fidelity_warnings` while recomputing `linked_notebooks` freshly from the current ledger on every call.
5. **Off-thread UI isolation & destructive reset coupling (`40.4`, `40.5`, `42.4`):** Zero `.update()` / `page.update()` calls from worker threads, single-flight guards on all async actions, `ProgressBar(value=0.0, visible=False)` at idle/error/cancel, and complete destructive-checkbox reset on target notebook switches.

## Parallel Execution, Isolation & Model-Tiering Matrix

Every task within a wave has **strictly disjoint file ownership** (zero overlapping writes inside a wave). **Default subagent tier is `Flash` (`general` default, no `model` override).** Escalate to the `gui` subagent (`flet` MCP enabled) only for multi-file [Flet](https://flet.dev) `1.1.4` refactors and live [Playwright](https://playwright.dev) E2E.

| Wave | Task | Scope / Feature(s) | Owned Files (Disjoint Within Wave) | Execution Mode | Model Tier |
| :---: | :---: | :--- | :--- | :--- | :--- |
| **1** | **1** | **40.1**, `TD-007`, `TD-008` | `src/notebookbridge/domain/exceptions.py`, `src/notebookbridge/extractors/parsers.py`, `src/notebookbridge/utils/cloud_placeholders.py`, `tests/step_defs/sources_discovery/test_cap40_doc_and_onedrive_hydration.py` | Parallel (worktree) | Flash (default) |
| **1** | **2** | **40.2b** | `src/notebookbridge/services/candidate_contract.py` *(new)*, `src/notebookbridge/extractors/media.py`, `src/notebookbridge/services/transcription_waterfall.py`, `tests/step_defs/sources_discovery/test_cap40_media_and_contract.py` | Parallel (worktree) | Flash (default) |
| **1** | **3** | **40.3**, **42.3**, `TD-006`, `TD-013` | `src/notebookbridge/services/browser_runtime.py`, `src/notebookbridge/services/auth_sessions.py`, `src/notebookbridge/adapters/dynamic_scraper.py`, `src/notebookbridge/services/policy.py`, `src/notebookbridge/gui/config.py`, `tests/step_defs/security_resilience/test_cap40_browser_runtime_selection.py`, `tests/step_defs/sources_discovery/test_cap42_scraper_crawl_delay_throttling.py` | Parallel (worktree) | Flash (default) |
| **1** | **4** | **41.1**, `TD-041` | `scripts/verify_journey_coverage.py` *(new)*, `scripts/audit_ux_patterns.py`, `scripts/validate_all.sh`, `docs/USE_CASE_TRACEABILITY.md`, `tests/step_defs/core_domain/test_cap41_journey_coverage_gate.py` | Parallel (worktree) | Flash (default) |
| **1** | **5** | **42.1**, `TD-004`, `TD-033` | `src/notebookbridge/services/validation.py`, `tests/step_defs/core_domain/test_cap42_domain_state_coverage.py` | Parallel (worktree) | Flash (default) |
| **1** | **6** | **42.2**, `TD-009`, `TD-010`, `TD-025` | `src/notebookbridge/services/bundle_optimizer.py`, `src/notebookbridge/extractors/obsidian.py`, `tests/step_defs/processing_targets/test_cap42_bundle_capacity_and_warnings.py` | Parallel (worktree) | Flash (default) |
| **1** | **7** | **42.5**, `TD-011`, `TD-026` | `src/notebookbridge/gui/web_dashboard.py`, `src/notebookbridge/domain/watchlist.py`, `src/notebookbridge/gui/state.py`, `tests/step_defs/monitoring_diagnostics/test_cap42_dashboard_emit_error_handling.py` | Parallel (worktree) | Flash (default) |
| **2** | **8** | **40.2a** | `src/notebookbridge/extractors/parsers.py`, `tests/step_defs/sources_discovery/test_cap40_pdf_preview_and_low_yield_guard.py` | Parallel (after Tasks 1, 2) | Flash (default) |
| **2** | **9** | **40.4a**, `TD-024` | `src/notebookbridge/gui/theme.py`, `src/notebookbridge/gui/universal_app.py`, `src/notebookbridge/gui/help_linker.py`, `src/notebookbridge/cli/bug_reporter.py`, `tests/step_defs/core_domain/test_cap40_flet_api_and_service_boundaries.py` | Parallel (after Task 3) | Escalated (`gui`) |
| **2** | **10** | **42.4a**, **40.4b** *(service)*, `TD-031` | `src/notebookbridge/services/source_library.py`, `tests/step_defs/sources_discovery/test_cap42_source_library_incremental_index.py` | Parallel (disjoint) | Flash (default) |
| **3** | **11** | **40.4b** *(GUI — AST gate zero)* | `src/notebookbridge/gui/views/{add_sync_wizard,compact_notebook,merge_notebooks,source_library}.py`, `tests/step_defs/core_domain/test_cap40_flet_api_and_service_boundaries.py` | Parallel (after Tasks 9, 10) | Escalated (`gui`) |
| **3** | **12** | **41.2** | `tests/fixtures/fault_builders.py` *(new)*, `tests/fixtures/faults/` *(new)*, `tests/fixtures/fidelity/` *(new)*, `tests/step_defs/sources_discovery/test_cap41_fault_fixtures_and_parity_corpus.py` | Parallel (after Tasks 1, 2, 8, 10) | Flash (default) |
| **4** | **13** | **40.5a**, **42.4b** *(GUI)*, `TD-037` | `src/notebookbridge/gui/universal_app.py`, `src/notebookbridge/gui/views/*.py`, `tests/step_defs/e2e/test_cap40_gui_hardening_and_e2e_parity.py` | Sequential (after Task 11) | Escalated (`gui`) |
| **4** | **14** | **40.5b** | `src/notebookbridge/gui/views/{add_sync_wizard,source_library,settings_tools,compact_notebook,merge_notebooks,import_export}.py`, `tests/step_defs/e2e/test_cap40_gui_hardening_and_e2e_parity.py` | Sequential (after Task 13) | Escalated (`gui`) |
| **5** | **15a** | **41.3a** (`ADD`, 12 journeys) | `tests/features/e2e/cap41_journeys_add.feature` *(new)*, `tests/step_defs/e2e/test_cap41_journeys_add.py` *(new)* | Parallel (after Tasks 12, 14) | Escalated (`gui`) |
| **5** | **15b** | **41.3b** (`LIB`, 6 journeys) | `tests/features/e2e/cap41_journeys_lib.feature` *(new)*, `tests/step_defs/e2e/test_cap41_journeys_lib.py` *(new)* | Parallel (after Tasks 12, 14) | Escalated (`gui`) |
| **5** | **15c** | **41.3c** (`CMP` + `MRG`, 9 journeys) | `tests/features/e2e/cap41_journeys_cmp_mrg.feature` *(new)*, `tests/step_defs/e2e/test_cap41_journeys_cmp_mrg.py` *(new)* | Parallel (after Tasks 12, 14) | Escalated (`gui`) |
| **5** | **15d** | **40.5c**, **41.3d** (`SET` + `NAV`, 11 journeys, `R8-04`, Vision Goldfish) | `tests/e2e/gui/test_gui_full_matrix_e2e.py`, `tests/features/e2e/cap41_journeys_set_nav.feature` *(new)*, `tests/step_defs/e2e/test_cap41_journeys_set_nav.py` *(new)*, `tests/step_defs/e2e/test_cap40_gui_hardening_and_e2e_parity.py` | Parallel (after Tasks 12, 14) | Escalated (`gui`) |
| **5** | **15e** | **41.3e** (CLI E2E + 117-handler audit) | `tests/features/e2e/cap41_cli_e2e_journeys.feature` *(new)*, `tests/step_defs/e2e/test_cap41_cli_e2e_journeys.py` *(new)*, `scripts/verify_journey_coverage.py` *(optional `--check-handlers`)* | Parallel (after Task 12) | Flash (default) |
| **5** | **16** | **41.4**, **41.5** | `src/notebookbridge/cli/bug_reporter.py`, `tests/features/e2e/gui_state_machine_invariants.feature`, `tests/step_defs/e2e/test_cap41_tier2_fuzzing_and_issue_context.py`, `.github/workflows/ci.yml`, `tests/step_defs/packaging_ci/test_cap41_ci_evidence_and_snapshot_gate.py` | Parallel (after Task 14; disjoint from 15a–15e) | Flash (default) |
| **6** | **Gate** | Final Joint Verification | Repo-wide verification, docs sync, OS parity disclosure | Sequential | Coordinator |

---

## Wave 1: Parallel Backend Foundations, Tooling & Hygiene

### Task 1: 40.1 + `TD-007` + `TD-008` — `.doc` Magic Bytes, Missing-Path Guard, Table Pipe Escape & OneDrive Hydration

**Files:**
- Modify: `src/notebookbridge/domain/exceptions.py`
- Modify: `src/notebookbridge/extractors/parsers.py` (`_read_source_content` line `54`, `_format_markdown_table` line `236`, `DocxParser`)
- Modify: `src/notebookbridge/utils/cloud_placeholders.py`
- Create: `tests/step_defs/sources_discovery/test_cap40_doc_and_onedrive_hydration.py`
- Planned Feature: `tests/features/sources_discovery/cap40_doc_and_onedrive_hydration.feature`

**Interfaces:**
- Produces:
  - `LegacyDocumentFormatError(UnsupportedFormatError)` with plain-English save-as-`.docx` guidance.
  - `DocxParser` header sniffing (`D0 CF 11 E0 A1 B1 1A E1` OLE2, `50 4B 03 04` ZIP, `b""` retryable incomplete) with `seek(0)` rewind before `python-docx`.
  - `_read_source_content(source: bytes | str | Path) -> tuple[str, str | None]` raising `FileNotFoundError` / `DocumentCorruptedError` for non-existent string paths instead of echoing the path as payload (`TD-007`).
  - `_format_markdown_table(rows: list[list[str]]) -> str` escaping literal `|` as `\|` inside cell text (`TD-008`).
  - `hydrate_cloud_placeholder(path: Path, *, timeout_s: float = 15.0, cancel_event: threading.Event | None = None, progress_callback: Callable[[str], None] | None = None, batch_deadline: float | None = None) -> HydrationResult`.

- [ ] **Step 1: Write failing `pytest-bdd` step definitions** for all 3 scenarios in `cap40_doc_and_onedrive_hydration.feature`, plus assertions for missing path strings (`TD-007`) and cell pipe escaping (`TD-008`).
- [ ] **Step 2: Run tests to verify failure:** `uv run pytest tests/step_defs/sources_discovery/test_cap40_doc_and_onedrive_hydration.py -q --tb=short --no-cov`
- [ ] **Step 3: Implement** `LegacyDocumentFormatError`, `DocxParser` magic-byte sniffing, `_read_source_content` missing-path guard, `_format_markdown_table` pipe escaping, and cancellable `hydrate_cloud_placeholder(...)`.
- [ ] **Step 4: Verify:**
  - `uv run pytest -p randomly --count=5 tests/step_defs/sources_discovery/test_cap40_doc_and_onedrive_hydration.py -q --tb=short --no-cov`
  - `uv run ty check src && uv run ruff check src/notebookbridge/domain/exceptions.py src/notebookbridge/extractors/parsers.py src/notebookbridge/utils/cloud_placeholders.py`
- [ ] **Step 5: Commit:** `feat(cap40): route legacy .doc, harden parsers (TD-007/TD-008), and bound OneDrive hydration (40.1)`

### Task 2: 40.2b — Candidate Contract, Podcasting 2.0 & Structured Media Transcripts

**Files:**
- Create: `src/notebookbridge/services/candidate_contract.py`
- Modify: `src/notebookbridge/extractors/media.py`
- Modify: `src/notebookbridge/services/transcription_waterfall.py`
- Create: `tests/step_defs/sources_discovery/test_cap40_media_and_contract.py`
- Planned Feature: `tests/features/sources_discovery/cap40_pdf_preview_and_low_yield_guard.feature` *(media + contract scenarios; paired with Task 8)*

**Interfaces:**
- Produces:
  - `build_candidate_dict(*, candidate_id: str, title: str, content: str, source_type: str, metadata: dict[str, object] | None = None, **extra: object) -> dict[str, object]` guaranteeing full `"content"` separately from `content[:280]` `"content_preview"` plus `extraction_quality` / `fidelity_warnings`.
  - `filter_selected_candidates(extracted_documents: Sequence[dict[str, object]], selected_ids: set[str], removed_ids: set[str]) -> list[dict[str, object]]`.
  - `validate_cloud_storage_url(url: str) -> tuple[bool, str]`.
  - `MediaTranscriptExtractor` & `MediaTranscriptionWaterfall`: parse Podcasting 2.0 `<podcast:transcript>` tags (VTT/SRT/JSON/TXT) preferred over show notes; preserve rich HTML show-note paragraph structure; preserve paragraph breaks, speaker labels, and optional timestamps in YouTube/Vimeo/podcast transcripts (never collapsing cues into one line); attach explicit `transcription_tier`, `auto_generated_captions`, `jit_fallback_notice`, and `fidelity_warnings`; expose direct URL passthrough metadata.

- [ ] **Step 1: Write failing `pytest-bdd` step definitions** covering `build_candidate_dict`, `filter_selected_candidates`, `validate_cloud_storage_url`, `<podcast:transcript>`, rich HTML show notes, and speaker/paragraph preservation.
- [ ] **Step 2: Run tests to verify failure:** `uv run pytest tests/step_defs/sources_discovery/test_cap40_media_and_contract.py -q --tb=short --no-cov`
- [ ] **Step 3: Implement** `candidate_contract.py` and the structured media extraction upgrades in `media.py` and `transcription_waterfall.py`.
- [ ] **Step 4: Verify:**
  - `uv run pytest -p randomly --count=5 tests/step_defs/sources_discovery/test_cap40_media_and_contract.py -q --tb=short --no-cov`
  - `uv run ty check src && uv run ruff check src/notebookbridge/services/candidate_contract.py src/notebookbridge/extractors/media.py src/notebookbridge/services/transcription_waterfall.py`
- [ ] **Step 5: Commit:** `feat(cap40): add candidate contract and Podcasting 2.0 / structured media transcripts (40.2b)`

### Task 3: 40.3 + 42.3 + `TD-006` + `TD-013` — Browser `UserChoice`, Non-Automated Sign-In & Crawl Delay Throttling

**Files:**
- Modify: `src/notebookbridge/services/browser_runtime.py`
- Modify: `src/notebookbridge/services/auth_sessions.py`
- Modify: `src/notebookbridge/adapters/dynamic_scraper.py`
- Modify: `src/notebookbridge/services/policy.py` (`TD-013` docstring / `_parser_cache` comment)
- Modify: `src/notebookbridge/gui/config.py` (`AppConfig.preferred_browser`)
- Create: `tests/step_defs/security_resilience/test_cap40_browser_runtime_selection.py`
- Create: `tests/step_defs/sources_discovery/test_cap42_scraper_crawl_delay_throttling.py`
- Planned Features: `cap40_browser_runtime_selection.feature`, `cap42_scraper_crawl_delay_throttling.feature`

**Interfaces:**
- Produces:
  - `detect_os_default_browser(preferred_browser: str = "auto", prog_id_reader: Callable[[], str | None] | None = None) -> tuple[str, str]`.
  - `build_default_launch_args(platform_name: str | None = None) -> list[str]` (strips `--disable-setuid-sandbox` and `--no-sandbox` on `win32`/`darwin`; shared with `dynamic_scraper.py`).
  - `AppConfig.preferred_browser: str = "auto"` persisted in `config.json`.
  - Single-flight `_is_authenticating` guard, `subprocess.Popen` real browser launch with `--user-data-dir`, and `clean_stale_locks(profile_dir: Path)` cleanup in `try/finally`.
  - `DynamicWebScraper` injectable `clock: Callable[[], float] = time.monotonic` and `waiter: Callable[[float], Any]` (default `threading.Event().wait`), per-domain `_apply_crawl_delay(url)` before `page.goto(url)` in both `scrape_url` and `discover_feeds`, preserving **full rendered page context without truncation**.

- [ ] **Step 1: Write failing `pytest-bdd` step definitions** for all 4 scenarios in `cap40_browser_runtime_selection.feature` and all 4 scenarios in `cap42_scraper_crawl_delay_throttling.feature` (plus full rendered page context assertion).
- [ ] **Step 2: Run tests to verify failure:** `uv run pytest tests/step_defs/security_resilience/test_cap40_browser_runtime_selection.py tests/step_defs/sources_discovery/test_cap42_scraper_crawl_delay_throttling.py -q --tb=short --no-cov`
- [ ] **Step 3: Implement** browser runtime selection, `Popen` sign-in cleanup, crawl-delay throttling, full rendered page preservation, and `TD-013` docstring.
- [ ] **Step 4: Verify:**
  - `uv run pytest -p randomly --count=5 tests/step_defs/security_resilience/test_cap40_browser_runtime_selection.py tests/step_defs/sources_discovery/test_cap42_scraper_crawl_delay_throttling.py -q --tb=short --no-cov`
  - `uv run ty check src && uv run ruff check src/notebookbridge/services/browser_runtime.py src/notebookbridge/services/auth_sessions.py src/notebookbridge/adapters/dynamic_scraper.py src/notebookbridge/services/policy.py src/notebookbridge/gui/config.py`
- [ ] **Step 5: Commit:** `feat(cap40,cap42): add UserChoice browser auth and ethical crawl delay throttling (40.3, 42.3)`

### Task 4: 41.1 + `TD-041` — Journey Coverage Gate, Glossary Alignment & AST Gate Extension

**Files:**
- Create: `scripts/verify_journey_coverage.py`
- Modify: `scripts/audit_ux_patterns.py` (`TD-041`: inspect custom `ft.Control` subclasses outside `src/notebookbridge/gui/views/`)
- Modify: `scripts/validate_all.sh` (wire `verify_journey_coverage.py` in Step 1.5 with `PYTHONIOENCODING=cp1252`)
- Modify: `docs/USE_CASE_TRACEABILITY.md` (align active rows to Glossary Primary Workflow names; isolate retired `UC-*`/`ST-*`/`Update Notebook` note)
- Create: `tests/step_defs/core_domain/test_cap41_journey_coverage_gate.py`
- Planned Feature: `tests/features/core_domain/cap41_journey_coverage_gate.feature`

**Interfaces:**
- Produces:
  - `scripts/verify_journey_coverage.py` validating `^(ADD|LIB|CMP|MRG|SET|NAV)-[HEXR][1-9][0-9]*$` from `docs/USER_JOURNEYS_GUI.md` against `@journey:<ID>` tags and `@issue:<N>` tags on `R` rows, ASCII-only output, non-zero exit on duplicates/malformed/missing/orphans.
  - Extended `scripts/audit_ux_patterns.py` scanning custom `ft.Control` subclasses outside `gui/views/` (`TD-041`).

- [ ] **Step 1: Write failing `pytest-bdd` step definitions** for all 3 scenarios in `cap41_journey_coverage_gate.feature`.
- [ ] **Step 2: Run tests to verify failure:** `uv run pytest tests/step_defs/core_domain/test_cap41_journey_coverage_gate.py -q --tb=short --no-cov`
- [ ] **Step 3: Implement** `scripts/verify_journey_coverage.py`, `TD-041` AST extension, `validate_all.sh` Step 1.5 wiring (supporting `--allow-planned` until Task 15 backfills `@journey:*` tags if needed, switched to strict in Task 15), and `USE_CASE_TRACEABILITY.md` alignment.
- [ ] **Step 4: Verify:**
  - `uv run pytest -p randomly --count=5 tests/step_defs/core_domain/test_cap41_journey_coverage_gate.py -q --tb=short --no-cov`
  - `PYTHONIOENCODING=cp1252 uv run python scripts/verify_docs_integrity.py`
  - `uv run ruff check scripts/verify_journey_coverage.py scripts/audit_ux_patterns.py`
- [ ] **Step 5: Commit:** `feat(cap41): add journey coverage gate, Glossary traceability, and AST gate extension (41.1, TD-041)`

### Task 5: 42.1 + `TD-033` — Domain State Coverage & Probe Cleanup

**Files:**
- Modify: `src/notebookbridge/services/validation.py` (`_probe_writable_paths` removes newly created empty transient dirs)
- Create: `tests/step_defs/core_domain/test_cap42_domain_state_coverage.py`
- Planned Feature: `tests/features/core_domain/cap42_domain_state_coverage.feature`

- [ ] **Step 1: Write failing `pytest-bdd` step definitions** for all 4 scenarios in `cap42_domain_state_coverage.feature`.
- [ ] **Step 2: Run tests to verify failure:** `uv run pytest tests/step_defs/core_domain/test_cap42_domain_state_coverage.py -q --tb=short --no-cov`
- [ ] **Step 3: Implement** transient directory tracking and cleanup in `PreflightValidator._probe_writable_paths` (leaving pre-existing directories intact).
- [ ] **Step 4: Verify:**
  - `uv run pytest -p randomly --count=5 tests/step_defs/core_domain/test_cap42_domain_state_coverage.py -q --tb=short --no-cov`
  - `uv run pytest tests/step_defs/core_domain/test_cap42_domain_state_coverage.py --cov=notebookbridge.domain.state --cov-report=term-missing` *(confirm `>= 80%`)*
- [ ] **Step 5: Commit:** `test(cap42): close domain/state.py coverage and clean probe dirs (42.1, TD-004, TD-033)`

### Task 6: 42.2 + `TD-009` + `TD-010` + `TD-025` — Lossless Bundle Capacity, Oversize Warnings & Opt-In Wikilinks

**Files:**
- Modify: `src/notebookbridge/services/bundle_optimizer.py`
- Modify: `src/notebookbridge/extractors/obsidian.py`
- Create: `tests/step_defs/processing_targets/test_cap42_bundle_capacity_and_warnings.py`
- Planned Feature: `tests/features/processing_targets/cap42_bundle_capacity_and_warnings.feature`

**Interfaces:**
- Produces:
  - `_format_document_entry(doc: SourceDocument) -> str` shared by `create_optimal_bundles` and `_build_consolidated_source`, counting separator token `---` (`1` word when `current_docs` non-empty).
  - `logger.warning(...)` when a single formatted document exceeds `max_words_per_bundle`.
  - Lossless byte-for-byte preservation of document bodies (Markdown tables, headings, footnotes, speaker notes, transcripts) during packing.
  - `ObsidianExporter.convert_wikilinks(..., auto_link_phrases: bool = False)` keeping `Chapter N` / `Section N` active by default while gating arbitrary capitalized `"See ..."` prose (`TD-025`).

- [ ] **Step 1: Write failing `pytest-bdd` step definitions** for all 4 scenarios in `cap42_bundle_capacity_and_warnings.feature`.
- [ ] **Step 2: Run tests to verify failure:** `uv run pytest tests/step_defs/processing_targets/test_cap42_bundle_capacity_and_warnings.py -q --tb=short --no-cov`
- [ ] **Step 3: Implement** `_format_document_entry`, header/separator word counting, oversize `WARNING` logging, lossless body packing, and opt-in `auto_link_phrases`.
- [ ] **Step 4: Verify:**
  - `uv run pytest -p randomly --count=5 tests/step_defs/processing_targets/test_cap42_bundle_capacity_and_warnings.py -q --tb=short --no-cov`
  - `uv run ty check src && uv run ruff check src/notebookbridge/services/bundle_optimizer.py src/notebookbridge/extractors/obsidian.py`
- [ ] **Step 5: Commit:** `feat(cap42): enforce lossless bundle capacity, oversize warnings, and opt-in wikilinks (42.2)`

### Task 7: 42.5 + `TD-011` + `TD-026` — Dashboard Emit Error Handling & Watchlist Webhook Persistence

**Files:**
- Modify: `src/notebookbridge/gui/web_dashboard.py`
- Modify: `src/notebookbridge/domain/watchlist.py`
- Modify: `src/notebookbridge/gui/state.py`
- Create: `tests/step_defs/monitoring_diagnostics/test_cap42_dashboard_emit_error_handling.py`
- Planned Feature: `tests/features/monitoring_diagnostics/cap42_dashboard_emit_error_handling.feature`

- [ ] **Step 1: Write failing `pytest-bdd` step definitions** for both scenarios in `cap42_dashboard_emit_error_handling.feature`.
- [ ] **Step 2: Run tests to verify failure:** `uv run pytest tests/step_defs/monitoring_diagnostics/test_cap42_dashboard_emit_error_handling.py -q --tb=short --no-cov`
- [ ] **Step 3: Implement** `try { ... } catch (_err) { emitFeedbackEl.textContent = "Publish failed (network error)"; }` in `#emit-event-form`, and persist `webhook_url: str = ""` + `webhook_secret_ref: str = ""` (never plaintext `webhook_secret`) on `WatchlistEntry` and `GuiWorkspaceState.register_watchlist_entry`.
- [ ] **Step 4: Verify:**
  - `uv run pytest -p randomly --count=5 tests/step_defs/monitoring_diagnostics/test_cap42_dashboard_emit_error_handling.py -q --tb=short --no-cov`
  - `uv run ty check src && uv run ruff check src/notebookbridge/gui/web_dashboard.py src/notebookbridge/domain/watchlist.py src/notebookbridge/gui/state.py`
- [ ] **Step 5: Commit:** `feat(cap42): catch dashboard emit rejections and persist webhook refs (42.5)`

---

## Wave 2: Extraction Fidelity, Shared Flet Primitives & Incremental Index

### Task 8: 40.2a — NotebookLM-Parity PDF, DOCX, PPTX & XLSX Extraction

**Files:**
- Modify: `src/notebookbridge/extractors/parsers.py` *(after Task 1)*
- Create: `tests/step_defs/sources_discovery/test_cap40_pdf_preview_and_low_yield_guard.py`
- Planned Feature: `tests/features/sources_discovery/cap40_pdf_preview_and_low_yield_guard.feature`

**Interfaces:**
- Consumes: `DocxParser` magic-byte guard & `_format_markdown_table` (Task 1); `build_candidate_dict` (Task 2).
- Produces:
  - `PDFParser`: Markdown tables via `page.extract_tables()`, outline/bookmark headings & annotations, per-page low-yield OCR fallback (`< 80` non-whitespace chars/page with images) using `ImagePreprocessingOptions()` at `200+` DPI, metadata keys `char_count`, `page_count`, `chars_per_page`, `low_yield_warning`, `extraction_quality`, `fidelity_warnings`, and `raw_pdf_passthrough` support.
  - `DocxParser`: headers/footers, footnotes/endnotes, hyperlinks, bullet/numbered list markers, inline bold/italic/code runs, and embedded image alt-text/captions.
  - `PptxParser`: speaker notes (`slide.notes_slide.notes_text_frame`), recursive grouped shapes, chart titles/data labels alongside slide text and Markdown tables.
  - `XlsxParser`: cell comments/notes, uncalculated-formula detection (`data_only=True` yielding `None` when formula exists), and hidden-sheet `fidelity_warnings`.

- [ ] **Step 1: Write failing `pytest-bdd` step definitions** for the PDF/DOCX/PPTX/XLSX parity scenarios in `cap40_pdf_preview_and_low_yield_guard.feature`.
- [ ] **Step 2: Run tests to verify failure:** `uv run pytest tests/step_defs/sources_discovery/test_cap40_pdf_preview_and_low_yield_guard.py -q --tb=short --no-cov`
- [ ] **Step 3: Implement** the PDF, DOCX, PPTX, and XLSX NotebookLM-parity upgrades in `src/notebookbridge/extractors/parsers.py`.
- [ ] **Step 4: Verify:**
  - `uv run pytest -p randomly --count=5 tests/step_defs/sources_discovery/test_cap40_pdf_preview_and_low_yield_guard.py -q --tb=short --no-cov`
  - `uv run ty check src && uv run ruff check src/notebookbridge/extractors/parsers.py`
- [ ] **Step 5: Commit:** `feat(cap40): deliver NotebookLM-parity PDF/DOCX/PPTX/XLSX extraction fidelity (40.2a)`

### Task 9: 40.4a + `TD-024` — Flet `1.1.4` Primitives, Config Resilience, Safe Subprocesses & Recursive Scan

**Files:**
- Modify: `src/notebookbridge/gui/theme.py`
- Modify: `src/notebookbridge/gui/universal_app.py` *(also implements `TD-024` in `load_candidate_sources_from_path`, line `523`)*
- Modify: `src/notebookbridge/gui/help_linker.py`
- Modify: `src/notebookbridge/cli/bug_reporter.py`
- Create: `tests/step_defs/core_domain/test_cap40_flet_api_and_service_boundaries.py`
- Planned Feature: `tests/features/core_domain/cap40_flet_api_and_service_boundaries.feature` *(Scenarios 2–4; Scenario 1 enabled in Task 11)*

**Interfaces:**
- Consumes: `AppConfig.preferred_browser` from Task 3.
- Produces:
  - `with_semantics(label: str, control: ft.Control) -> ft.Semantics` and `ft.ScrollbarTheme(thumb_visibility=True)` in `gui/theme.py`.
  - Ordered modal stack `list[ft.AlertDialog]` (replacing `set[int]`), `set_status_bar(text: str, progress: float = 0.0)` clamping `[0.0, 1.0]` / normalizing `> 1.0` via `/ 100.0` / hiding at `0.0`, `ft.Clipboard()` via `page.services.append(...)`, `ft.UrlLauncher().launch_url()`, `page.show_dialog(ft.SnackBar(...))`, and cold-start `AppConfig()` fallback coercing malformed `schema_version` to `2`.
  - `load_candidate_sources_from_path(..., max_depth: int = 1)` reusing a cached `CompositeDocumentParser` instance (`TD-024`).
  - `html.escape(anchor, quote=True)` in `HelpLinker`.
  - `shutil.which("gh")` with `timeout=30.0` and redacted stderr in `cli/bug_reporter.py`.

- [ ] **Step 1: Write failing `pytest-bdd` step definitions** for Scenarios 2–4 of `cap40_flet_api_and_service_boundaries.feature` plus recursive depth / cached parser reuse (`TD-024`).
- [ ] **Step 2: Run tests to verify failure:** `uv run pytest tests/step_defs/core_domain/test_cap40_flet_api_and_service_boundaries.py -q --tb=short --no-cov`
- [ ] **Step 3: Implement** shared Flet `1.1.4` primitives (verify constructors via `flet-mcp` `get_api`), config fallback, HTML escaping, safe `gh` subprocess, and `TD-024`.
- [ ] **Step 4: Verify:**
  - `uv run pytest -p randomly --count=5 tests/step_defs/core_domain/test_cap40_flet_api_and_service_boundaries.py -q --tb=short --no-cov`
  - `uv run ty check src && uv run ruff check src/notebookbridge/gui/theme.py src/notebookbridge/gui/universal_app.py src/notebookbridge/gui/help_linker.py src/notebookbridge/cli/bug_reporter.py`
- [ ] **Step 5: Commit:** `feat(cap40): harden Flet 1.1.4 primitives, config fallback, safe gh, and parser reuse (40.4a, TD-024)`

### Task 10: 42.4a + 40.4b (Service) + `TD-031` — Incremental Source Library Index & Headless I/O Helpers

**Files:**
- Modify: `src/notebookbridge/services/source_library.py`
- Create: `tests/step_defs/sources_discovery/test_cap42_source_library_incremental_index.py`
- Planned Feature: `tests/features/sources_discovery/cap42_source_library_incremental_index.feature` *(Scenarios 1, 2, 4; Scenario 3 GUI thread check enabled in Task 13)*

**Interfaces:**
- Produces:
  - In-memory `self._index_cache: dict[str, tuple[int, int, SourceLibraryEntry]]` keyed by absolute path storing `(st_mtime_ns, st_size, base_entry)` **including `extraction_quality` and `fidelity_warnings` metadata**. Always recomputes `linked_notebooks` freshly when `ledger is not None` and evicts deleted files after each walk.
  - `_is_before` / `_is_after` comparing parsed `datetime.fromisoformat` values with string fallback for unparseable timestamps (`TD-031`).
  - Headless file-ops helpers (shared YAML frontmatter strip, safe directory list, atomic read/write) consumed by Task 11 to clear all 9 direct view-layer filesystem violations.

- [ ] **Step 1: Write failing `pytest-bdd` step definitions** for Scenarios 1, 2, and 4 of `cap42_source_library_incremental_index.feature`, asserting `extraction_quality`/`fidelity_warnings` survive cache hits.
- [ ] **Step 2: Run tests to verify failure:** `uv run pytest tests/step_defs/sources_discovery/test_cap42_source_library_incremental_index.py -q --tb=short --no-cov`
- [ ] **Step 3: Implement** incremental cache, ISO-8601 comparison (`TD-031`), and headless file-ops helpers on `SourceLibraryService`.
- [ ] **Step 4: Verify:**
  - `uv run pytest -p randomly --count=5 tests/step_defs/sources_discovery/test_cap42_source_library_incremental_index.py -q --tb=short --no-cov`
  - `uv run ty check src && uv run ruff check src/notebookbridge/services/source_library.py`
- [ ] **Step 5: Commit:** `feat(cap42,cap40): add incremental SourceLibraryService cache, fidelity retention, and I/O helpers (42.4a, TD-031)`

---

## Wave 3: Clear Baseline AST Gate Early & Shared Golden/Fault Corpora

### Task 11: 40.4b (GUI) — View Monolith I/O Extraction & AST Gate Zero

> **Early CI Baseline Fix:** Clears the pre-existing static AST UX gate violations reported by `tests/e2e/gui/test_gui_cold_start_and_faults_e2e.py::test_cold_start_fault_matrix_cli_parity_and_visual_qa`.

**Files:**
- Modify: `src/notebookbridge/gui/views/add_sync_wizard.py` *(clear lines `971`, `1543`, `1590`, `1622`, `2279`, `2295`, `3296`)*
- Modify: `src/notebookbridge/gui/views/compact_notebook.py` *(clear line `719`)*
- Modify: `src/notebookbridge/gui/views/merge_notebooks.py` *(clear line `1154`)*
- Modify: `src/notebookbridge/gui/views/source_library.py` *(clear line `569`)*
- Modify: `tests/step_defs/core_domain/test_cap40_flet_api_and_service_boundaries.py` *(enable Scenario 1: AST gate == 0)*

**Interfaces:**
- Consumes: Shared `ft.FilePicker` owned by `universal_app.py` (Task 9); headless I/O helpers on `SourceLibraryService` (Task 10).

- [ ] **Step 1: Add Scenario 1 assertion** verifying `scripts/audit_ux_patterns.py` exits `0` with zero violations.
- [ ] **Step 2: Confirm baseline violations:** `uv run python scripts/audit_ux_patterns.py` *(expect 10 violations across the 4 views)*.
- [ ] **Step 3: Remove competing `ft.FilePicker()`** at `add_sync_wizard.py:971` and delegate all 9 direct `iterdir()`/`read_text()`/`write_text()` calls to `SourceLibraryService`.
- [ ] **Step 4: Verify:**
  - `uv run python scripts/audit_ux_patterns.py` *(Expected: exit `0`, zero violations)*
  - `uv run pytest -p randomly --count=5 tests/step_defs/core_domain/test_cap40_flet_api_and_service_boundaries.py -q --tb=short --no-cov`
  - `uv run ty check src && uv run ruff check src/notebookbridge/gui/views/`
- [ ] **Step 5: Commit:** `refactor(cap40): clear all static AST UX gate violations across gui/views/ (40.4b)`

### Task 12: 41.2 — Deterministic Fault & Golden Fidelity Corpora + GUI–CLI Parity

**Files:**
- Create: `tests/fixtures/fault_builders.py`
- Create: `tests/fixtures/faults/` *(deterministic builders/manifests — zero large opaque binaries)*
- Create: `tests/fixtures/fidelity/` *(golden PDF, DOCX, PPTX, XLSX, podcast RSS `<podcast:transcript>`, video caption fixtures)*
- Create: `tests/step_defs/sources_discovery/test_cap41_fault_fixtures_and_parity_corpus.py`
- Planned Feature: `tests/features/sources_discovery/cap41_fault_fixtures_and_parity_corpus.feature`

**Interfaces:**
- Consumes: Parsers & media extractors (Tasks 1, 2, 8); `SourceLibraryService` (Task 10); `BundleOptimizer` (Task 6).
- Produces: Reusable offline fixtures for corrupt PDF, 0-byte DOCX, OLE2 `.doc`, non-UTF8, low-yield PDF, OneDrive stub, expired auth, missing runtime, read-only dir, HTTP 429/500, Unicode/long Windows-style paths, plus NotebookLM-parity golden source fixtures asserting zero silent loss and identical full extracted content, `config.json`, `sync_ledger.json`, fidelity metadata, and compacted Markdown across CLI and GUI.

- [ ] **Step 1: Write failing `pytest-bdd` step definitions** for all 3 scenarios in `cap41_fault_fixtures_and_parity_corpus.feature`.
- [ ] **Step 2: Run tests to verify failure:** `uv run pytest tests/step_defs/sources_discovery/test_cap41_fault_fixtures_and_parity_corpus.py -q --tb=short --no-cov`
- [ ] **Step 3: Implement** `tests/fixtures/fault_builders.py`, `tests/fixtures/faults/`, and `tests/fixtures/fidelity/` generators with HTTP 429/500 local server fixture.
- [ ] **Step 4: Verify:**
  - `uv run pytest -p randomly --count=5 tests/step_defs/sources_discovery/test_cap41_fault_fixtures_and_parity_corpus.py -q --tb=short --no-cov`
  - `uv run ruff check tests/fixtures/ tests/step_defs/sources_discovery/test_cap41_fault_fixtures_and_parity_corpus.py`
- [ ] **Step 5: Commit:** `test(cap41): add deterministic fault and golden fidelity corpora with GUI-CLI parity (41.2)`

---

## Wave 4: All-View Hardening, Dark Mode Contrast & Off-Thread Refresh

### Task 13: 40.5a + 42.4b (GUI) + `TD-037` — `SemanticPalette` Dark Mode, Copy Cleanup, Resets & Off-Thread Refresh

**Files:**
- Modify: `src/notebookbridge/gui/universal_app.py` (`apply_theme_mode()` re-syncing `_sync_reauth_banner` and `_sync_error_banner`)
- Modify: `src/notebookbridge/gui/views/{add_sync_wizard,compact_notebook,merge_notebooks,settings_tools,source_library,import_export}.py`
- Modify: `tests/step_defs/sources_discovery/test_cap42_source_library_incremental_index.py` *(enable Scenario 3: off-thread refresh fallback when `coordinator` is `None`)*
- Create: `tests/step_defs/e2e/test_cap40_gui_hardening_and_e2e_parity.py` *(Scenarios 1–2)*

- [ ] **Step 1: Write failing `pytest-bdd` step definitions** for Scenarios 1–2 of `cap40_gui_hardening_and_e2e_parity.feature` and Scenario 3 of `cap42_source_library_incremental_index.feature`.
- [ ] **Step 2: Run tests to verify failure.**
- [ ] **Step 3: Migrate ~65+ hardcoded light-mode tokens** to `get_semantic_palette(is_dark)`, re-sync banners in `apply_theme_mode()`, enforce the Plain-English Copy Table, wire `_reset_target_selection_state()` + case-insensitive Merge/Create guards, and replace synchronous `SourceLibraryView._on_refresh_clicked` fallback with a daemon `threading.Thread` (`TD-037`).
- [ ] **Step 4: Verify:**
  - `uv run pytest -p randomly --count=5 tests/step_defs/e2e/test_cap40_gui_hardening_and_e2e_parity.py tests/step_defs/sources_discovery/test_cap42_source_library_incremental_index.py -q --tb=short --no-cov`
  - `uv run python scripts/audit_ux_patterns.py && uv run ty check src && uv run ruff check src/notebookbridge/gui/`
- [ ] **Step 5: Commit:** `feat(cap40,cap42): migrate views to SemanticPalette, enforce resets, and thread SourceLibrary refresh (40.5a, 42.4b)`

### Task 14: 40.5b — Wizard, Source Library, Settings & Diagnostics Hardening

**Files:**
- Modify: `src/notebookbridge/gui/views/add_sync_wizard.py`
- Modify: `src/notebookbridge/gui/views/source_library.py`
- Modify: `src/notebookbridge/gui/views/settings_tools.py`
- Modify: `src/notebookbridge/gui/views/compact_notebook.py`
- Modify: `src/notebookbridge/gui/views/merge_notebooks.py`
- Modify: `src/notebookbridge/gui/views/import_export.py`
- Modify: `tests/step_defs/e2e/test_cap40_gui_hardening_and_e2e_parity.py` *(enable Scenario 3)*

- [ ] **Step 1: Add failing Scenario 3 step definitions** covering single-flight guards, focus-preserving filter `TextField`s, `Source Preview` `ft.Container(width=880)`, inline hydration + collapsed `Skipped files`, `raw_pdf_passthrough`, `preferred_browser`, `whisper_model_dropdown`, `activity_log_list` 500-entry cap, IMAP inline validation, responsive `600px` breakpoint, and `ImportExportView` plain-English copy.
- [ ] **Step 2: Run tests to verify failure.**
- [ ] **Step 3: Wire Task 1–3 backend helpers and apply all UX Contract §3 controls** (keeping `wiz_path_input` and `modal_review_staged` filter outside rebuilt containers and bottom scroll clearance on enclosing `ft.Container`).
- [ ] **Step 4: Verify:**
  - `uv run pytest -p randomly --count=5 tests/step_defs/e2e/test_cap40_gui_hardening_and_e2e_parity.py -q --tb=short --no-cov`
  - `uv run python scripts/audit_ux_patterns.py && uv run ty check src && uv run ruff check src/notebookbridge/gui/`
- [ ] **Step 5: Commit:** `feat(cap40): harden wizard, source library, settings, and diagnostics views (40.5b)`

---

## Wave 5: Live E2E Parity, Tier 1 Journey Backfill, Fuzzing & CI Evidence

### Task 15a: 41.3a — `ADD` Per-Click Playwright Journeys (12 Journeys, 8×6 Input–Preview–Output Matrix, `#16` & `#18`)

**Files:**
- Create: `tests/features/e2e/cap41_journeys_add.feature` *(12 individual `@journey:ADD-*` scenarios + explicit `8 inputs -> preview (content + metadata) -> 6 outputs` Scenario Outlines)*
- Create: `tests/step_defs/e2e/test_cap41_journeys_add.py`

- [ ] **Step 1: Author 1:1 `@journey:<ID>` scenarios** for all 12 `ADD` journeys in [USER_JOURNEYS_GUI.md](../../USER_JOURNEYS_GUI.md): `ADD-H1`, `ADD-H2`, `ADD-H3`, `ADD-H4`, `ADD-E1`, `ADD-E2`, `ADD-E3`, `ADD-X1`, `ADD-X2`, `ADD-X3`, `ADD-R1 @issue:16`, `ADD-R2 @issue:18`.
- [ ] **Step 2: Add explicit `Input -> Preview (Content + Metadata) -> Output` Scenario Outlines** (deterministic offline mocks; one row per input/output so no passing sibling masks a broken one):
  - **All 8 Step 1 Inputs:** (1) Local Files & Folders (`PDF`, `DOCX`, `PPTX`, `XLSX`, `HTML`, `MD`, OCR image), (2) Web URL crawl, (3) Browser Bookmarks, (4) **Cloud Drives** ([Google Drive](https://drive.google.com) / OneDrive remote browser / [Dropbox](https://www.dropbox.com) mock), (5) YouTube & Podcasts, (6) IMAP Email, (7) Discover Similar, (8) Connected Apps pull.
  - **Preview Step (per input row):** Assert **full content** (not truncated to `[:280]`), extraction metadata (`char_count`, `page_count`, `transcription_tier`, `fidelity_warnings` where applicable), Step 2 Multi-Bundle Reader, and Step 3 **Pre-Update Metadata Audit**.
  - **All 6 Step 3 Outputs:** (1) Source Library (disk + `sync_ledger.json`), (2) **[Google NotebookLM](https://notebooklm.google.com)** (mocked JIT picker + push), (3) [Obsidian](https://obsidian.md) Vault / [Logseq](https://logseq.com), (4) **[AnythingLLM](https://anythingllm.com)** (mocked push), (5) Local RAG, (6) **Cloud Storage Backup** (timestamped backup + optional schedule dry-run).
- [ ] **Step 3: Implement per-click Playwright step definitions** exercising every Step 1–3 control touched by `AddSyncWizardView` (`scroll_into_view_if_needed()`, real clicks/typing, `bounding_box()`, modal focus preservation, `Source Preview` >280 chars + `raw_pdf_passthrough`, `.doc` skip card + OneDrive retry, partial export error banner, persisted `sync_ledger.json` and Markdown bundles).
- [ ] **Step 4: Verify:** `uv run pytest -p randomly --count=5 tests/step_defs/e2e/test_cap41_journeys_add.py -m gui_e2e -q --tb=short --no-cov`
- [ ] **Step 5: Commit:** `test(cap41): add 12 ADD journeys plus 8x6 input-preview-output Playwright matrix (41.3a)`

### Task 15b: 41.3b — `LIB` Per-Click Playwright Journeys (6 Journeys)

**Files:**
- Create: `tests/features/e2e/cap41_journeys_lib.feature` *(6 individual `@journey:LIB-*` scenarios)*
- Create: `tests/step_defs/e2e/test_cap41_journeys_lib.py`

- [ ] **Step 1: Author 1:1 `@journey:<ID>` scenarios** for all 6 `LIB` journeys: `LIB-H1`, `LIB-H2`, `LIB-E1`, `LIB-E2`, `LIB-X1`, `LIB-X2`.
- [ ] **Step 2: Implement per-click Playwright step definitions** covering search focus preservation, `on_select` dropdowns, ISO date validation, empty-state `"Go to Add & Sync Sources"` CTA, filter reset, stage-to-wizard, local delete + CAS vacuuming, corrupt ledger warning, and persisted `sync_ledger.json`.
- [ ] **Step 3: Verify:** `uv run pytest -p randomly --count=5 tests/step_defs/e2e/test_cap41_journeys_lib.py -m gui_e2e -q --tb=short --no-cov`
- [ ] **Step 4: Commit:** `test(cap41): add 6 per-click LIB Playwright journeys (41.3b)`

### Task 15c: 41.3c — `CMP` & `MRG` Per-Click Playwright Journeys (9 Journeys)

**Files:**
- Create: `tests/features/e2e/cap41_journeys_cmp_mrg.feature` *(9 individual `@journey:CMP-*` / `@journey:MRG-*` scenarios)*
- Create: `tests/step_defs/e2e/test_cap41_journeys_cmp_mrg.py`

- [ ] **Step 1: Author 1:1 `@journey:<ID>` scenarios** for all 5 `CMP` (`CMP-H1`, `CMP-H2`, `CMP-E1`, `CMP-E2`, `CMP-X1`) and 4 `MRG` (`MRG-H1`, `MRG-E1`, `MRG-E2`, `MRG-X1`) journeys.
- [ ] **Step 2: Implement per-click Playwright step definitions** covering dry-run preview, create-new vs. confirmed in-place replace with timestamped backup, target-switch destructive checkbox resets, unextractable warnings, case-insensitive collision guard, `<2` notebooks block, duplicate-run guard, and disabled Cancel during mutation.
- [ ] **Step 3: Verify:** `uv run pytest -p randomly --count=5 tests/step_defs/e2e/test_cap41_journeys_cmp_mrg.py -m gui_e2e -q --tb=short --no-cov`
- [ ] **Step 4: Commit:** `test(cap41): add 9 per-click CMP and MRG Playwright journeys (41.3c)`

### Task 15d: 40.5c + 41.3d — `SET` & `NAV` Journeys (11 Journeys, `#19`), `R8-04` & Vision Goldfish

**Files:**
- Modify: `tests/e2e/gui/test_gui_full_matrix_e2e.py` *(remove stale `StateDiagnosticsWorkspace` import at lines `29`, `398` — `R8-04`)*
- Create: `tests/features/e2e/cap41_journeys_set_nav.feature` *(11 individual `@journey:SET-*` / `@journey:NAV-*` scenarios)*
- Create: `tests/step_defs/e2e/test_cap41_journeys_set_nav.py`
- Modify: `tests/step_defs/e2e/test_cap40_gui_hardening_and_e2e_parity.py` *(enable Scenario 4)*

- [ ] **Step 1: Remove stale `StateDiagnosticsWorkspace` import** (`R8-04`) and author 1:1 `@journey:<ID>` scenarios for all 7 `SET` (`SET-H1`, `SET-H2`, `SET-H3`, `SET-E1`, `SET-X1`, `SET-X2`, `SET-R1 @issue:19`) and 4 `NAV` (`NAV-H1`, `NAV-E1`, `NAV-E2`, `NAV-X1`) journeys.
- [ ] **Step 2: Implement per-click Playwright step definitions** covering `config.json` persistence, non-destructive reset, health check, 500-entry activity log, malformed `config.json` cold-start recovery, expired auth re-auth banner, journey-aware `Create GitHub Issue`, Windows `UserChoice`/Edge sign-in + cancel (`#19`), all 5 sidebar destinations, responsive `1280x720` / `960x640` / `<600px` resize, Light/Dark theme toggle banner re-sync, and modal `Escape`/stack invariants.
- [ ] **Step 3: Run strict snapshots & Vision Goldfish audit:**
  - `uv run pytest -p randomly --count=5 tests/step_defs/e2e/test_cap40_gui_hardening_and_e2e_parity.py tests/step_defs/e2e/test_cap41_journeys_set_nav.py tests/e2e/gui/test_gui_full_matrix_e2e.py -m gui_e2e -q --tb=short --no-cov`
  - `uv run python scripts/capture_gui_snapshots.py --strict`
  - Dispatch read-only Vision Goldfish audit against `DESIGN.md` (`Operate` mode, `P0`–`P3` rubric). Fail on any `P0`/`P1`; log deferred `P2`/`P3` items to `docs/backlog/tech-debt-register.md`.
- [ ] **Step 4: Commit:** `test(cap40,cap41): fix R8-04, add 11 SET/NAV journeys (#19), and pass Vision Goldfish (40.5c, 41.3d)`

### Task 15e: 41.3e — CLI End-to-End Journeys & 117-Handler Coverage Audit

**Files:**
- Create: `tests/features/e2e/cap41_cli_e2e_journeys.feature`
- Create: `tests/step_defs/e2e/test_cap41_cli_e2e_journeys.py`
- Modify: `scripts/verify_journey_coverage.py` *(add `--check-handlers` mode checking that all event handlers in `src/notebookbridge/gui/views/` are referenced/exercised by tests)*

- [ ] **Step 1: Author CLI E2E Gherkin scenarios** covering:
  - All **11 overlapping GUI–CLI parity journeys** (`ADD-H1`, `ADD-H2`, `ADD-E2`, `LIB-H1`, `LIB-H2`, `CMP-H1`, `CMP-H2`, `MRG-H1`, `MRG-E1`, `SET-H1`, `SET-H2`) asserting persisted `config.json`, `sync_ledger.json`, and compacted Markdown under `PYTHONIOENCODING=cp1252`.
  - **CLI-only journeys** from [USE_CASES_CLI.md](../../USE_CASES_CLI.md): `recommend`, `extract-notebook`, `backup`, `watch --install-schedule` (dry/mocked scheduler), `web-dashboard`, `test-health`, `sync-state`, `library prune`, `library reconcile`, and `bug-report`.
- [ ] **Step 2: Implement `--check-handlers`** in `scripts/verify_journey_coverage.py` auditing the baseline **117 event handlers** (`on_*` / `_on_*`) across `src/notebookbridge/gui/views/` and reporting any untested handler.
- [ ] **Step 3: Verify:**
  - `PYTHONIOENCODING=cp1252 uv run pytest -p randomly --count=5 tests/step_defs/e2e/test_cap41_cli_e2e_journeys.py -q --tb=short --no-cov`
  - `PYTHONIOENCODING=cp1252 uv run python scripts/verify_journey_coverage.py --check-handlers`
- [ ] **Step 4: Commit:** `test(cap41): add CLI E2E journeys and 117-handler coverage audit (41.3e)`

### Task 16: 41.4 + 41.5 — Invariant Fuzzing, Journey-Aware Bug Context & CI Evidence Gates

**Files:**
- Modify: `src/notebookbridge/cli/bug_reporter.py` *(add `JourneyContext(workflow, screen_step, last_action, browser_runtime_redacted)`)*
- Modify: `tests/features/e2e/gui_state_machine_invariants.feature` *(fold `ADD-R1`, `ADD-R2`, `SET-R1` triggers)*
- Create: `tests/step_defs/e2e/test_cap41_tier2_fuzzing_and_issue_context.py`
- Modify: `.github/workflows/ci.yml` *(upload `trace.zip`, screenshot, console log, stderr on `@pytest.mark.gui_e2e` failure; path-filtered `capture_gui_snapshots.py --strict` job; `PYTHONIOENCODING=cp1252` smoke checks)*
- Create: `tests/step_defs/packaging_ci/test_cap41_ci_evidence_and_snapshot_gate.py`

- [ ] **Step 1: Write failing `pytest-bdd` step definitions** for `cap41_tier2_fuzzing_and_issue_context.feature` and `cap41_ci_evidence_and_snapshot_gate.feature`.
- [ ] **Step 2: Run tests to verify failure.**
- [ ] **Step 3: Implement** `JourneyContext`, invariant fuzzing triggers, and `.github/workflows/ci.yml` artifact/snapshot/encoding gates.
- [ ] **Step 4: Verify:**
  - `uv run pytest -p randomly --count=5 tests/step_defs/e2e/test_cap41_tier2_fuzzing_and_issue_context.py tests/step_defs/packaging_ci/test_cap41_ci_evidence_and_snapshot_gate.py -q --tb=short --no-cov`
  - `uv run ty check src && uv run ruff check src/notebookbridge/cli/bug_reporter.py`
- [ ] **Step 5: Commit:** `feat(cap41): fold regressions into invariant fuzzer, add JourneyContext, and CI evidence gates (41.4, 41.5)`

---

## Wave 6: Final Verification Gate & OS Parity Disclosure

- [ ] Run `uv run python scripts/audit_ux_patterns.py` *(Expected: exit `0`, 0 violations)*
- [ ] Run `PYTHONIOENCODING=cp1252 uv run python scripts/verify_journey_coverage.py --check-handlers` *(Expected: exit `0`, ASCII-only, all 38 catalog journeys mapped 1:1 & 117 view handlers audited)*
- [ ] Run `uv run python scripts/verify_docs_integrity.py` *(Expected: exit `0`)*
- [ ] Run `uv run pytest tests/e2e/gui/test_gui_cold_start_and_faults_e2e.py -q --tb=short` *(confirms pre-existing CI baseline failure is cleared)*
- [ ] Run `./scripts/validate_all.sh` *(full lint, format, `ty`, pytest, security gate, docs, [Mermaid](https://mermaid.js.org), mock release probe)*
- [ ] Refresh AST knowledge graph: `graphify update .`
- [ ] Update `docs/adr/0009-wsjf-feature-prioritization-matrix.md` and `docs/backlog/tech-debt-register.md` statuses, and disclose local Linux vs. CI `windows-latest` / `macos-latest` OS parity before pushing (`ci-verify-and-repair`).

## Risks & Mitigations

| Risk | Impact | Mitigation |
| :--- | :---: | :--- |
| **`add_sync_wizard.py` (~4,375 LOC) merge/edit churn across Tasks 11, 13, 14** | High | Strictly serialized across Waves 3 -> 4 (`gui` subagent), using `graphify outline` + bounded `<= 250`-line reads; no parallel writes to `gui/views/`. |
| **Flet `1.1.4` API `TypeError` on `semantics_label`, `padding`, `max_width`** | High | Task 9 centralizes `with_semantics()` and verifies every control constructor against `flet-mcp` (`get_api`) before Waves 3–4 begin. |
| **Extraction fidelity regression on legacy fixtures** | High | Task 12 builds deterministic golden fidelity corpora (`tests/fixtures/fidelity/`) proving zero silent loss and byte-for-byte GUI–CLI parity before Wave 5. |
| **Local Linux vs. Windows `UserChoice` / OneDrive / `cp1252` parity** | Medium | Injectable registry readers (`prog_id_reader`), `PYTHONIOENCODING=cp1252` enforced in Tasks 4 & 16, and explicit disclosure before pushing to `windows-latest` / `macos-latest` CI. |
| **Test flakiness from background threads or Playwright timing** | Medium | Injectable clocks/waiters in `DynamicWebScraper` (Task 3), cooperative `cancel_event` in hydration (Task 1), and mandatory `-p randomly --count=5` on every touched test. |

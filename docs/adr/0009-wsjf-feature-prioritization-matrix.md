# ADR 9: Dependency-First WSJF Capability & Feature Prioritization Matrix

## Table of Contents

- [Context, Taxonomy & WSJF Formula](#context-taxonomy--wsjf-formula)
- [Active Capabilities Queue](#active-capabilities-queue)
- [Status](#status)

## Context, Taxonomy & WSJF Formula
Prioritized by **Prerequisite Dependency Capabilities** then **WSJF** ($\text{CoD} / \text{Job Size}$; Gemini token cost = **$0.00**), structured as **Capability** -> **Feature** -> **User Story**. Capabilities `0`–`39` (`v1.0.0`–`v3.11.0` / `feat/cap39-impl`) are archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md). See [ADR 17](0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md) and [GLOSSARY.md](../../GLOSSARY.md).

## Active Capabilities Queue

### Capability 40: Windows App, Ingestion Fidelity & GUI Hardening (Planned)
*Depends on Cap 39. UX contract locked in [2026-12-20-cap40-ux-contract.md](../superpowers/specs/2026-12-20-cap40-ux-contract.md) (`UX APPROVED`).*
- **Capability AC:** *Desktop users open [NotebookBridge](../../README.md) with zero [Flet](https://flet.dev) `1.1.4` API errors, inspect full extracted content with low-yield PDF raw-upload guidance, recover cleanly from legacy `.doc` and OneDrive placeholders off-thread, sign in via their real default system browser, experience WCAG AA Light/Dark parity and zero static UX AST violations, and verify every finding via Gherkin BDD + [Playwright](https://playwright.dev) E2E gates.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **40.2** Full Source Content & Low-Yield PDF Guard | Preserve full `"content"` separately from `[:280]` preview + low-yield PDF warning & raw-PDF toggle (`#18`) | [cap40_pdf_preview_and_low_yield_guard.feature](../../tests/features/sources_discovery/cap40_pdf_preview_and_low_yield_guard.feature) | 10 | 2 | **5.00** | Planned |
| 2 | **40.1** `.doc` Magic-Byte Routing & OneDrive Hydration | OLE2 magic-byte routing + cancellable off-thread OneDrive hydration (`#16`, `NF-01`) | [cap40_doc_and_onedrive_hydration.feature](../../tests/features/sources_discovery/cap40_doc_and_onedrive_hydration.feature) | 9 | 2 | **4.50** | Planned |
| 3 | **40.4** Flet `1.1.4` API, Services & AST Gate Zero | Replace removed Flet APIs, `ft.Semantics`, clear all 10 `audit_ux_patterns.py` violations, harden `config.json` & modal stack | [cap40_flet_api_and_service_boundaries.feature](../../tests/features/core_domain/cap40_flet_api_and_service_boundaries.feature) | 10 | 3 | **3.33** | Planned |
| 4 | **40.3** Windows `UserChoice` Browser & Non-Automated Auth | Detect Windows `UserChoice` `ProgId`, `preferred_browser`, strip Linux sandbox flags, real subprocess sign-in (`#19`) | [cap40_browser_runtime_selection.feature](../../tests/features/security_resilience/cap40_browser_runtime_selection.feature) | 9 | 3 | **3.00** | Planned |
| 5 | **40.5** All-View Hardening, Dark Mode & Live E2E Parity | Migrate ~65+ light tokens to `SemanticPalette`, cross-notebook resets, fix `R8-04`, strict snapshots & Vision Goldfish | [cap40_gui_hardening_and_e2e_parity.feature](../../tests/features/e2e/cap40_gui_hardening_and_e2e_parity.feature) | 10 | 4 | **2.50** | Planned |

#### Gherkin Traceability Matrix
- **Feature 40.1:** [cap40_doc_and_onedrive_hydration.feature](../../tests/features/sources_discovery/cap40_doc_and_onedrive_hydration.feature)
  - `Scenario: Route legacy OLE2 .doc files away from python-docx by magic bytes`
  - `Scenario: Distinguish empty and truncated .docx streams from legacy .doc files`
  - `Scenario: Hydrate OneDrive cloud-only placeholders off the UI thread with bounded cancellation`
- **Feature 40.2:** [cap40_pdf_preview_and_low_yield_guard.feature](../../tests/features/sources_discovery/cap40_pdf_preview_and_low_yield_guard.feature)
  - `Scenario: Preserve full extracted content separately from 280-character content_preview across all producers`
  - `Scenario: Filter collect_documents against selected and removed candidate IDs`
  - `Scenario: Trigger per-page OCR fallback and offer raw-PDF passthrough for low-yield PDFs`
  - `Scenario: Validate cloud storage URLs and mark queued items as unresolved remote refs`
- **Feature 40.3:** [cap40_browser_runtime_selection.feature](../../tests/features/security_resilience/cap40_browser_runtime_selection.feature)
  - `Scenario: Detect Windows UserChoice default HTTPS browser with preferred_browser override`
  - `Scenario: Strip Linux-only sandbox launch flags on Windows and macOS`
  - `Scenario: Launch non-automated system browser subprocess with single-flight guard and clean cleanup`
  - `Scenario: Validate destination preferences and label AnythingLLM API keys accurately`
- **Feature 40.4:** [cap40_flet_api_and_service_boundaries.feature](../../tests/features/core_domain/cap40_flet_api_and_service_boundaries.feature)
  - `Scenario: Clear all static UX AST violations across src/notebookbridge/gui/`
  - `Scenario: Use Flet 1.1.4 compliant Semantics, Container padding, Dialog sizing, Clipboard, UrlLauncher, and SnackBar APIs`
  - `Scenario: Harden cold-start config loading, ordered modal stack, status clamping, Help HTML escaping, and update batching`
  - `Scenario: Enforce worker-thread UI isolation, atomic cloud backup, safe gh reporting, and reveal path guards`
- **Feature 40.5:** [cap40_gui_hardening_and_e2e_parity.feature](../../tests/features/e2e/cap40_gui_hardening_and_e2e_parity.feature)
  - `Scenario: Enforce cross-notebook destructive checkbox resets and case-insensitive Merge/Create guards`
  - `Scenario: Migrate hardcoded light-mode colors to SemanticPalette and re-sync banners on theme toggle`
  - `Scenario: Harden Add & Sync Wizard, Source Library, Settings, and Diagnostics interactions`
  - `Scenario: Pass stale E2E import fix, strict snapshots, Vision Goldfish rubric, and Tier 1 persistence assertions`

### Capability 41: Exhaustive Journey Verification, Fault Corpus & CI Evidence Gates (Planned)
*Depends on Cap 40. Catalog in [USER_JOURNEYS_GUI.md](../USER_JOURNEYS_GUI.md); spec in [2026-12-20-cap41-exhaustive-journey-verification-design.md](../superpowers/specs/2026-12-20-cap41-exhaustive-journey-verification-design.md).*
- **Capability AC:** *Every GUI Primary Workflow is enumerated under `<WORKFLOW>-<CLASS><N>`, mapped 1:1 to offline `@journey:*` tests enforced by `scripts/verify_journey_coverage.py` (`cp1252`), backed by shared fault fixtures and GUI-CLI parity assertions, reinforced with stateful fuzzing and journey-aware bug reports, and gated in [GitHub Actions](https://github.com/features/actions) with failure evidence bundles and path-filtered strict snapshots.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **41.1** Canonical Catalog & Coverage Gate | `USER_JOURNEYS_GUI.md`, Glossary-aligned `USE_CASE_TRACEABILITY.md`, `verify_journey_coverage.py` (`cp1252`) | [cap41_journey_coverage_gate.feature](../../tests/features/core_domain/cap41_journey_coverage_gate.feature) | 10 | 2 | **5.00** | Planned |
| 2 | **41.2** Fault Fixture Library & Parity Corpus | Deterministic bad-input/fault stubs + GUI-CLI identical persisted-output assertions | [cap41_fault_fixtures_and_parity_corpus.feature](../../tests/features/sources_discovery/cap41_fault_fixtures_and_parity_corpus.feature) | 9 | 2 | **4.50** | Planned |
| 3 | **41.3** Tier 1 `@journey:*` & Regression Backfill | 5-dimension offline Tier 1 click-through across all workflows; backfill `#16`, `#18`, `#19` | [cap41_tier1_gui_journeys_and_regressions.feature](../../tests/features/e2e/cap41_tier1_gui_journeys_and_regressions.feature) | 10 | 3 | **3.33** | Planned |
| 4 | **41.4** Tier 2 Matrix, Fuzzing & Issue Context | Fold all `R` triggers into invariant fuzzing + journey-aware `Create GitHub Issue` body | [cap41_tier2_fuzzing_and_issue_context.feature](../../tests/features/e2e/cap41_tier2_fuzzing_and_issue_context.feature) | 8 | 3 | **2.67** | Planned |
| 5 | **41.5** CI Evidence, Snapshots & `cp1252` Gate | Upload `trace.zip`/logs on failure, path-filtered strict snapshots, `cp1252` smoke checks | [cap41_ci_evidence_and_snapshot_gate.feature](../../tests/features/packaging_ci/cap41_ci_evidence_and_snapshot_gate.feature) | 8 | 3 | **2.67** | Planned |

#### Gherkin Traceability Matrix
- **Feature 41.1:** [cap41_journey_coverage_gate.feature](../../tests/features/core_domain/cap41_journey_coverage_gate.feature)
  - `Scenario: Validate canonical journey IDs and 1:1 @journey tag bindings under cp1252`
  - `Scenario: Reject missing, duplicate, malformed, or orphaned journey IDs`
  - `Scenario: Align USE_CASE_TRACEABILITY.md to Glossary Primary Workflow names`
- **Feature 41.2:** [cap41_fault_fixtures_and_parity_corpus.feature](../../tests/features/sources_discovery/cap41_fault_fixtures_and_parity_corpus.feature)
  - `Scenario: Build deterministic fault fixtures for corrupted, empty, non-UTF8, and low-yield inputs`
  - `Scenario: Verify identical persisted state between CLI and GUI parity corpus journeys`
- **Feature 41.3:** [cap41_tier1_gui_journeys_and_regressions.feature](../../tests/features/e2e/cap41_tier1_gui_journeys_and_regressions.feature)
  - `Scenario: Execute Tier 1 happy, edge, and exception journeys with persisted-state assertions`
  - `Scenario: Backfill Issue 16 regression for legacy .doc routing and OneDrive placeholder hydration`
  - `Scenario: Backfill Issue 18 regression for full Source Preview and low-yield PDF toggle`
  - `Scenario: Backfill Issue 19 regression for Windows Edge browser selection and non-automated sign-in`
- **Feature 41.4:** [cap41_tier2_fuzzing_and_issue_context.feature](../../tests/features/e2e/cap41_tier2_fuzzing_and_issue_context.feature)
  - `Scenario: Fold every R regression trigger into the stateful GUI invariant fuzzer`
  - `Scenario: Attach redacted journey context to Create GitHub Issue reports`
- **Feature 41.5:** [cap41_ci_evidence_and_snapshot_gate.feature](../../tests/features/packaging_ci/cap41_ci_evidence_and_snapshot_gate.feature)
  - `Scenario: Upload Playwright evidence bundles on @pytest.mark.gui_e2e failure in CI`
  - `Scenario: Run path-filtered strict GUI snapshot verification on GUI changes`
  - `Scenario: Enforce PYTHONIOENCODING=cp1252 on coverage gate and CLI smoke journeys`

## Status
Capabilities `0`–`39` **Completed / Implemented** (`v1.0.0`–`v3.11.0` / `feat/cap39-impl`, archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md)). Capabilities `40`–`41` **Planned** (Stage C Docs-Only Review).

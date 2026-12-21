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

## Status
Capabilities `0`–`39` **Completed / Implemented** (`v1.0.0`–`v3.11.0` / `feat/cap39-impl`, archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md)). Capability `40` **Planned** (Stage C Docs-Only Review pending).

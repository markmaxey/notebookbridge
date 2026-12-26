# ADR 9: Dependency-First WSJF Capability & Feature Prioritization Matrix

## Table of Contents

- [Context, Taxonomy & WSJF Formula](#context-taxonomy--wsjf-formula)
- [Active Capabilities Queue](#active-capabilities-queue)
- [Status](#status)

## Context, Taxonomy & WSJF Formula
Prioritized by **Prerequisite Dependency Capabilities** then **WSJF** ($\text{CoD} / \text{Job Size}$; Gemini token cost = **$0.00**), structured as **Capability** -> **Feature** -> **User Story**. Capabilities `0`–`44` are archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md). See [ADR 17](0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md) and [GLOSSARY.md](../../GLOSSARY.md).

## Active Capabilities Queue

Capabilities `43` and `44` have been marked **Implemented** and archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md). Capability `46` is active (`Planned`, Stage C Docs-Only Review on `docs/add-sync-library-inspector-review`).

### Capability 45: Code Signing & Notarization (Deferred — Blocked on Cert)
*Tracks `TD-039` and GitHub Issue [#36](https://github.com/markmaxey/notebookbridge/issues/36). Deferred until Windows Authenticode (e.g., SignPath.io Foundation / EV-OV) and Apple Developer ID certificates are acquired.*
- **Capability AC:** *When code-signing certificates are provisioned, Windows and macOS release executables are digitally signed, notarized (`notarytool` + `stapler`), and verified (`signtool verify /pa`) with unsigned-binary install notices removed from user docs.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| - | **45.1** Windows Authenticode & macOS Notarization | Sign & verify release artifacts when cert secrets exist; remove unsigned-app warnings from docs once shipped | *(Deferred — see #36)* | 6 | 2 | **3.00** | Deferred (Blocked on Cert) |

### Capability 46: Add & Sync Redesign — Mixed File/Folder Browser, Browse Local Library & Bundle Inspector (Planned)
*Cap 45 is reserved by Wave 0 for deferred Authenticode/Apple signing. Specs in [46.1](../superpowers/specs/2026-12-26-cap46-1-mixed-file-folder-browser-design.md), [46.2](../superpowers/specs/2026-12-26-cap46-2-browse-local-library-resync-design.md), and [46.3](../superpowers/specs/2026-12-26-cap46-3-two-column-bundle-inspector-design.md). Includes 12/19 UX & Recovery E2E Guardrails (Vision Goldfish checks, zero CLI hints in GUI, auth -> auto-resume / unreadable file -> inline banner recovery).*
- **Capability AC:** *Desktop users pick mixed files and folders across directories with async `500+`-capped counts and plain-English per-file skip reasons, switch cleanly between `Add New Sources` and `Browse Local Library` re-sync mode with metadata filter chips, and inspect newly built or library bundles inside a shared two-column master-detail `BundleInspector` with zero CLI hints.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **46.2** Browse Local Library Re-Sync Mode & Metadata Filter Chips (Q4, 12/15, 12/16) | Mode switcher preserving staged items; original/processed date, origin, location & type chips; empty states; direct re-sync & graphical auth recovery | [cap46_browse_local_library_resync.feature](../../tests/features/setup_presets/cap46_browse_local_library_resync.feature) | 9 | 2 | **4.50** | Planned |
| 2 | **46.3** Graphical Two-Column Master-Detail Bundle Inspector (Q5, Q9, 12/20) | Decoupled click-to-inspect; plain-English Details cards + collapsed Technical details; `ft.Markdown` File Content tab; Expand/Collapse overlay; shared reuse | [cap46_two_column_bundle_inspector.feature](../../tests/features/e2e/cap46_two_column_bundle_inspector.feature) | 10 | 3 | **3.33** | Planned |
| 3 | **46.1** Custom In-App Mixed Files & Folders Browser & Per-File Skip Reasons (Q2, Q8, `#16`) | Cross-nav mixed multi-select; shortcuts/drive switcher/path bar; filter & hidden toggle; async `500+` badge; Include subfolders & preview; Screen 1 amber skip banner | [cap46_mixed_file_folder_browser.feature](../../tests/features/sources_discovery/cap46_mixed_file_folder_browser.feature) | 9 | 3 | **3.00** | Planned |

#### Gherkin Traceability Matrix
- **46.1** ([cap46_mixed_file_folder_browser.feature](../../tests/features/sources_discovery/cap46_mixed_file_folder_browser.feature)): `Multi-select mixed files and folders across navigation preserving selection`; `Navigate via quick shortcuts, drive switcher, and editable path bar`; `Filter entries by filename and toggle Show hidden files`; `Compute asynchronous recursive folder count badge with 500+ cap and two-tier summary`; `Toggle Include subfolders and expand Preview included files list`; `Surface plain-English per-file skip reasons in Screen 1 expandable amber warning banner without CLI hints`; `Handle unreadable folders, broken symlinks, and missing typed paths gracefully`.
- **46.2** ([cap46_browse_local_library_resync.feature](../../tests/features/setup_presets/cap46_browse_local_library_resync.feature)): `Switch between Add New Sources and Browse Local Library modes without losing staged import items`; `Filter previously imported bundles by original date range and processed date range chips`; `Filter previously imported bundles by source origin location and content type chips`; `Clear active filter chips and handle empty library vs zero-match empty states`; `Select previously imported bundles and re-sync directly to a new destination without re-importing`; `Recover graphically when NotebookLM authentication expires during re-sync with zero CLI hints`.
- **46.3** ([cap46_two_column_bundle_inspector.feature](../../tests/features/e2e/cap46_two_column_bundle_inspector.feature)): `Clicking a bundle card or itemized file updates Details and File Content tabs without toggling checkboxes`; `Details tab displays plain-English cards, reading time, tag chips, source icon, synced-to pills, and collapsed Technical details`; `File Content tab renders rich formatted document via ft.Markdown with tucked-away plain-text toggle`; `Expand button opens full-screen inspector for smaller windows and Collapse preserves selection state`; `Reuse identical Bundle Inspector component in both newly built bundle preview and Browse Local Library re-sync mode`; `Inspector displays low-yield or unreadable warnings in plain English with zero CLI hints and zero layout overflow`.

## Status
Capabilities `0`–`44` **Completed / Implemented** (`0`–`42`: `v1.0.0`–`v3.12.1`; `43`–`44`: implemented on `feat/cap43-44`; all archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md)). Capability `45` **Deferred** (blocked on external code-signing certificates; [#36](https://github.com/markmaxey/notebookbridge/issues/36)). Capability `46` **Planned** (Stage C Docs-Only Review on `docs/add-sync-library-inspector-review`).

<!-- Retained superseded Feature 41.3 stub tracked here because scripts/verify_docs_integrity.py only parses Planned rows from this file. -->
| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| - | **41.3** Tier 1 `@journey:*` & Regression Backfill (Archived) | Superseded umbrella stub retained for traceability; actual journeys live in `41.3a`–`41.3e` ([completed-capabilities.md](../archive/wsjf/completed-capabilities.md)) | [cap41_tier1_gui_journeys_and_regressions.feature](../../tests/features/e2e/cap41_tier1_gui_journeys_and_regressions.feature) | 10 | 3 | **3.33** | Planned (superseded by `41.3a`–`41.3e`) |

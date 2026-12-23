# ADR 9: Dependency-First WSJF Capability & Feature Prioritization Matrix

## Table of Contents

- [Context, Taxonomy & WSJF Formula](#context-taxonomy--wsjf-formula)
- [Active Capabilities Queue](#active-capabilities-queue)
- [Status](#status)

## Context, Taxonomy & WSJF Formula
Prioritized by **Prerequisite Dependency Capabilities** then **WSJF** ($\text{CoD} / \text{Job Size}$; Gemini token cost = **$0.00**), structured as **Capability** -> **Feature** -> **User Story**. Capabilities `0`–`42` (`v1.0.0`–`v3.12.1`) are archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md). See [ADR 17](0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md) and [GLOSSARY.md](../../GLOSSARY.md).

## Active Capabilities Queue

### Capability 43: Desktop File Explorer & Persisted Two-Tier Scan Cache (Planned)
*Depends on Cap 42 and PR #29 (`fix/gui-audit-and-export-ux` — extends `tests/fixtures/messy_corpus/`, builds on `v{__version__}` footer, unified `Browse...` menu, and silent metadata auto-fix). Spec in [2026-12-23-cap43-desktop-file-explorer-and-scan-cache-design.md](../superpowers/specs/2026-12-23-cap43-desktop-file-explorer-and-scan-cache-design.md).*
- **Capability AC:** *Desktop users browse large local corpora in a Master-Detail Split Pane [Flet](https://flet.dev) `1.1.4` Explorer backed by an atomic persisted two-tier scan cache (`mtime_ns + size` fast-path + SHA-256 verification), inspect full extracted content and metadata without toggling selection checkboxes, and recover cleanly from same-timestamp overwrites, corrupt caches, and missing symlinks.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **43.1** Persisted Two-Tier Scan Cache | Atomic normalized-path cache `(mtime_ns, size, sha256, metadata, schema_version)`; `force_rescan=True` bypass; corrupt/schema-mismatch fallback; extends `messy_corpus/` | [cap43_two_tier_scan_cache.feature](../../tests/features/sources_discovery/cap43_two_tier_scan_cache.feature) | 9 | 2 | **4.50** | Planned |
| 2 | **43.2** Desktop File Explorer (Master-Detail Split Pane) | Scrollable left file list with checkboxes decoupled from click-to-preview; `Force Rescan` action; tabbed **Content** / **Metadata** inspector; [Playwright](https://playwright.dev) E2E via stable selectors | [cap43_desktop_file_explorer.feature](../../tests/features/e2e/cap43_desktop_file_explorer.feature) | 9 | 3 | **3.00** | Planned |

#### Gherkin Traceability Matrix
- **43.1** ([cap43_two_tier_scan_cache.feature](../../tests/features/sources_discovery/cap43_two_tier_scan_cache.feature)): `Reuse persisted scan cache entry when mtime_ns and size are unchanged`; `Recompute SHA-256 and metadata when force_rescan bypasses same-timestamp overwrite`; `Degrade cleanly to fresh scan on corrupt JSON or mismatched cache schema version`; `Prune deleted files and handle missing symlinks and Unicode filenames safely`; `Persist scan cache atomically across restarts without leaving partial temp files`.
- **43.2** ([cap43_desktop_file_explorer.feature](../../tests/features/e2e/cap43_desktop_file_explorer.feature)): `Clicking a file row updates Content and Metadata tabs without toggling selection checkbox`; `Toggling selection checkboxes preserves scroll position and active preview inspector`; `Force Rescan refreshes cache status and updates Metadata SHA-256 via UI action`; `Display low-yield PDF warning and full extracted content in the Content inspector tab`.

### Capability 44: Windows Signed MSI, Daily Update Checker, macOS Notarization & CI Parity (Planned)
*Depends on Cap 42 and `fix/ci-stability-and-nav-x1`. Spec in [2026-12-23-cap44-windows-msi-signing-updater-and-ci-design.md](../superpowers/specs/2026-12-23-cap44-windows-msi-signing-updater-and-ci-design.md).*
- **Capability AC:** *Windows users install and upgrade [NotebookBridge](../../README.md) via a per-user WiX `.msi` with `MajorUpgrade` signed via SignPath.io Foundation and verified by `signtool verify /pa`, receive daily SHA-256-verified GitHub Releases update checks (`msiexec /passive` after checksum verification), and ship reliably on [GitHub Actions](https://github.com/features/actions) with `macos-15-intel` primary builds, isolated best-effort `arm64`, optional `notarytool` + `stapler`, and workflow parity tests.*

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **44.3** macOS `notarytool`, Runner Parity & Windows Teardown | Primary `macos-15-intel`, isolated best-effort `macos-latest` (`arm64`), `concurrency` group, optional `notarytool` + `stapler`, YAML parity BDD tests, Windows `taskkill /T /F /PID` E2E teardown | [cap44_macos_notary_and_runner_parity.feature](../../tests/features/packaging_ci/cap44_macos_notary_and_runner_parity.feature) | 9 | 2 | **4.50** | Planned |
| 2 | **44.1** Compiled Windows `.msi` + SignPath.io & `signtool` | Per-user WiX `.msi` (`MajorUpgrade`, shortcuts), SignPath.io target, `signtool verify /pa` gate, packaging-only lifecycle test | [cap44_windows_msi_and_signing.feature](../../tests/features/packaging_ci/cap44_windows_msi_and_signing.feature) | 10 | 3 | **3.33** | Planned |
| 3 | **44.2** Daily GitHub Releases Update Checker | Injected clock/HTTP daily check, semver compare, SHA-256 verification before `msiexec /i <path> /passive` upgrade | [cap44_daily_update_checker.feature](../../tests/features/packaging_ci/cap44_daily_update_checker.feature) | 8 | 3 | **2.67** | Planned |

#### Gherkin Traceability Matrix
- **44.1** ([cap44_windows_msi_and_signing.feature](../../tests/features/packaging_ci/cap44_windows_msi_and_signing.feature)): `Generate per-user WiX .wxs manifest with MajorUpgrade and shortcuts`; `Enforce signtool verify /pa gate when signing secrets are configured`; `Skip Authenticode signing gracefully when signing secrets are absent`; `Verify .msi install, upgrade, and uninstall lifecycle in packaging CI`.
- **44.2** ([cap44_daily_update_checker.feature](../../tests/features/packaging_ci/cap44_daily_update_checker.feature)): `Detect newer semver release once per day using injected clock and HTTP client`; `Ignore equal or downgrade releases and handle offline or 403 rate-limited responses`; `Reject downloaded installer when SHA-256 checksum mismatches or file is truncated`; `Construct Windows msiexec /passive upgrade command only after SHA-256 verification`.
- **44.3** ([cap44_macos_notary_and_runner_parity.feature](../../tests/features/packaging_ci/cap44_macos_notary_and_runner_parity.feature)): `Promote macos-15-intel as primary runner and isolate arm64 macos-latest best-effort job`; `Skip macOS notarytool submission gracefully when Apple credentials are absent`; `Run notarytool submit and stapler staple strictly when release credentials exist`; `Enforce concurrency group and artifact verification invariants across macOS workflows`; `Terminate Windows E2E subprocess tree via taskkill during teardown`.

## Status
Capabilities `0`–`42` **Completed / Implemented** (`v1.0.0`–`v3.12.1`, archived in [docs/archive/wsjf/completed-capabilities.md](../archive/wsjf/completed-capabilities.md)). Capabilities `43`–`44` **Planned** (Stage C Docs-Only Review on `docs/cap43-44-review`; hold PR until PR #29 and `fix/ci-stability-and-nav-x1` merge to `master`).

<!-- Retained superseded Feature 41.3 stub tracked here because scripts/verify_docs_integrity.py only parses Planned rows from this file. -->
| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| - | **41.3** Tier 1 `@journey:*` & Regression Backfill (Archived) | Superseded umbrella stub retained for traceability; actual journeys live in `41.3a`–`41.3e` ([completed-capabilities.md](../archive/wsjf/completed-capabilities.md)) | [cap41_tier1_gui_journeys_and_regressions.feature](../../tests/features/e2e/cap41_tier1_gui_journeys_and_regressions.feature) | 10 | 3 | **3.33** | Planned (superseded by `41.3a`–`41.3e`) |

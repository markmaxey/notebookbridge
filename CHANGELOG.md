# Changelog

All notable changes to **NotebookBridge** will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## Table of Contents

- [[3.16.3] - 2026-12-31](#3163---2026-12-31)
- [[3.16.2] - 2026-12-31](#3162---2026-12-31)
- [[3.16.1] - 2026-12-28](#3161---2026-12-28)
- [[3.16.0] - 2026-12-28](#3160---2026-12-28)
- [[3.15.0] - 2026-12-27](#3150---2026-12-27)
- [[3.14.3] - 2026-12-27](#3143---2026-12-27)
- [[3.14.2] - 2026-12-27](#3142---2026-12-27)
- [[3.14.1] - 2026-12-26](#3141---2026-12-26)
- [[3.14.0] - 2026-12-26](#3140---2026-12-26)
- [[3.13.0] - 2026-12-23](#3130---2026-12-23)
- [[3.12.1] - 2026-12-23](#3121---2026-12-23)
- [[3.12.0] - 2026-12-22](#3120---2026-12-22)
- [[3.11.0] - 2026-12-19](#3110---2026-12-19)
- [[3.10.0] - 2026-12-18](#3100---2026-12-18)
- [[3.9.0] - 2026-12-17](#390---2026-12-17)
- [[3.8.0] - 2026-12-16](#380---2026-12-16)
- [[3.7.1] - 2026-12-15](#371---2026-12-15)
- [[3.7.0] - 2026-12-15](#370---2026-12-15)
- [[3.6.0] - 2026-12-14](#360---2026-12-14)
- [[3.5.0] - 2026-12-14](#350---2026-12-14)
- [[3.4.1] - 2026-12-14](#341---2026-12-14)
- [[3.4.0] - 2026-12-13](#340---2026-12-13)
- [[3.3.0] - 2026-12-13](#330---2026-12-13)
- [[3.2.0] - 2026-12-12](#320---2026-12-12)
- [[3.1.0] - 2026-12-12](#310---2026-12-12)
- [[3.0.0] - 2026-12-12](#300---2026-12-12)
- [[2.9.0] - 2026-12-11](#290---2026-12-11)
- [[2.8.0] - 2026-12-11](#280---2026-12-11)
- [[2.7.0] - 2026-12-11](#270---2026-12-11)
- [[2.6.0] - 2026-12-11](#260---2026-12-11)
- [[2.5.0] - 2026-12-11](#250---2026-12-11)
- [[2.4.0] - 2026-12-11](#240---2026-12-11)
- [[2.3.0] - 2026-12-10](#230---2026-12-10)
- [[2.2.0] - 2026-12-10](#220---2026-12-10)
- [[2.1.0] - 2026-12-10](#210---2026-12-10)
- [[2.0.0] - 2026-12-10](#200---2026-12-10)
- [[1.4.0] - 2026-12-10](#140---2026-12-10)
- [[1.3.0] - 2026-12-10](#130---2026-12-10)
- [[1.2.0] - 2026-12-10](#120---2026-12-10)
- [[1.1.0] - 2026-12-10](#110---2026-12-10)
- [[1.0.0] - 2026-12-09](#100---2026-12-09)

---

## [3.16.3] - 2026-12-31

### Fixed
- **Darwin CI Smoke-Check Budget & LLOC Telemetry Sync (PR #99, Refs #96):** Aligned the macOS (`darwin`) CI smoke-check budget in fast-installer/system-browser auth BDD tests and synchronized `docs/architecture/6_Development_View.md` Test Suites LLOC (`66,056`).

## [3.16.2] - 2026-12-31

### Fixed
- **Diagnostics GitHub Issue Prefill & Empty Log Guard (PR #95, Refs #84):** Prefill scrubbed diagnostic reports directly in the GitHub issue URL and handle empty diagnostic log files without failing.
- **Unsupported Media & File-Picker Filtering (PR #95, Refs #85):** Filter unsupported extensions (including `.m4a` and legacy `.doc`) in the OS file picker and skip them cleanly without surfacing a red error banner.
- **NotebookLM Auth Profile & Selector Drift Hardening (PR #95, Refs #86):** Harden `list_notebooks` selectors against upstream DOM drift, clarify drift warning messages, and isolate `LOCALAPPDATA` / `XDG_DATA_HOME` in auth tests for Windows CI parity.
- **Wizard & Bundle Inspector UX Fixes (PR #95, Refs #87, #88, #89, #90, #92, #94):** Resolve original filenames, progress reporting, and metrics in the bundle inspector; collapse scanned-PDF warnings and auto-default raw passthrough; and align Step 3 collapsible audit card behavior.

### Changed
- **SDLC Defect Retrospectives & Guardrails (PR #97, Refs #93):** Codified the Attachment-First rule, batch PR traceability, PR #95 defect escape tags, and GUI contract follow-up guardrails in `docs/quality/defect-retrospectives.md`.

## [3.16.1] - 2026-12-28

### Fixed
- **Screen 1 `Skipped files` Banner Fallback & Retry Button Gating (PR #79, Refs #16):** Hide **Retry OneDrive downloads** in `AddSyncWizardView._sync_onedrive_placeholder_banner` when zero cloud placeholders are present (keeping it shown and disabled only while hydrating retryable placeholders), and map legacy `.doc` files to the `unsupported_extension` fallback reason when `_skipped_reasons` is empty.
- **UI-Thread Blocking & Hostile-FS Filtering (PR #82):** Dispatch `_on_execute_export_clicked`, `_on_notebooklm_jit_signin_success`, and `_load_folder` in `src/notebookbridge/gui/views/add_sync_wizard.py` off the UI thread via `coordinator.run_background_task(...)`, and skip `__MACOSX` and `._*` AppleDouble files in `_collect_local_files` (`src/notebookbridge/gui/views/universal_app.py`).

### Changed
- **Automated AST/CI Prevention Gates & Shared Error Classifier (PR #82):** Extended `scripts/audit_ux_patterns.py` with transitive UI-thread blocking, write-only control-binding, nested-scroll right-clearance, and bare `page.keyboard.type(` AST gates; added shared `src/notebookbridge/gui/error_classification.py`, default-constructor/missing-binary and hostile-FS BDD smoke tests, advisory PR LLOC telemetry + release-tag version preflight checks, `.pre-commit-config.yaml` hooks, `docs/ACCEPTANCE_TESTING.md` pre-release Windows `--onedir` smoke checklist, and updated `ux-grill` / defect retrospective docs.

## [3.16.0] - 2026-12-28

### Added
- **Step 2 Graphical Two-Column `BundleInspector` (PR #80, Closes #73):** Reuse the shared two-column master-detail `BundleInspector` in Step 2 **Inspect Compacted Content** with metadata and Expand/Collapse overlay support, clearing stale `[Planned]` labels for Capability 46.
- **Direct GitHub CLI Bug Report Submission & ZIP Reveal (PR #80, Closes #74):** Add **Submit directly via GitHub CLI** (`GitHubBugReporter.submit_github_issue`) and **Reveal Diagnostic ZIP** drag-and-drop UX to the auto bug-report modal, with graceful fallback to browser URL + clipboard copy when `gh` is absent or unauthenticated.
- **Step 3 Ingestion Mode Dispatch & Explanatory Tooltips (PR #80, Closes #75):** Wire `FULL_SYNC`, `INCREMENTAL` (SHA-256 ledger skip via `SyncLedgerService`), and `DRY_RUN` (zero-mutation preview) with plain-English tooltips and dynamic helper text.
- **Collapsible Step 3 Pre-Update Metadata Audit Card (PR #80, Closes #76):** Render the audit card as a compact collapsed `ft.ExpansionTile` when clean, auto-expanding on warnings or blocking errors while keeping export progress and feedback always visible.

### Changed
- **Plain-English Scanned PDF OCR Fallback Warning Copy (PR #80, Closes #77):** Replace opaque OCR fallback wording with user-friendly guidance (`Page N appears to be scanned and OCR isn't installed -- you can still sync it as a raw PDF.`).

### Fixed
- **Wave 1 QA Bugfix Batch (PR #78, Closes #64–#66, #68–#72):** Graceful skip on `OCREngineUnavailableError` with MRO error catalog lookup (`#64`), resilient keystroke pacing in macOS E2E (`#65`), interactive re-auth & friendly `ValidationError` recovery (`#66`), preserved `include_subfolders` callback state (`#68`), non-overlapping scrollbars in `MixedFilesystemBrowserDialog` (`#69`), offloaded `sync_to_targets()` background thread execution (`#70`), disabled guard on Step 2 inspect button (`#71`), and embedded Step 3 `BundleInspector` scroll/hash fixes (`#72`).

## [3.15.0] - 2026-12-27

### Added
- **Windowless Windows GUI Launcher (PR #62, Refs #52):** Ship `notebookbridge-gui.exe` (`console=False`) alongside CLI `notebookbridge.exe` in the shared `--onedir` PyInstaller `COLLECT` bundle, target it for Start Menu/Desktop shortcuts in `desktop_installer.py`, and sign/verify it in `release.yml`.
- **Cross-Platform Release Artifact Smoke Checks (PR #62, Refs #55):** Add bounded post-extract/mount `--help` and non-empty `_internal/` checks in `.github/workflows/release.yml` for Windows `.zip`, Linux `.tar.gz`/`.deb`, and macOS Intel/arm64 `.tar.gz`/`.dmg`.
- **Shared Hostile-Filesystem BDD Corpus (PR #62, Fixes #56):** Add reusable `tests/fixtures/hostile_fs.py` builder (`__MACOSX/`, `._*` AppleDouble, OneDrive stubs, symlinks, long paths, non-ASCII names) wired across scanner BDD suites with macOS junk filtering.
- **UX AST Gate Sync-Call Check (PR #62, Fixes #57):** Extend `scripts/audit_ux_patterns.py` to flag direct synchronous `*_worker`/`scan_*`/`discover_*` calls inside `_on_*` UI-thread handlers and resolve the surfaced fallback in `settings_tools.py`.

### Changed
- **Shared Image Extension Constants (PR #62, Fixes #53):** Extract `IMAGE_EXTENSIONS` to `src/notebookbridge/gui/constants.py` and include it in `SUPPORTED_EXTENSIONS` (`mixed_file_browser.py`) for consistent image counting, preview, and staging.

### Fixed
- **Windows Ledger Lock Initialization Race (PR #62):** Tolerate concurrent Win32 `EACCES`/`EAGAIN` on the initial 1-byte write in `sync_ledger.py:_lock_fd_exclusive` with a simulated-Win32 BDD regression test.

---

## [3.14.3] - 2026-12-27

### Fixed
- **Windows MSI WiX v3 Compilation (PR #60, Refs #49):** Move `Directory="InternalDir"` from `<ComponentGroup Id="OnedirBundleComponents">` onto `<Component Id="OnedirInternalFiles">` to resolve `candle.exe` error `CNDL0062` caught during the `v3.14.2` `windows-latest` release build, and add a regression assertion in `test_cap44_windows_msi_and_signing.py`.

---

## [3.14.2] - 2026-12-27

### Fixed
- **Windows MSI Packaging & Smoke Check (PR #54, Refs #49):** Harvest the full `dist/notebookbridge/_internal/` directory tree into deterministic WiX `<Directory>`, `<Component>`, and `<File>` elements in `DesktopInstallerGenerator.generate_wix_msi_spec()` and run a post-install `notebookbridge.exe --help` smoke check in `.github/workflows/release.yml`.
- **Mixed Files & Folders Browser UX (PR #54, Fixes #50):** Move `expand=True` onto direct `ft.Semantics` children to eliminate path overflow, add **Back** and **Up** navigation buttons, enable `scroll=ft.ScrollMode.ALWAYS` on the entry list, add OneDrive quick-access shortcut detection, harden Windows/quoted path navigation, ignore `__MACOSX/` and `._*` AppleDouble files, and count nested subfolders accurately before the 500-file cap.
- **Add Selected Async Staging (PR #54, Fixes #51):** Dispatch folder/file scanning onto `coordinator.run_background_task()` in `AddSyncWizardView._on_mixed_browser_confirmed()`, merge/deduplicate discovered candidates into `state.candidate_sources`, reset `ProgressBar(value=0.0)` on idle/complete/error, compute exact `added_total` deltas, and sync `_skipped_reasons` on the `loader` branch.

### Changed
- **SDLC Guardrails & Release Gates (PR #58):** Auto-forward `expand` in `with_semantics()`, unwrap `ft.Semantics` and require explicit `scroll=` on every `ft.ListView` in `scripts/audit_ux_patterns.py` (fixing `settings_tools.py` `activity_log_list`), remove `|| true` from `dpkg-deb --build` and `hdiutil create` in `.github/workflows/release.yml`, update `.opencode/skills/ux-grill/SKILL.md`, and record batch `#49`–`#51` in `docs/quality/defect-retrospectives.md`.

---

## [3.14.1] - 2026-12-26

### Fixed
- **Default Browser Sign-In Flow (PR #42, Refs #19):** Respect OS default browser and use un-automated system sign-in instead of launching a Playwright-controlled Chromium window during interactive login.
- **CI Stability & Socket Handling (PR #45):** Drain bounded unread POST request bodies in `WebClipperHandler` before returning `403`/`404` so Windows closes connections with `FIN` instead of TCP `RST` (`WinError 10053`), and retry `_click_nav_destination()` in Playwright E2E helpers when hover tooltips trigger Flutter semantics rebuilds.

### Changed
- **Tech Debt Register:** Logged `TD-047` (P3 optional defensive hardening on `MixedFilesystemBrowserDialog.summary_text` / `_add_btn` update) in `docs/backlog/tech-debt-register.md` after `a7922d8` resolved the Cap 46 Windows race.

---

## [3.14.0] - 2026-12-26

### Added
- **Capability 46 / Feature 46.2 — Browse Local Library Re-Sync Mode & Metadata Filter Chips:** Two-mode switcher (`Add New Sources` | `Browse Local Library`) at the top of `Add & Sync Sources`, multi-select `origins` and `content_types` facets on `SourceFilterCriteria` (AND across facets, OR within), live count badge, `Clear filters`, distinct plain-English empty states, read-only local storage note, `skip_import=True` direct re-sync routing, and inline graphical `Sign in to NotebookLM` recovery card with auto-resume and zero CLI hints.
- **Capability 46 / Feature 46.3 — Two-Column Master-Detail Bundle Inspector:** Shared reusable `BundleInspector` component (`src/notebookbridge/gui/components/bundle_inspector.py`) used identically in Screen 3 Preview & Sync and Browse Local Library mode with decoupled card-click vs checkbox selection, plain-English **Details** tab with collapsed **Technical details**, `ft.Markdown` **File Content** tab with **Show plain text** toggle, plain-English warning banners, and full-screen **Expand / Collapse / Escape** overlay.
- **Capability 46 / Feature 46.1 — Custom In-App Mixed Files & Folders Browser & Per-File Skip Reasons (Refs #16):** Replaced Screen 1's `PopupMenuButton` with `MixedFilesystemBrowserDialog` (`src/notebookbridge/gui/views/mixed_file_browser.py`) supporting cross-navigation mixed file + folder checkboxes, quick shortcuts, drive/root switcher, editable path bar, filename filter, `Show hidden files` toggle, cancellable async recursive folder counts capped at `500+` with stale-result guard, `Include subfolders`, expandable `Preview included files`, two-tier bottom summary, and `SkippedFileEntry` plain-English per-file skip reasons in Screen 1's amber warning banner.

### Changed
- **Documentation & WSJF Sync:** Marked Capability 46 Implemented in `docs/adr/0009-wsjf-feature-prioritization-matrix.md` and synchronized LLOC metrics in `docs/architecture/6_Development_View.md`.

---

## [3.13.0] - 2026-12-23

### Added
- **Capability 43 — Directory Scan Cache & File Explorer:** Persistent directory scan cache with `Force Rescan`, plus a Master-Detail Split Pane File Explorer with decoupled row/checkbox selection and Content/Metadata preview tabs (`src/notebookbridge/gui/`).
- **Capability 44 — Windows MSI Signing, Daily Update Checker & CI Parity:** Added graceful signing hooks for Windows MSI releases (SignPath.io-ready, skipping cleanly when secrets are absent), `DailyUpdateChecker` service, and a non-blocking update-available banner beside the `v{__version__}` status-bar footer in `src/notebookbridge/gui/universal_app.py`.

### Changed
- **Documentation & WSJF Sync:** Refocused `README.md` on new users with quick install links, archived completed Capabilities 43 & 44 to `docs/archive/wsjf/completed-capabilities.md`, and trimmed `docs/adr/0009-wsjf-feature-prioritization-matrix.md` to 22 lines.

---

## [3.12.1] - 2026-12-23

### Changed
- **Streamlined macOS CI & Parity (PR #27):** Staggered `.github/workflows/ci_macos_nightly.yml` to daily Apple Silicon (`23 4 * * *`) and weekly Sunday Intel (`17 5 * * 0`), added `workflow_dispatch` `fast_mode` / `include_intel` inputs (passed via `env:`), dropped redundant Ubuntu-covered gates on macOS runners, passed `--no-cov` on macOS pytest runs, and documented the **macOS Support Tier (Best-Effort / Unsigned)** + Gatekeeper `xattr` workaround in `README.md` and `GLOSSARY.md`.

### Added
- **Case-Insensitive Collision Gate (PR #27):** Added `scripts/check_case_collisions.py` wired into `scripts/validate_all.sh` and `.github/workflows/ci.yml` (`ubuntu-latest`), plus Linux-simulated `darwin` BDD coverage in `tests/features/e2e/cross_platform_linux_parity.feature`.

### Fixed
- **Windows SyncLedger AB-BA Deadlock & Barrier Contention (PR #26, PR #27):** Created `state_dir` and normalized lock keys with `os.path.normcase` before `resolve()` in `src/notebookbridge/services/sync_ledger.py` to prevent Windows AB-BA lock deadlocks, and eliminated reusable-barrier starvation in `tests/step_defs/security_resilience/test_iter4_async_concurrency.py`.
- **Playwright E2E Wizard Speedups (PR #26):** Optimized semantic locator lookups in `tests/step_defs/e2e/test_cap41_journeys_add.py` via batch `page.evaluate`.

---

## [3.12.0] - 2026-12-22

### Added
- **NotebookLM-Parity Extraction & Quality Hardening (Capability 40):** Delivered parity PDF/DOCX/PPTX/XLSX extraction, legacy `.doc` routing, Podcasting 2.0 / structured media metadata, `UserChoice` browser authentication, Flet `1.1.4` primitive hardening, and cleared all Static AST UX gate violations across `src/notebookbridge/gui/views/`.
- **Deterministic Fault & Journey E2E Parity (Capability 41):** Added deterministic fault and golden fidelity corpora, journey coverage gate, Glossary traceability, and 38 `@journey:*` GUI + CLI parity E2E suites.
- **Incremental SourceLibrary Index & Ethical Crawl Controls (Capability 42):** Added incremental `SourceLibraryService` caching, lossless bundle capacity and oversize warnings, ethical crawl-delay throttling, and dashboard emit/webhook persistence hardening.

### Fixed
- **Google NotebookLM Sign-In (PR #24, Refs #19):** Launch an un-automated system browser for Google NotebookLM sign-in, harden redirects, scope standard cache fallback to executable lookup, and restore `PLAYWRIGHT_BROWSERS_PATH` in `auth_ctx` fixture teardown (`91b9c37`).
- **Parallel Bug-Hunt Hardening (Iterations 1–14):** Landed regression-hardened fixes across adapters, extractors, services, CLI, and GUI views (CSS attribute selector escaping in `playwright_gateway.py`, sync exception guard & Unicode digit parsing in `add_sync_wizard.py`, `None`/dict/empty-destination/selection/slug guards in `merge_notebooks.py`, and env/concurrency/partial-I/O resilience).
- **CI Security Gate (Temporary Ignore):** Added time-bounded ignore (expires `2027-01-31`) for upstream `CVE-2026-137940` (`pillow==13.0.0`, `fix_versions=[]`) in `CISecurityGate`, which automatically re-enables once a patched release is published on PyPI.

## [3.11.0] - 2026-12-19

### Added
- **Fast `--onedir` Installers & System-Browser JIT Auth (Feature 39.1):** Switched PyInstaller bundle to `--onedir` (`COLLECT`) with bundled `docs/`, deferred heavy CLI/GUI imports (`--help < 1.5s`, `gui --smoke-check < 3.0s`), and added `BrowserRuntimeResolver` (system Edge/Chrome + persistent `platformdirs` Chromium cache outside `_MEIPASS`).
- **Single-Select Source Gathering, OneDrive & OCR (Feature 39.2):** Single-select Screen 1 source switcher, OneDrive cloud-only placeholder detection & `Download & Retry`, automatic PDF OCR fallback, nested unselected Depth-0 bookmarks, and non-blocking background URL crawls with plain-English `NetworkError`/`ValidationError` banners.
- **Zero-Key Media Browse & Google-Preferred Transcription Waterfall (Feature 39.3):** `MediaDiscoveryService` for YouTube/Vimeo/Podcasts with 1:1 playlist expansion, real YouTube `"captionTracks"` parsing, and 4-tier `MediaTranscriptionWaterfall` with JIT fallback notices.
- **Origin-Tree Preview, Centralized Modals & 5-View Polish (Feature 39.4):** Virtualized origin-grouped staged tree (`1,000` items `< 1.0s`), centralized `open_dialog`/`close_dialog` (`0` leaked overlays), Step 2 `Bundle 1..N` reader, `>50` NotebookLM warnings, `FriendlyErrorTranslator` across all 5 views, and `Help` -> `docs/HELP_GUI.md`.
- **Behavioral GUI QA & Static AST Gate (Feature 39.5):** Added `scripts/audit_ux_patterns.py` to `validate_all.sh`, cold-start & 8-boundary fault Playwright E2E suite, and `1280x720` Light/Dark visual QA.

## [3.10.0] - 2026-12-18

### Added
- **Target-Agnostic Source Library, Lossless Compaction, Metadata Audit & Real NotebookLM Gateway (Capability 36 / [ADR 17](docs/adr/0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md))**:
  - Retired `notebooks/<slug>/` disk coupling in `SourceLibraryService` ([src/notebookbridge/services/source_library.py](src/notebookbridge/services/source_library.py)) with automatic legacy migration and generalized `SyncLedgerService` v2 ([src/notebookbridge/services/sync_ledger.py](src/notebookbridge/services/sync_ledger.py)) tracking `OriginProviderKind` and `TargetLinkRecord` across [Google NotebookLM](https://notebooklm.google.com), [Obsidian](https://obsidian.md), [AnythingLLM](https://anythingllm.com), and Local RAG.
  - Added `LosslessBundleCodec`, `ConsolidationService.uncompact()`, and `verify_lossless_roundtrip()` ([src/notebookbridge/services/consolidation.py](src/notebookbridge/services/consolidation.py)) enforcing `uncompact(compact(docs)) == docs` verbatim round-trips with explicit `SourceDocument.part_index: int = 0` ([src/notebookbridge/domain/models.py](src/notebookbridge/domain/models.py), resolving `TD-032`).
  - Added `MetadataAuditService` ([src/notebookbridge/services/metadata_audit.py](src/notebookbridge/services/metadata_audit.py)) and pre-update blocking audit gates across `NotebookSyncCoordinator`, `TargetPullService`, CLI `consolidate`/`merge`/`pull`, and GUI sync flows.
  - Implemented real [Playwright](https://playwright.dev) DOM operations in `PlaywrightNotebookLMGateway` ([src/notebookbridge/adapters/playwright_gateway.py](src/notebookbridge/adapters/playwright_gateway.py)) and `NotebookLMTargetProvider` ([src/notebookbridge/adapters/target_provider.py](src/notebookbridge/adapters/target_provider.py)) for notebook listing, creation, bundle upload, source deletion, and post-upload verification.
- **Unified Connections Auth, Interactive Cloud Drive Browser & Bidirectional Target Pull (Capability 37)**:
  - Added `AuthSessionManager` ([src/notebookbridge/services/auth_sessions.py](src/notebookbridge/services/auth_sessions.py)) with 1-click Playwright browser login, stale `SingletonLock` cleanup, OS cloud folder auto-detection, and `Connections & Auth` panel in `SettingsToolsView`.
  - Added `CloudDriveBrowserService` ([src/notebookbridge/adapters/cloud_storage.py](src/notebookbridge/adapters/cloud_storage.py)) for interactive recursive folder browsing across [Google Drive](https://drive.google.com), [Dropbox](https://www.dropbox.com), and [Microsoft OneDrive](https://www.microsoft.com/microsoft-365/onedrive/online-cloud-storage) with local sync-folder precedence and cross-platform fallback MIME mapping.
  - Added `TargetPullService` ([src/notebookbridge/services/target_pull.py](src/notebookbridge/services/target_pull.py)) and `notebookbridge pull` CLI command ([src/notebookbridge/cli/__init__.py](src/notebookbridge/cli/__init__.py)) for bidirectional pull with automatic bundle uncompaction and 3-way conflict resolution (`KEEP_BOTH`, `OVERWRITE_LOCAL`, `SKIP`).
- **3-Screen Wizard GUI, Layout/Input Fixes, Live Browser, Preview & 1-Click Error-to-Issue (Capability 38)**:
  - Replaced `"Active Notebook"` / `"NotebookBridge Sync"` and the stacked single-page home view with the 3-screen `AddSyncWizardView` (`Choose Sources` -> `Clean, Compact & Inspect` -> `Choose Destinations & Sync`) and `ImportExportView` compatibility proxy ([src/notebookbridge/gui/views/add_sync_wizard.py](src/notebookbridge/gui/views/add_sync_wizard.py)).
  - Fixed collapsed inputs inside wrapped rows, centralized `FilePicker` handling in `NotebookBridgeUniversalApp`, and added a full Markdown reader plus multi-target pills in `SourceLibraryView` ([src/notebookbridge/gui/views/source_library.py](src/notebookbridge/gui/views/source_library.py)).
  - Added live NotebookLM browsing, `Preview & Confirm` dialogs, and clean target orchestration in `CompactNotebookView` and `MergeNotebooksView`, plus global `_sync_error_banner` and 1-click `Create GitHub Issue` URL/clipboard modal in `BugReporter` ([src/notebookbridge/cli/bug_reporter.py](src/notebookbridge/cli/bug_reporter.py)).
  - Upgraded `tests/e2e/gui/` with real `keyboard.type(...)` input tests, vertical/horizontal viewport bounding-box assertions, and `1280x800` / `375x667` screenshot verification, and added [docs/TARGET_IMPORT_EXPORT_GUIDE.md](docs/TARGET_IMPORT_EXPORT_GUIDE.md) plus updated `HelpLinker` mappings.

---

## [3.9.0] - 2026-12-17

### Added
- **Shared Source Library, Metadata Selection & Multi-Notebook Sync Ledger (Capability 33)**:
  - Added `SourceLibraryService` ([src/notebookbridge/services/source_library.py](src/notebookbridge/services/source_library.py)) storing uncompacted Markdown documents with YAML frontmatter, `.library/blobs/<sha256>` content-addressed storage, metadata filtering (original/processed timestamps, location, content type), multi-column sorting, and refcount vacuuming.
  - Added `SyncLedgerService` ([src/notebookbridge/services/sync_ledger.py](src/notebookbridge/services/sync_ledger.py)) maintaining atomic `sync_ledger.json` + append-only `ledger_audit.jsonl` provenance mappings with non-destructive one-way migration from legacy `state.json`.
  - Added `NotebookSyncCoordinator` ([src/notebookbridge/services/notebook_sync_coordinator.py](src/notebookbridge/services/notebook_sync_coordinator.py)) packing composite bundles per [Google NotebookLM](https://notebooklm.google.com) target at export time, supporting two-phase crash-resilient selective pruning, safe local deletion with linked-notebook warnings, and Just-In-Time (JIT) inline creation of missing NotebookLM notebooks, [Obsidian](https://obsidian.md)/local folders, or workspaces.
  - Added `SourceLibraryView` ([src/notebookbridge/gui/views/source_library.py](src/notebookbridge/gui/views/source_library.py)) plus `notebookbridge library`, `notebookbridge health`, and `notebookbridge bug-report` CLI subcommands ([src/notebookbridge/cli/__init__.py](src/notebookbridge/cli/__init__.py)).
- **Streamlined Workflows, Zero-Blocker Defaults & Consolidated Diagnostics (Capability 34)**:
  - Auto-initialized OS-standard `platformdirs` directories (`AppConfig` v2 in [src/notebookbridge/gui/config.py](src/notebookbridge/gui/config.py)) with automatic detection of legacy `~/.notebookbridge/` profiles so users launch directly into `Update Notebook` without a setup blocker.
  - Expanded `PreflightValidator.run_health_check()` ([src/notebookbridge/services/validation.py](src/notebookbridge/services/validation.py)) to 6 synchronous probes (disk space, writable paths, [Playwright](https://playwright.dev), session state, OCR, and network) and streamlined `BugReporter` ([src/notebookbridge/cli/bug_reporter.py](src/notebookbridge/cli/bug_reporter.py)) with a 2-step zero-`gh` flow, extended PII scrubber, and bounded `errors.log` capture.
  - Added deterministic cross-OS synthetic binary corpus builders ([tests/fixtures/corpus/builders.py](tests/fixtures/corpus/builders.py)) for PDF, scanned OCR, DOCX, XLSX, and WAV test inputs.
- **Material 3 Visual System, Form Ergonomics & Thread-Safe Views (Capability 35)**:
  - Added centralized Material 3 Light/Dark theming with WCAG AA `SemanticPalette` tokens in [src/notebookbridge/gui/theme.py](src/notebookbridge/gui/theme.py) and consolidated the [Flet](https://flet.dev) `1.1.4` desktop shell ([src/notebookbridge/gui/universal_app.py](src/notebookbridge/gui/universal_app.py)) into 5 primary destinations (`Update Notebook`, `Source Library`, `Compact a Notebook`, `Merge Notebooks`, `Settings & Tools`).
  - Added keyboard `on_submit` forms, `FilePicker` directory browsing, 5-second `SnackBar` Undo for *Clear Staged*, *Reset Preferences* confirmation modal, plain-language error cards, and thread-safe pure-I/O background workers (`PipelineCoordinator.run_background_task`) with `on_error` recovery.

### Changed & Removed
- Rebranded `Import, Process & Export` to `Update Notebook`, purged `UC-*` identifiers from GUI labels, and retired legacy `gui/workspaces/`, `encrypted_vault.py`, `virality.py`, `Quick Ingest`, and `Default Export Target`.
- Fixed `HelpLinker` ([src/notebookbridge/gui/help_linker.py](src/notebookbridge/gui/help_linker.py)) local HTML anchor jumping, main-pane vertical scrolling, and idle progress bar state after switching notebooks.

### Fixed
- Resolved tech debt items `TD-023`, `TD-027`, `TD-028`, `TD-029`, and `TD-030` (including shared `atomic_replace_with_retry`, strict per-notebook group isolation in compaction/merge coordinators, and typed Flet `1.1.4` control attributes).

## [3.8.0] - 2026-12-16

### Added
- **Standalone Native Desktop Window & GUI `Audio Studio` Removal (Feature 32.1 / [ADR 16](docs/adr/0016-use-case-driven-desktop-gui-and-cli-parity.md))**:
  - Bundled `flet-desktop>=1.1.4` in [pyproject.toml](pyproject.toml) and [packaging/notebookbridge.spec](packaging/notebookbridge.spec) so `notebookbridge-gui` / `notebookbridge gui` opens a native desktop window (`ft.AppView.FLET_APP`) by default, keeping `--web` for headless/WSL fallback and CI tests (`--desktop-smoke-timeout` bounded startup probe).
  - Retired `AudioStudioWorkspace` (`src/notebookbridge/gui/workspaces/audio_studio.py`) from the GUI while keeping media/podcast source ingestion inside `UC-1`.
- **3-Use-Case Desktop Shell, Per-Notebook Disk Isolation & Unified Status Bar (Feature 32.2)**:
  - Replaced the 6-workspace drawer with a persistent `NavigationRail` (`UC-1 Import, Process & Export`, `UC-2 Compact a Notebook`, `UC-3 Merge Notebooks`), a consolidated `Settings & Tools` menu (`Setup & Preferences`, `Activity Log & Metrics`, `Diagnostics & Bug Report`), interactive active-profile badge, and unified bottom Status & Activity Bar in [src/notebookbridge/gui/universal_app.py](src/notebookbridge/gui/universal_app.py) and modular [src/notebookbridge/gui/views/](src/notebookbridge/gui/views/README.md).
  - Enforced cross-OS `sanitize_notebook_slug()` and `NotebookPathLayout` (`notebooks/<slug>/`, `<vault>/<slug>/`, scoped `state.json`, and partitioned `NotebookWorkspaceSession` state) across Windows reserved names and POSIX paths.
  - Added confirmed in-place replacement (with local backup) vs. new-notebook compaction with explicit unextractable source warnings in `UC-2`.
- **Minimal `config.json`, Just-In-Time (JIT) Setup & Bookmark Checklist (Feature 32.3)**:
  - Added `AppConfigStore` (`src/notebookbridge/gui/config.py`) persisting minimal setup (`workspace_dir`, `state_dir`, `downloads_dir`, optional blank `profile_name`, `default_export_target`, zero mandatory `primary_email`), JIT specialized prompts, premature-exit & incomplete-setup warnings, non-destructive *Delete & Recreate Setup*, plain-English `?` tooltips, collapsed *Advanced* Team Vault/RBAC controls, and folder/item Select All / Deselect All bookmark checklists.
- **Full CLI Use-Case Parity (Feature 32.4)**:
  - Added `setup`, `recommend`, `merge`, and `backup` CLI subcommands plus chained `consolidate` flags (`--bookmarks`, `--to-disk`, `--to-obsidian`, `--backup-dir`) and `cp1252`-safe ASCII error/status output in [src/notebookbridge/cli/__init__.py](src/notebookbridge/cli/__init__.py) (resolving `TD-005`).
- **Slim `README.md`, Diagrammed Use-Case Guides & Tier 1 Per-Use-Case E2E Suites (Features 32.5–32.6)**:
  - Slimmed [README.md](README.md), added [docs/USE_CASES_GUI.md](docs/USE_CASES_GUI.md), [docs/USE_CASES_CLI.md](docs/USE_CASES_CLI.md), and [docs/USE_CASE_TRACEABILITY.md](docs/USE_CASE_TRACEABILITY.md) with [Mermaid](https://mermaid.js.org) diagrams and `HelpLinker` multi-doc routing, refreshed [docs/architecture/](docs/architecture/README.md), and added Tier 1 per-use-case E2E BDD suites plus isolated [Playwright](https://playwright.dev) E2E coverage.

## [3.7.1] - 2026-12-15

### Fixed
- **PyInstaller Standalone Executable Flet Icon Data & Desktop Fallback (Issue #5 / PR #6)**:
  - Bundled `collect_data_files("flet")` (`flet/controls/material/icons.json`, `cupertino_icons.json`) alongside `flet_web` in [packaging/notebookbridge.spec](packaging/notebookbridge.spec) and `DEFAULT_SPEC_CONTENT` in [src/notebookbridge/utils/packaging.py](src/notebookbridge/utils/packaging.py).
  - Updated `run_universal_app()` in [src/notebookbridge/gui/universal_app.py](src/notebookbridge/gui/universal_app.py) to fall back to `ft.AppView.WEB_BROWSER` when `flet_desktop` is not installed (unless `force_desktop=True`).
  - Added `notebookbridge gui --smoke-check` in [src/notebookbridge/cli/__init__.py](src/notebookbridge/cli/__init__.py) and wired `./dist/notebookbridge gui --smoke-check` / `./dist/notebookbridge.exe gui --smoke-check` into [`.github/workflows/ci.yml`](.github/workflows/ci.yml).

### Documentation
- **GitHub Issues & PR Comment Loop Alignment (PR #7)**:
  - Updated [AGENTS.md](AGENTS.md), [docs/agents/README.md](docs/agents/README.md), [docs/agents/issue-tracker.md](docs/agents/issue-tracker.md), and [docs/agents/triage-labels.md](docs/agents/triage-labels.md) to reflect GitHub Issues as the canonical external issue tracker and document `awaiting-verification` and `github-pr-issue-loop` workflows.

## [3.7.0] - 2026-12-15

### Added
- **Live NotebookLM Workspace Discovery, Single-Target Compaction & Merge Guard (Feature 31.1)**:
  - Extended `NotebookLMGateway` and `TargetProvider` protocols plus `PlaywrightNotebookLMGateway`, `NotebookLMTargetProvider`, `AnythingLLMProvider`, `LocalRAGProvider`, and `ObsidianTargetProvider` with `list_notebooks()`, `list_sources()`, and `delete_source()`.
  - Added `SingleNotebookCompactionEngine.compact_live_notebook()`, `validate_merge_destination_name()`, and live GUI inventory, unextractable media/PDF preservation, merge collision guard/overwrite override, and `notebookbridge consolidate --compact` before/after capacity metrics.
- **CLI-to-GUI Parity, Shared `active_notebook`, Quick Ingest & 1-Click Re-Auth (Feature 31.2)**:
  - Added GUI controls for JSON `--source-file` payload import (`ProcessTargetsWorkspace.load_source_json_payload`), watchlist CRUD with in-memory webhook configuration (`GuiWorkspaceState.register_watchlist_entry`, `remove_watchlist_entry`), manual `state.json` upsert (`GuiWorkspaceState.upsert_state_entry`), and `auth` timeout/headless/profile controls (`StateDiagnosticsWorkspace`).
  - Added shared `active_notebook` context bar, expandable Quick Ingest drawer with zero-upload dry-run diff preview (`GuiWorkspaceState.preview_diff`), and 1-Click Re-Auth banner triggered automatically on unauthenticated session errors.
- **User-First Onboarding Documentation & Zero-Dependency LLOC Telemetry (Feature 31.3)**:
  - Added zero-dependency Python LLOC telemetry (`scripts/measure_lloc.py` with `--json`, `--update-docs`, and `--check-docs`) integrated into `scripts/validate_all.sh` and [6_Development_View.md](docs/architecture/6_Development_View.md).
  - Rewrote [README.md](README.md) with user-first problem framing, use cases, and prominent links to [docs/QUICKSTART_GUI.md](docs/QUICKSTART_GUI.md) and [docs/QUICKSTART_CLI.md](docs/QUICKSTART_CLI.md).
- **Cross-Platform OS Background Scheduling & GUI Schedule Controls (Feature 31.4)**:
  - Added `OSSchedulerAdapter` (`src/notebookbridge/adapters/os_scheduler.py`) supporting marker-delimited Linux/WSL `crontab` blocks, macOS `launchd` `plist` agents, Windows `schtasks` tasks, WSL `cron` daemon diagnostics, and CLI `watch` `--install-schedule` / `--uninstall-schedule` / `--schedule-status` flags plus a non-technical GUI Background OS Schedule card.

## [3.6.0] - 2026-12-14

### Added
- **Logical Idempotency, Versioned Replacement & `StateEntry.url` Persistence (Feature 30.1 / TD-022)**:
  - Added `ContentHash.from_logical_payload()` performing NFC normalization, `CRLF -> LF`, case preservation, and Markdown code-fence-safe whitespace normalization.
  - Added `normalize_source_id_key()`, `StateEntry.logical_hash`, `StateEntry.url` round-trip persistence with legacy backfill, and Windows `PermissionError` retry on atomic `state.json` writes.
  - Added `is_periodic_report()`, `DocumentVersionInfo`, `parse_document_version()`, and scoped `DeduplicationService.classify_change_detailed()` (`VERSION_UPGRADE`, `SUPERSEDED_OLDER`, and strict annual/quarterly/monthly/weekly/daily report exemption).
- **Mutation-Triggered Source Compaction & Capacity Re-Packing (Feature 30.2)**:
  - Added `SourceCapacityMetric`, `MutationMetrics`, `CompactionResult.format_metrics_summary()`, and `SingleNotebookCompactionEngine.apply_source_mutations()` with under-capacity bundle re-packing and two-phase backup -> upload -> prune safety.
- **Cross-Platform, WSL & Windows Resilience Hardening (Feature 30.3)**:
  - Added OS-native Playwright profile directory resolution with legacy fallback and WSL `/mnt/*` lock guard (`resolve_default_playwright_profile_dir`, `validate_wsl_profile_path`).
  - Added automatic WSL/headless `--web` GUI fallback (`should_fallback_to_web_gui`), POSIX/Windows child process-tree termination in `SubprocessGuard`, and Windows [Tesseract](https://github.com/tesseract-ocr/tesseract) path discovery (`resolve_windows_tesseract_cmd`).

### Fixed
- **Extractor, Zero-PII Wizard & `TrayScheduler` Hardening (Feature 30.4 / TD-001, TD-002, TD-003, TD-021)**:
  - Added [BeautifulSoup](https://www.crummy.com/software/BeautifulSoup/) plain-text fallback when HTML markdown cleaning returns empty (`TD-001`), prevented DOCX body paragraphs from setting `first_heading` (`TD-002`), explicitly scrubbed `secondary_email` in `SetupWizardController.generate_zero_pii_config()` (`TD-003`), and refactored `TrayScheduler._run_loop` to condition-based `threading.Event.wait` (`TD-021`).

## [3.5.0] - 2026-12-14

### Added
- **Periodic Source Monitoring, Change Diff Engine & NotebookLM Summarization (Capability 27)**:
  - **Source Watchlist Scheduler & Conditional Change-Detection Engine (Feature 27.1):** Added `src/notebookbridge/domain/watchlist.py` (`WatchlistEntry`, `WatchlistSourceKind`, `SourceChangeStatus`, `ContentDelta`, `SectionDiff`, `ChangeSummaryArtifact`), `AtomicWatchlistRepository` (`src/notebookbridge/adapters/watchlist_store.py` with `RLock` + atomic `watchlist.json` and `snapshots/<entry_id>.txt` persistence), `DeduplicationService.classify_source_change()` + `allow_url_update=True` mode (`src/notebookbridge/services/deduplication_service.py`), and `WatchlistMonitorService` (`src/notebookbridge/services/watchlist_monitor.py`) supporting conditional HTTP `ETag`/`Last-Modified` (`304 Not Modified`), SHA-256 baseline checks, local directory monitoring, and `TrayScheduler` background cycles honoring per-entry `interval_seconds`.
  - **Content Diff Analyzer & Delta Digest Packaging (Feature 27.2):** Added `ContentDiffAnalyzer` (`src/notebookbridge/services/diff_analyzer.py`) computing fence-aware Markdown section diffs (`added`, `modified`, `removed`) and `difflib.unified_diff` outputs under a `max_diff_lines` CPU guard, plus `package_delta_bundles()` producing focused `"What's New"` `ConsolidatedSource` bundles with valid SHA-256 `ContentHash` digests.
  - **NotebookLM Change Summarization Gateway & Multi-Channel Alerts (Feature 27.3):** Added `SummarizationGatewayProtocol` (`src/notebookbridge/domain/protocols.py`), `PlaywrightNotebookLMGateway.summarize_changes()` with condition-based output waiting and `summarize_chat`/`summary_output` `InterfaceDriftError` fallback chains (`src/notebookbridge/adapters/playwright_gateway.py`), atomic Markdown `"What's New"` archival, `SystemTrayAdapter` + HMAC-signed `WebhookRelayHub` alerts (`X-Hub-Signature-256` and `X-NotebookBridge-Signature`), the 9th CLI subcommand `notebookbridge watch` (`src/notebookbridge/cli/__init__.py`), and persistent GUI Watchlist & `"What's New"` Summary controls (`SourcesDiscoveryWorkspace`, `MonitorExtractWorkspace`, `GuiWorkspaceState`).

## [3.4.1] - 2026-12-14

### Fixed & Added
- **Nightly MacBook Pro / macOS CI, Cross-Platform Linux Parity & Deterministic E2E Hardening (Capability 28)**:
  - **Nightly MacBook Pro / macOS CI & Release Arch Alignment (Feature 28.1):** Added `.github/workflows/ci_macos_nightly.yml` running daily at `07:00 UTC` (plus `workflow_dispatch`) across `[macos-latest, macos-15-intel]` with `fail-fast: false`, zero `continue-on-error`, failure diagnostics upload, strict `CISecurityGate`, and PyInstaller `--help` smoke verification; updated `.github/workflows/release.yml` (`build-macos-executable`) to emit `notebookbridge-macos-arm64` (`macos-latest`) and `notebookbridge-macos-x86_64` (`macos-15-intel`) cleanly via per-matrix artifact names.
  - **Deterministic Flet Web Session Isolation & Wait Hardening (Feature 28.2):** Added `build_web_session_entrypoint()` in `src/notebookbridge/gui/universal_app.py` so `run_universal_app(web=True)` isolates `NotebookBridgeUniversalApp` and `PipelineCoordinator` per WebSocket client session; hardened `tests/e2e/gui/` (`conftest.py`, `test_80`, `test_82`) with condition-based Flutter TabBarView bounding-box settle waits and explicit active-tab activation; normalized `.resolve()` in `test_74a` and replaced fixed sleeps/timeouts with condition-based waits (`threading.Event`, `httpx.TransportError` shutdown checks) passing `-p randomly --count=5`.
  - **Cross-Platform Linux Parity & Multi-Viewport Sweeps (Feature 28.3):** Added `mp_start_method` (`spawn`) validation and `mp_context` support to `ParallelExtractor`; normalized `.resolve()` across `test_75`, `test_77`, `test_79`, and `test_81`; added `/private/var` symlink parity simulation and mocked `darwin`/`win32` BDD coverage (`tests/features/92_cross_platform_linux_parity.feature`); and added desktop (`1280x800`, `1440x900`) and mobile (`375x667`, `390x844`, `412x915`) Playwright overflow-free viewport sweeps (`tests/e2e/gui/test_92_gui_viewport_sweep_e2e.py`).

## [3.4.0] - 2026-12-13

### Added
- **Production GUI Parity, Full BDD/Security Hardening, Transitive SBOM & Affinity Documentation (Capability 26)**:
  - **Out-of-the-Box Auth & Gateway Parity (Feature 26.1):** Added `notebookbridge auth` CLI subcommand and interactive **Authenticate NotebookLM** GUI login button (`PlaywrightNotebookLMGateway.authenticate()` / `close()` / `has_saved_session()`); auto-wired shared `PlaywrightNotebookLMGateway` defaults via `_UNSET` sentinel in `NotebookBridgeUniversalApp`; implemented `AudioDownloadGatewayProtocol`; decoupled `src/notebookbridge/gui/targets.py` and wired real `REMOTE_SERVER` dispatch to `POST /api/v1/jobs/ingest`; and added cross-workspace `"Clear Error"` global banner, shared `BaseWorkspace` `FilePicker` browse controls, `ViralityShareEngine.decode_share_link` preset import, and detailed source token inspection modal.
  - **100% AST-Verified Gherkin BDD, Expanded Playwright E2E & 3-OS CI (Feature 26.2):** Migrated all 53 plain `def test_*` functions across 23 files into `@scenario`-bound `pytest-bdd` specs verified by an AST scanner (`0` unstructured tests); expanded `@pytest.mark.gui_e2e` Chromium E2E across all 6 workspaces, GUI-launched `WebDashboard`, Help modal, and global error banner (`tests/e2e/gui/test_82_gui_full_matrix_e2e.py`); and upgraded `.github/workflows/ci.yml` to a 3-OS (`ubuntu-latest`, `windows-latest`, `macos-latest`) matrix with PyInstaller `--help` startup smoke verification.
  - **Real Security Gates & Unmocked `--live` Probes (Feature 26.3):** Wired real `CVEAuditService` (`pip-audit`), `ASTSecurityService` (`# nosec` support), and `bandit` scans via `CISecurityGate.run_project_security_scan()` into `scripts/validate_all.sh` and CI; removed `MagicMock` from `tests/e2e/smoke/test_notebooklm_live_probe.py`; and added dynamic-version `tests/e2e/smoke/test_published_packages_probe.py` to `validate_all.sh --live`.
  - **Transitive `uv.lock` SPDX 2.3 SBOM (Feature 26.4):** Rewrote `SPDXSBOMGenerator` (`src/notebookbridge/packaging/sbom.py`) to resolve the full transitive Python dependency closure from `uv.lock`, `pyproject.toml`, and `importlib.metadata` with real versions, SHA-256 checksums, PURLs, SPDX licenses, `DEPENDS_ON` / `TEST_DEPENDENCY_OF` relationships, and strict SaaS exclusion.
  - **Affinity Docs, `HelpLinker`, `Pillow` Fix & SemVer 2.0.0 (Feature 26.5):** Reorganized `README.md`, `docs/USER_GUIDE.md`, and `docs/ACCEPTANCE_TESTING.md` around the 6 functional affinities with complete CLI+GUI examples for all 8 CLI subcommands and 6 GUI workspaces; hardened `HelpLinker`; corrected `OpenCV` claims to `Pillow`; backfilled `CHANGELOG.md` (`1.1.0`–`2.6.0`); enforced SemVer 2.0.0 + active-doc link/phantom-CLI audits in `scripts/sync_version.py`; and synchronized C4 + 4+1 views with a validated Capability→Feature Mermaid atlas.
  - **Real `$0.00` STT Fallback & NotebookLM Native Media Passthrough (Feature 26.6):** Added `[project.optional-dependencies] stt = ["faster-whisper>=1.1.0"]`, lazy-loaded `FasterWhisperSTTEngine`, `PlaywrightNotebookLMGateway.upload_media_source()` pre-download passthrough (`allow_local_stt` flag in `AudioSTTFallbackPipeline` + GUI checkbox), and strict `MediaExtractionError` reporting.

## [3.3.0] - 2026-12-13

### Added
- **Full-Capability Universal GUI Parity & Automated E2E Verification Suite (Capability 25)**:
  - Unified 6-workspace Flet `1.1.4` Universal GUI (`Setup & Presets`, `Sources & Discovery`, `Process & Targets`, `Audio Studio`, `Monitor & Extract`, `State, Settings & Diagnostics`) with shared `GuiWorkspaceState`, `FriendlyErrorTranslator`, and `PipelineCoordinator` offloading blocking/Playwright tasks off the UI loop.
  - Upgraded `WebDashboard` (`src/notebookbridge/gui/web_dashboard.py`) with dynamic `__version__`, live JS WebSocket telemetry (`/ws/status`, `/ws/metrics`), localhost-safe CORS, and `notebookbridge web-dashboard` / `notebookbridge gui --web` CLI flags.
  - Cleaned up PyInstaller packaging (`packaging/notebookbridge.spec`, `utils/packaging.py`) removing superseded `desktop_app` and adding `flet_web` data files and `uvicorn` hiddenimports.
  - Wired 100% of end-user capabilities across all 6 workspaces: `VisualSetupWizard`, `BookmarkImporter`, `PresetLibrary`, `ViralityShareEngine`, `EncryptedVault`, `CloudSyncGateway`, multi-format/OCR/web/IMAP/cloud/media+STT/recommender discovery, `BoilerplateFilter`, `SourcePruningEngine` + `ContentLossGuardrail`, `SemanticClusteringEngine`, `SingleNotebookCompactionEngine`, `MultiNotebookConsolidationEngine`, `TargetProvider` (`NotebookLM`, `AnythingLLM`, `LocalRAG`, `Obsidian`), `WebhookRelayHub`, `AudioStudioService` + `AudioDownloaderService` + `CitationVerificationService`, `SessionRecoveryEngine`, `TrayScheduler`, `LocalNotebookExporter`, `SourceInspectorDashboard` + `AtomicJsonStateRepository`, PII-scrubbed config portability, `PreflightValidator.check_session_health`, `DiagnosticExporter`, `GitHubBugReporter` (`markmaxey/notebookbridge`), and `HelpLinker`.
  - Added two-tier unmocked GUI verification: Tier 1 Flet control-tree BDD matrix (`tests/features/74_*.feature`–`79_*.feature`) and Tier 2 Playwright rendered-UI Chromium E2E suite (`@pytest.mark.gui_e2e` in `tests/e2e/gui/`).

## [3.2.0] - 2026-12-12

### Added
- **Universal Cross-Device GUI Application Matrix (Capability 24)**:
  - Flet/Flutter universal application (`src/notebookbridge/gui/universal_app.py`) for iOS (iPhone), Android, Windows, and macOS.
  - Adaptive UI shell: Multi-column side drawer on Desktop (Windows/macOS) and touch-optimized bottom navigation bar on Mobile (iOS/Android).
  - Interactive Source Discovery & Checklist Matrix with category filter chips (`[All]`, `[Web]`, `[PDF]`, `[Media]`, `[Email]`), search query bar, individual checkboxes, Select All / Deselect All controls, and content preview modals.
  - Settings & Parameter Overrides Manager with form fields for default settings overrides and 1-click **Reset to Defaults**.
  - Dual-Mode execution runtime (`LOCAL_ENGINE` vs `REMOTE_SERVER` connection) and real-time 0–100% progress notifications.

## [3.1.0] - 2026-12-12

### Added
- **Full Cross-Platform Non-Technical Desktop GUI Matrix (Capability 23)**:
  - CustomTkinter/Tkinter Desktop GUI application (`src/notebookbridge/gui/desktop_app.py`).
  - Auto-launch dispatcher in CLI `main()` opening GUI window on double-click or execution without arguments.
  - Asynchronous background thread worker engine driving visual progress bars (0-100%) and friendly non-technical error translator.
  - Windowed PyInstaller spec packaging (`packaging/notebookbridge.spec`) and 1-click embedded FastAPI Web Dashboard launcher.

## [3.0.0] - 2026-12-12

### Added
- **Ethical Performance Acceleration Engine & CVE Audit Gate (Capability 21 & 22)**:
  - Parallel extraction worker pool, payload cache indexing, and streaming compaction pipeline.
  - Automated dependency CVE auditing (`pip-audit`), AST security scanner (`bandit` & `ruff` S-rules), and CI vulnerability gate.

## [2.9.0] - 2026-12-11

### Added
- **Advanced Reliability, Content Loss Safety & Anti-Fragility (Capability 20)**:
  - Content loss pruning guardrails, playlist/podcast item selection, and local Markdown notebook source extractor.

## [2.8.0] - 2026-12-11

### Added
- **Production Operational Risk Mitigation Suite (Capability 19)**:
  - High-capacity offline synthetic batch scale tests, multi-target mock contract suites, fast preflight session health checking, and live canary probes.

## [2.7.0] - 2026-12-11

### Added
- **Desktop GUI Non-Technical Wizard & System Tray Live Monitor (v2.7.0 / Capability 18)**:
  - Interactive setup wizard for non-technical users with step-by-step onboarding and visual configuration generation.
  - Zero-PII config generator UI for 1-click configuration creation.
  - Live system tray status monitor with real-time status icon updates.

## [2.6.0] - 2026-12-11

### Added
- **Hybrid Dual-Mode Smoke Suite & Real-World Resilience Engine (Capability 17)**:
  - Added offline CLI process smoke test runner (`tests/e2e/smoke/test_cli_offline_smoke.py`) across nominal, edge, and exceptional input matrices (`pytest -m smoke`).
  - Added opt-in live Google NotebookLM canary probe (`tests/e2e/smoke/test_notebooklm_live_probe.py`, `pytest -m live_smoke`) with diagnostic bundle capture on failure.

## [2.5.0] - 2026-12-11

### Added
- **Notebook Consolidation, Resource Compaction & Semantic Discovery Engine (Capability 16)**:
  - Feature 16.1: Multi-notebook consolidation and inline paragraph-deduplication compaction (`MultiNotebookConsolidationEngine`).
  - Feature 16.2: Description- and topic-vector-based semantic web resource recommender (`web_discovery.py`).
  - Feature 16.3: Single-notebook resource compaction engine (`notebook_compaction.py`) with timestamped local archive backups and dry-run previews.

## [2.4.0] - 2026-12-11

### Added
- **Enhanced Multi-Platform Media Scraping, Configurable Storage & Enriched Metadata Engine (Capability 15)**:
  - Feature 15.1: Configurable `state_dir` and `downloads_dir` storage workspace (`wizard.py`).
  - Feature 15.2: Apple Podcasts, YouTube, and Vimeo multi-platform scraper (`media.py`) prioritizing native captions, VTT, and podcast transcript tags.
  - Feature 15.3: Playlist, channel, and podcast show bulk ingestion expansion.
  - Feature 15.4: Audio download and local speech-to-text fallback pipeline (`audio_downloader.py`).
  - Feature 15.5: Enriched `ContextMetadata` capture (`scraped_at`, dates, author/channel, duration, origin URL/path) and YAML front matter injection.

## [2.3.0] - 2026-12-10

### Added
- **Audio Overview & Multimodal Studio Generation (Capability 14)**:
  - Feature 14.1: Programmatic NotebookLM Audio Overview generation with custom host focus profiles (`audio_studio.py`).
  - Feature 14.2: Multimodal Studio MP3/WAV audio and synchronized transcript downloader (`audio_downloader.py`).
  - Feature 14.3: Source lineage and citation verification graph (`citation_lineage.py`).

## [2.2.0] - 2026-12-10

### Added
- **Web Resource Discovery & Logical Redundancy Pruning (Capability 13)**:
  - Feature 13.1: Web resource candidate discovery & interactive hyperlink checklist engine (`web_discovery.py`).
  - Feature 13.2: Logical redundancy and paragraph-level deduplication engine (`redundancy_pruning.py`).

## [2.1.0] - 2026-12-10

### Added
- **Recursive Scraping, Topic Clustering, Sync Webhooks, RBAC Vault & Pruning (Capability 12)**:
  - Feature 12.1: Recursive document URL link scraper with cycle/loop protection (`recursive_url_crawler.py`).
  - Feature 12.2: Semantic topic clustering & auto-categorization pipeline (`semantic_clustering.py`).
  - Feature 12.3: Bidirectional multi-target sync & HMAC-signed webhook relay hub (`webhook_relay.py`).
  - Feature 12.4: Client-side encrypted team bundle exporter & RBAC workspace vault (`encrypted_vault.py`).
  - Feature 12.5: 3-tier source pruning & automatic bundle compaction engine (`pruning_service.py`).
  - Feature 12.6: Resumable session checkpoint (`session_checkpoint.json`) & interrupted run recovery engine (`session_recovery.py`).

## [2.0.0] - 2026-12-10

### Changed
- **Rebranded to NotebookBridge (`src/notebookbridge/`)**:
  - Migrated package namespace and CLI from legacy `notebooklm-ingest` to **NotebookBridge** (`notebookbridge`) supporting multi-target AI knowledge stores.

### Added
- **NotebookBridge Multi-Target Engine, Non-Tech Desktop UX & Package Matrix (Capability 11)**:
  - Feature 11.1: Pluggable `TargetProvider` interface and auto-create notebook engine (`Google NotebookLM`, `AnythingLLM`, `LocalRAG`, `Obsidian`).
  - Feature 11.2: Unmocked zero-PII live acceptance test suite and `scripts/setup_test_config.py`.
  - Feature 11.3: Multi-mode consolidation (`full_sync`, `consolidate_only`, `fill_capacity`) and Gmail Sent/attachment IMAP scraper.
  - Feature 11.4: Native OS desktop installers (`.msi`, `.dmg`, `.desktop`) and visual bookmark importer (`bookmark_wizard.py`).
  - Feature 11.5: Cloud storage directory scrapers (Google Drive, OneDrive, Dropbox).
  - Feature 11.6: 1-click PII-scrubbed GitHub bug reporter (`notebookbridge bug-report`).
  - Feature 11.7: Multi-platform package distribution matrix (Docker, `.deb`, `.rpm`, `.whl`) and SPDX SBOM generator (`sbom.py`).
  - Feature 11.8: Curated presets library and `ViralityShareEngine` share-link encoder/decoder.

## [1.4.0] - 2026-12-10

### Removed
- **Local Vector DB & RAG Subsystem Removal (Capability 10)**:
  - Purged local vector store (`domain/vector.py`, `vector_search.py`, `sqlite_vector_store.py`) and local RAG synthesis pipeline (`rag_service.py`) to focus purely on clean source ingestion and multi-target delivery.

## [1.3.0] - 2026-12-10

### Added
- **Optimal NotebookLM Ingestion & Source Preparation (Capability 9)**:
  - Feature 9.1: Automated web boilerplate & noise scrubber (`boilerplate_filter.py`).
  - Feature 9.2: Cross-run source content deduplication engine (`deduplication_service.py`).
  - Feature 9.3: Smart notebook bundle & capacity optimizer (`bundle_optimizer.py`).

## [1.2.0] - 2026-12-10

### Added
- **Hardened WebSockets Hub, Real-Time Metrics & Infrastructure Resilience (Capabilities 6, 7 & 8)**:
  - Capability 6 *(superseded in v1.4.0)*: Disk-backed SQLite vector store and vectorized similarity batch ingestion.
  - Capability 7: `HardenedEventHub` (`hardened_event_hub.py`) with subscriber auto-pruning and `SystemMetricsCollector` REST/WebSocket router (`routers/metrics.py`).
  - Capability 8: Atomic JSON file state persistence (`atomic_json_state.py`) and `SubprocessGuard` timeout protection (`ocr_engine.py`).

## [1.1.0] - 2026-12-10

### Added
- **Async FastAPI Web Dashboard, Real-Time Event Hub & Local Vector Prototype (Capabilities 4 & 5)**:
  - Capability 4 *(superseded in v1.4.0)*: Recursive document chunking, local vector similarity search, and RAG synthesis prototype.
  - Capability 5: Asynchronous FastAPI `WebDashboard` REST gateway (`web_dashboard.py`), real-time WebSockets status stream (`routers/ws.py`), and end-to-end system benchmarks (`benchmarks.py`).

## [1.0.0] - 2026-12-09

### Added

#### Core Domain & State Architecture
- **Domain Data Models**: Created immutable `SourceDocument`, `ConsolidatedSource`, `IngestionConfig`, `IMAPConfig`, `GatedAuthConfig`, `CleanedContent`, and `SourceType` entities in `notebooklm.domain.models`.
- **Atomic State Management**: Added `JSONStateManager` (`notebooklm.domain.state` / `notebooklm.adapters.json_state`) for atomic state persistence (`state.json`), enabling idempotent execution, crash recovery, and task resume.
- **Domain Exceptions**: Implemented structured exception hierarchy in `notebooklm.domain.exceptions` including `NotebookLMError`, `OCREngineUnavailableError`, `IMAPAuthenticationError`, `GatedSiteAuthError`, and `RateLimitExceededError`.
- **Abstract Protocols**: Defined core extension interfaces in `notebooklm.domain.protocols` for extractors, scrapers, state managers, exporters, and diagnostic utilities.

#### Extractor & Content Processing Engine
- **Multi-Format Document Extractor**: Built `DocumentParser` (`notebooklm.extractors.parsers`) supporting PDF (`pdfplumber`), DOCX (`python-docx`), PPTX (`python-pptx`), XLSX (`openpyxl`), HTML, and plain text formats with metadata extraction.
- **Boilerplate Cleaner**: Integrated `HTMLCleaner` (`notebooklm.extractors.html_cleaner`) powered by `trafilatura` and `beautifulsoup4` to strip cookie consent banners, sidebars, headers, footers, and advertising boilerplate.
- **Tabular Data Extractor**: Implemented `TableExtractor` (`notebooklm.extractors.tables`) for extracting tabular data structures into clean Markdown tables.
- **Media Transcript Extractor**: Implemented `MediaExtractor` (`notebooklm.extractors.media`) for fetching YouTube closed-caption transcripts and RSS podcast audio feed metadata/show notes.
- **Obsidian & Logseq Exporter**: Created `ObsidianExporter` (`notebooklm.extractors.obsidian`) to format extracted documents into an Obsidian-compatible Markdown vault with YAML front matter, sanitized filenames, `[[wikilinks]]`, and automated index generation.

#### Adapters & System Integrations
- **High-Fidelity OCR Engine**: Implemented `OCREngineAdapter` (`notebooklm.adapters.ocr_engine`) combining `pytesseract` (`tessdata_best`) with OpenCV pre-processing (grayscale conversion, adaptive thresholding, and deskew rotation).
- **Playwright Scraper Gateway**: Implemented `PlaywrightGateway` and `DynamicScraper` (`notebooklm.adapters.playwright_gateway`, `notebooklm.adapters.dynamic_scraper`) for zero-cost web scraping, dynamic JavaScript rendering, and blog RSS feed auto-detection.
- **Universal IMAP Email Adapter**: Implemented `IMAPAdapter` (`notebooklm.adapters.imap_adapter`) supporting Gmail (`imap.gmail.com`), AOL (`imap.aol.com`), Outlook (`outlook.office365.com`), and Yahoo (`imap.mail.yahoo.com`) for sent mail collection and gated verification link handling.
- **Web Clipper Endpoint**: Added `WebClipperAdapter` (`notebooklm.adapters.web_clipper`) operating a local HTTP server for browser extension bookmark and page clippings.
- **Cloud Sync Adapter**: Added `CloudSyncAdapter` (`notebooklm.adapters.cloud_sync`) for syncing Markdown vault archives to remote storage endpoints.
- **System Tray Scheduler**: Added `TrayScheduler` (`notebooklm.adapters.tray_scheduler`) providing background task scheduling and system tray status notifications.

#### Services & Governance Policy Engine
- **Content Consolidation Service**: Implemented `ConsolidationService` (`notebooklm.services.consolidation`) to aggregate multi-source documents into unified NotebookLM payload packages with token and word count estimation.
- **Governance & Policy Engine**: Built `PolicyEngine` (`notebooklm.services.policy`) enforcing `robots.txt` compliance, polite crawl delay (1.5s throttling), and automated PII scrubbing.
- **Resilience & Circuit Breakers**: Implemented `ResilienceService` (`notebooklm.services.resilience`) using `tenacity` exponential backoff retries and isolated `errors.log` quarantine for failed requests.
- **Validation & Checkpoint Services**: Implemented `ValidationService` (`notebooklm.services.validation`) and `CheckpointService` (`notebooklm.services.checkpoint`) for schema validation, pre-flight checks, and savepoint management.

#### Desktop GUI & Setup Wizard
- **Desktop GUI Dashboard**: Built Tkinter-based Desktop GUI (`notebooklm.gui.dashboard`) featuring Pre-Flight check indicators, Source Inspector with token preview, execution progress bar, log viewer, and System Tray controls.
- **First-Run Setup Wizard**: Created interactive Setup Wizard (`notebooklm.gui.wizard`) guiding users through path selection, email credentials, PII scrubbing, and NotebookLM profile setup.
- **Diagnostic Support Bundle Exporter**: Implemented `DiagnosticExporter` (`notebooklm.utils.diagnostics`, `notebooklm.gui.diagnostics`) for generating sanitized, PII-free `diagnostics.zip` support bundles.

#### Command-Line Interface (CLI)
- **CLI Entrypoint**: Implemented full-featured CLI (`notebooklm.cli`) with subcommands:
  - `sync`: Execute ingestion pipeline (`--config`, `--notebook`, `--dry-run`).
  - `test auth`: Verify Google authentication and Playwright browser initialization.
  - `test gated`: Test registration forms and email confirmation flow.
  - `test imap`: Test connection and login for IMAP email providers.
  - `export-diagnostics`: Generate anonymized `diagnostics.zip` bundle.
  - `wizard`: Launch interactive setup wizard.

#### Toolchain & Packaging
- **Modern Python Architecture**: Configured modern Python project using `uv`, Python 3.11+ type annotations, `ruff` for linting/formatting, `ty` for type checking, and `pytest-bdd` for executable specification testing.
- **PyInstaller Executables**: Added PyInstaller packaging helpers (`notebooklm.utils.packaging`) for standalone Windows (`.exe`), macOS (`.dmg`), and Linux executable distributions.

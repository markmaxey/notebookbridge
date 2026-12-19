# Stage B Pre-Mortem Fragility Audit: Capability 39

**Scope:** `packaging/`, `.github/workflows/`, `src/notebookbridge/cli/__init__.py`, `src/notebookbridge/services/auth_sessions.py`, `src/notebookbridge/adapters/cloud_storage.py`, `src/notebookbridge/adapters/playwright_gateway.py`, `src/notebookbridge/extractors/media.py`, `src/notebookbridge/extractors/parsers.py`, `src/notebookbridge/extractors/recursive_url_crawler.py`, `src/notebookbridge/gui/universal_app.py`, `src/notebookbridge/gui/bookmark_wizard.py`, `src/notebookbridge/gui/help_linker.py`, `src/notebookbridge/gui/desktop_installer.py`, `src/notebookbridge/gui/views/*.py`, `tests/e2e/gui/`
**Date:** 2026-12-19
**Related ADRs:** [ADR 9](../../adr/0009-wsjf-feature-prioritization-matrix.md), [ADR 17](../../adr/0017-target-agnostic-source-library-bidirectional-sync-and-wizard-gui.md)

## Table of Contents

- [Summary](#summary)
- [Observed Current Bugs & Stubs (Separate from Future Fragilities)](#observed-current-bugs--stubs-separate-from-future-fragilities)
- [Post-Mortems](#post-mortems)
  - [1. PM-39-01: --onedir Packaging Transition Breaking Release/Smoke Paths and Missing Runtime docs/ Assets](#1-pm-39-01---onedir-packaging-transition-breaking-releasesmoke-paths-and-missing-runtime-docs-assets)
  - [2. PM-39-02: Missing System-Browser Channel Resolution and Stale _MEIPASS Browser Cache](#2-pm-39-02-missing-system-browser-channel-resolution-and-stale-_meipass-browser-cache)
  - [3. PM-39-03: Top-Level Heavy Imports Defeating CLI --help and Desktop Launch Latency Budgets](#3-pm-39-03-top-level-heavy-imports-defeating-cli---help-and-desktop-launch-latency-budgets)
  - [4. PM-39-04: Duplicate show_dialog + page.overlay.append Modal Leaks and ESC State Drift](#4-pm-39-04-duplicate-show_dialog--pageoverlayappend-modal-leaks-and-esc-state-drift)
  - [5. PM-39-05: Synchronous UI-Thread Cloud/Auth Calls and Unvirtualized 1,000-Item Stage Lists](#5-pm-39-05-synchronous-ui-thread-cloudauth-calls-and-unvirtualized-1000-item-stage-lists)
  - [6. PM-39-06: Bookmark Default-Unselected Change Breaking CLI --bookmarks Consolidation](#6-pm-39-06-bookmark-default-unselected-change-breaking-cli---bookmarks-consolidation)
  - [7. PM-39-07: Legacy ImportExportView and HelpLinker Anchor Drift After UC-* Purge](#7-pm-39-07-legacy-importexportview-and-helplinker-anchor-drift-after-uc--purge)
  - [8. PM-39-08: Silent Media/Crawl Stubs, Swallowed Network Errors, and 0-Text PDFs / OneDrive Placeholders](#8-pm-39-08-silent-mediacrawl-stubs-swallowed-network-errors-and-0-text-pdfs--onedrive-placeholders)
  - [9. PM-39-09: E2E Helper Signatures Coupled to Retired Labels and Pre-Populated Config](#9-pm-39-09-e2e-helper-signatures-coupled-to-retired-labels-and-pre-populated-config)
- [Themes and Recommendations](#themes-and-recommendations)
- [Deferred Medium/Low Tech Debt](#deferred-mediumlow-tech-debt)

---

## Summary

This pre-mortem analyzed 18 production and CI/E2E modules across packaging, CLI dispatch, auth sessions, cloud/web/media/PDF extractors, all 5 [Flet](https://flet.dev) `1.1.4` GUI views, and [Playwright](https://playwright.dev) E2E helpers. Nine concrete post-mortems (3 Critical, 5 High, 1 Medium) were identified alongside 3 existing live bugs/stubs. Dominant systemic themes are: (1) frozen-bundle path and startup assumptions inherited from `--onefile` [PyInstaller](https://pyinstaller.org) builds, (2) duplicated modal/async/error-handling glue across GUI views bypassing `PipelineCoordinator` and `FriendlyErrorTranslator`, and (3) silent empty/placeholder fallbacks at external boundaries (network failures, captionless media, scanned PDFs, and cloud-only files).

---

## Observed Current Bugs & Stubs (Separate from Future Fragilities)

While inspecting the production modules for Stage B, three existing defects were observed and must be resolved directly in Capability 39:

1. **Fake media transcript stub in [add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py):** `_on_extract_media_clicked._worker()` catches `Exception` and sets `transcript = f"Transcript extracted from {url}"`, staging synthetic text as if transcription succeeded.
2. **No-op YouTube caption check in [media.py](../../../src/notebookbridge/extractors/media.py):** `MediaTranscriptExtractor.extract_youtube_transcript()` executes `if '"captionTracks":' in html_body: pass` without parsing caption tracks, always returning `[Transcript unavailable ...]`.
3. **Duplicate dialog mounting in [add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py) and [settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py):** `_open_dialog()` calls both `pg.show_dialog(dlg)` and `pg.overlay.append(dlg)`, while `_close_dialog()` returns early after `pg.pop_dialog()` without removing `dlg` from `pg.overlay`.

---

## Post-Mortems

### 1. PM-39-01: `--onedir` Packaging Transition Breaking Release/Smoke Paths and Missing Runtime `docs/` Assets

**Severity:** Critical
**Component:** [packaging/notebookbridge.spec](../../../packaging/notebookbridge.spec), [.github/workflows/ci.yml](../../../.github/workflows/ci.yml), [.github/workflows/release.yml](../../../.github/workflows/release.yml), [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py), [src/notebookbridge/gui/desktop_installer.py](../../../src/notebookbridge/gui/desktop_installer.py)
**Fragility type:** Implicit ordering dependencies & Version-coupled assumptions

#### What happened

After switching [PyInstaller](https://pyinstaller.org) from `--onefile` to `--onedir` to eliminate slow temp extraction, CI `package-smoke` failed because `./dist/notebookbridge` was now a directory rather than an executable, [GitHub Actions](https://github.com/features/actions) `release.yml` failed on `cp dist/notebookbridge release_assets/...`, and packaged users clicking `Help` hit GitHub HTTPS fallback or missing local guide sections because `docs/` was never bundled into `Analysis.datas`.

#### The change that caused it

A developer replaced the single-file `EXE(...)` call in [notebookbridge.spec](../../../packaging/notebookbridge.spec) with `EXE(..., exclude_binaries=True)` + `COLLECT(..., name="notebookbridge")` to achieve ~2–3s cold desktop launch.

#### Why it broke

1. `ci.yml` lines 88–99 and `release.yml` lines 39–43 hardcode `./dist/notebookbridge` / `dist/notebookbridge.exe` as a flat file path instead of `./dist/notebookbridge/notebookbridge` (and archive/installer outputs).
2. `notebookbridge.spec` lines 34–35 include only `flet_datas + flet_web_datas + flet_desktop_datas` — omitting `docs/*.md` even though `HelpLinker.__init__()` checks `Path(sys._MEIPASS) / "docs"`.
3. `desktop_installer.py` lines 36–89 still default to `"NotebookLM Desktop"`, `"notebooklm-gui"`, and `"notebooklm-gui.exe"`, producing broken shortcuts when generating `.msi` / `.dmg` / `.desktop` definitions for `notebookbridge`.

#### How it was caught

CI `package-smoke` fails immediately when invoking `./dist/notebookbridge --help`, while missing `docs/` inside `_MEIPASS` would silently degrade `HelpLinker` to remote URLs unless tested in an isolated clean-room extracted archive probe.

#### Hardening suggestions

1. Bundle `docs/*.md` (and `docs/HELP_GUI.md`) into `datas` in [notebookbridge.spec](../../../packaging/notebookbridge.spec) so `Path(sys._MEIPASS) / "docs"` resolves offline inside `--onedir` builds.
2. Update `ci.yml` (`package-smoke`) to extract the `--onedir` bundle/installer into a clean temporary directory (no repo `.venv` or source tree in `PYTHONPATH`) and verify `--help`, `gui --smoke-check`, CLI fixture ingestion, and Playwright browser discovery.
3. Update `desktop_installer.py` defaults to `NotebookBridge` / `notebookbridge` / `notebookbridge-gui` and synchronize `release.yml` asset paths with `.msi`, `.dmg`, `.deb`, `.rpm`, and `.tar.gz`/`.zip` `--onedir` archives plus optional signing secret hooks.

---

### 2. PM-39-02: Missing System-Browser Channel Resolution and Stale `_MEIPASS` Browser Cache

**Severity:** High
**Component:** [src/notebookbridge/services/auth_sessions.py](../../../src/notebookbridge/services/auth_sessions.py), [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py), [src/notebookbridge/adapters/cloud_storage.py](../../../src/notebookbridge/adapters/cloud_storage.py)
**Fragility type:** Version-coupled assumptions & Load-bearing defaults

#### What happened

Users installing the standalone `--onedir` desktop app on Windows and macOS clicked `Sign In` for [Google NotebookLM](https://notebooklm.google.com) or [Google Drive](https://drive.google.com) and received an immediate `Executable doesn't exist at ...\_MEI...\ms-playwright\chromium-...` error even though Microsoft Edge or Google Chrome was already installed on the machine.

#### The change that caused it

The app was packaged with `--onedir` without bundling a 300 MB Chromium binary inside the installer, relying on [Playwright](https://playwright.dev) at runtime to launch a login window.

#### Why it broke

`AuthSessionManager.authenticate_browser_provider()` (`auth_sessions.py` line 458), `PlaywrightNotebookLMGateway._get_page()` (`playwright_gateway.py` line 604), and `CloudDriveBrowserService._browse_via_playwright_profile()` (`cloud_storage.py` line 752) all call `chromium.launch_persistent_context(user_data_dir=..., ...)` without `channel=` resolution or an explicit persistent `PLAYWRIGHT_BROWSERS_PATH` outside `_MEIPASS`. When Playwright runs frozen, it looks for bundled browsers relative to the executable/package directory unless `PLAYWRIGHT_BROWSERS_PATH` or `channel="msedge"` / `channel="chrome"` is supplied.

#### How it was caught

Standard unit tests pass because they inject `context_factory` / `page_factory` or run inside CI where `uv run playwright install chromium` already populated `~/.cache/ms-playwright`. Only a clean-room packaged probe with `PLAYWRIGHT_BROWSERS_PATH` unset/empty catches this failure.

#### Hardening suggestions

1. Introduce a shared `BrowserRuntimeResolver` helper used by `AuthSessionManager`, `PlaywrightNotebookLMGateway`, and `CloudDriveBrowserService`: resolve persistent cache under `platformdirs.user_cache_dir("NotebookBridge") / "ms-playwright"`, probe installed system `msedge` / `chrome` channels first (platform-ordered), then cached Playwright Chromium, and fall back to a guided 1-click JIT `playwright install chromium` installer flow when none exist.
2. Add a frozen-binary smoke test asserting Playwright browser discovery sets/reads outside `_MEIPASS`.

---

### 3. PM-39-03: Top-Level Heavy Imports Defeating CLI `--help` and Desktop Launch Latency Budgets

**Severity:** High
**Component:** [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py), [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py), [src/notebookbridge/gui/views/add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py)
**Fragility type:** Implicit ordering dependencies

#### What happened

Adding OCR, media transcription (`faster-whisper` / `pytesseract`), or [Flet](https://flet.dev) view dependencies caused `notebookbridge --help` to take 4–7 seconds on cold Windows start and desktop GUI launch to exceed 5 seconds before any window painted.

#### The change that caused it

A developer added a direct top-level import of a new extractor/service (such as a transcription waterfall service or GUI control) in `src/notebookbridge/cli/__init__.py` or `universal_app.py` to support a new `--ingestion-mode` flag or wizard panel.

#### Why it broke

`cli/__init__.py` lines 19–61 already import `httpx`, `ObsidianExporter` (`bs4`, `yaml`), `ConsolidationService`, `SingleNotebookCompactionEngine`, `MultiNotebookConsolidationEngine`, `NotebookSyncCoordinator`, `SourceLibraryService`, and `DiagnosticExporter` unconditionally at module import time—even when executing `notebookbridge --help`. Similarly, `universal_app.py` lines 21–54 eagerly import `OCREngineAdapter` (`PIL`), `PlaywrightNotebookLMGateway`, `CompositeDocumentParser` (`pdfplumber`, `python-docx`, `python-pptx`, `openpyxl`), and all 5 view modules before `ft.app()` opens the window.

#### How it was caught

Unit tests import modules once per [pytest](https://docs.pytest.org) session, masking cold-process startup time; only fresh subprocess timing gates (`--help < 1.5s`, `gui --smoke-check < 3.0s`) and static AST import checks expose regressions.

#### Hardening suggestions

1. Defer heavy service/adapter imports in `cli/__init__.py` into subcommand handlers (`handle_consolidate`, `handle_pull`, `handle_library`, etc.) so `build_parser()` and `--help` import only stdlib + lightweight domain constants.
2. Defer `CompositeDocumentParser`, `OCREngineAdapter`, `PlaywrightNotebookLMGateway`, and non-initial views lazily inside `NotebookBridgeUniversalApp` until first view mount or worker call.
3. Enforce cold-subprocess timing and banned top-level heavy import AST checks in [scripts/validate_all.sh](../../../scripts/validate_all.sh).

---

### 4. PM-39-04: Duplicate `show_dialog` + `page.overlay.append` Modal Leaks and ESC State Drift

**Severity:** Critical
**Component:** [src/notebookbridge/gui/views/add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py), [src/notebookbridge/gui/views/settings_tools.py](../../../src/notebookbridge/gui/views/settings_tools.py), [src/notebookbridge/gui/views/source_library.py](../../../src/notebookbridge/gui/views/source_library.py), [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py)
**Fragility type:** Semantic coupling through shared mutable state

#### What happened

Clicking `Cancel`, `Done`, or pressing `ESC` on `Review Staged Sources`, `Browse Cloud Drives`, or `Metadata Audit` closed the visible modal once, then subsequent clicks failed to open the dialog or left a dark scrim / phantom `AlertDialog` blocking the entire window.

#### The change that caused it

A developer added a new modal (e.g., `Discover Similar` preview checklist or `Connected Apps` notebook picker) using the copy-pasted `_open_dialog` / `_close_dialog` pattern from `add_sync_wizard.py` or `settings_tools.py`.

#### Why it broke

`add_sync_wizard.py` lines 810–833 and `settings_tools.py` lines 226–250 both call `pg.show_dialog(dlg)` **and** `pg.overlay.append(dlg)`, duplicating the dialog reference in Flet `1.1.4`’s overlay stack. Meanwhile `_close_dialog(dlg)` executes `popped = pg.pop_dialog(); if popped is not None: return`, skipping `pg.overlay.remove(dlg)` and `pg.update()`. Furthermore, pressing `ESC` triggers Flet's native dismiss without running `_close_review_staged_dialog()` (`add_sync_wizard.py` line 1215), leaving `_active_review_dialog` and `_review_dialog_container` pointing at an unmounted dialog.

#### How it was caught

Headless unit tests mock `page.overlay` or call `_close_review_staged_dialog()` directly; only real [Playwright](https://playwright.dev) E2E tests checking `ESC` key dismissal and asserting `len(page.overlay) == 0` / zero active dialog semantic nodes catch the leak.

#### Hardening suggestions

1. Centralize `open_dialog(dlg, on_dismiss=...)` and `close_dialog(dlg)` on `NotebookBridgeUniversalApp` using Flet `1.1.4` `page.show_dialog(dlg)` / `page.pop_dialog()` exclusively (never double-appending to `page.overlay`), wiring `dlg.on_dismiss` to clean view-local dialog references.
2. Ban direct `page.overlay.append` and `page.show_dialog` calls outside `universal_app.py` via the static UX/Flet AST gate in [scripts/validate_all.sh](../../../scripts/validate_all.sh).

---

### 5. PM-39-05: Synchronous UI-Thread Cloud/Auth Calls and Unvirtualized 1,000-Item Stage Lists

**Severity:** High
**Component:** [src/notebookbridge/gui/views/add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py), [src/notebookbridge/gui/views/source_library.py](../../../src/notebookbridge/gui/views/source_library.py), [src/notebookbridge/services/auth_sessions.py](../../../src/notebookbridge/services/auth_sessions.py)
**Fragility type:** Non-atomic compound operations & Assumptions baked into data transformations

#### What happened

1. Double-clicking `Load Root Folder`, `Sign In`, or `Pull` while a remote request was in flight spawned concurrent Playwright contexts against the same provider profile directory, crashing with Chromium `SingletonLock` contention or leaving `ProgressBar` spinning indefinitely.
2. Staging 1,000 documents from a folder or bookmark export froze the GUI for several seconds while building 1,000+ uncollapsed `ft.Checkbox` + `ft.Row` widgets inside a plain `ft.Column`.

#### The change that caused it

A user clicked `Browse Cloud Drives` -> `Load Root Folder` or staged a large documentation directory containing 1,000 Markdown/PDF files.

#### Why it broke

1. `add_sync_wizard.py` `_on_open_cloud_browser_clicked._load_folder` (line 1627), `_on_open_connected_pull_modal._preview_pull` / `_pull_and_stage` (lines 2004, 2024), and `auth_sessions._execute_signin_flow` (line 592) execute blocking I/O synchronously inside click callbacks rather than disabling the CTA and dispatching through `coordinator.run_background_task(..., page=page)`.
2. `_build_candidate_list_content` (line 1107) and `SourceLibraryView` build flat widget lists for every item (`items.append(chk)` in an eager `ft.Column`), exceeding layout budgets at 1,000+ items and lacking `scroll=ft.ScrollMode.ALWAYS`.

#### How it was caught

Small 3-file fixtures complete in milliseconds; only in-flight button-lock E2E tests and a 1,000-item scale benchmark (`< 1.0s` render/filter) expose the freeze and re-entrancy race.

#### Hardening suggestions

1. Route all network/Playwright/disk actions in `AddSyncWizardView`, `SourceLibraryView`, `CompactNotebookView`, `MergeNotebooksView`, `SettingsToolsView`, and `auth_sessions.py` through `coordinator.run_background_task` with explicit in-flight button disable guards and terminal `ProgressBar(value=0.0, visible=False)` resets.
2. Group staged sources by origin in collapsible `ExpansionTile` containers (collapsed by default when total items `> 20`) and paginate/virtualize (`ft.ListView` / windowed slice) when rendering 500–1,000+ items, with `scroll=ft.ScrollMode.ALWAYS`.

---

### 6. PM-39-06: Bookmark Default-Unselected Change Breaking CLI `--bookmarks` Consolidation

**Severity:** High
**Component:** [src/notebookbridge/gui/bookmark_wizard.py](../../../src/notebookbridge/gui/bookmark_wizard.py), [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py), [src/notebookbridge/gui/views/add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py)
**Fragility type:** Load-bearing defaults & Semantic coupling

#### What happened

After changing browser bookmark import to default all items to unselected (`selected=False`) so GUI users don't accidentally crawl 500 personal bookmarks, running `notebookbridge consolidate --bookmarks my_bookmarks.html` silently consolidated `0` documents.

#### The change that caused it

A developer changed `BookmarkSelectionItem.selected: bool = False` and `selected=False` inside `load_bookmark_checklist()` in `bookmark_wizard.py` (lines 42 and 387) to satisfy the GUI UX requirement.

#### Why it broke

`cli/__init__.py:_load_selected_bookmarks()` (line 927) calls `bm_mod.get_selected_bookmarks(bm_mod.load_bookmark_checklist(bm_path))`, silently relying on `load_bookmark_checklist()` returning every bookmark pre-selected (`selected=True`). Additionally, `BookmarkImporter.parse_html_bookmarks()` (lines 74–85) walks only to the nearest `<H3>` sibling (`break` after first match), discarding parent folder hierarchy paths (e.g., `"Work / Engineering / AI"`) needed for recursive folder checkboxes.

#### How it was caught

GUI E2E tests pass because the GUI user explicitly checks folders; existing CLI `--bookmarks` BDD tests fail only if run in the full suite or if the developer forgot to check callers of `load_bookmark_checklist`.

#### Hardening suggestions

1. Add an explicit `default_selected: bool = False` parameter to `load_bookmark_checklist(source, *, default_selected: bool = False)` and update `cli/__init__.py:_load_selected_bookmarks()` to pass `default_selected=True` (or respect explicit CLI behavior while keeping GUI unselected by default).
2. Enhance `BookmarkImporter` (`parse_html_bookmarks` and `parse_json_bookmarks`) to preserve slash-delimited nested folder paths (`folder_path`, e.g., `"Work/AI"`) and update `toggle_folder()` to toggle all descendant folders recursively.

---

### 7. PM-39-07: Legacy `ImportExportView` and `HelpLinker` Anchor Drift After `UC-*` Purge

**Severity:** Medium
**Component:** [src/notebookbridge/gui/views/import_export.py](../../../src/notebookbridge/gui/views/import_export.py), [src/notebookbridge/gui/help_linker.py](../../../src/notebookbridge/gui/help_linker.py), [docs/USE_CASES_GUI.md](../../../docs/USE_CASES_GUI.md), [docs/USER_GUIDE.md](../../../docs/USER_GUIDE.md)
**Fragility type:** Stringly-typed contracts

#### What happened

When legacy `UC-1`/`UC-2`/`UC-3` and `ST-*` prefixes were removed from `docs/USE_CASES_GUI.md` and `docs/USER_GUIDE.md`, clicking `Help` or `(i)` tooltips in the GUI opened `"No detailed documentation section found for topic ..."` because `HelpLinker.TOPIC_TARGETS` still pointed at `#uc1-import-export`, `#uc2-compact`, and `#uc3-merge`.

#### The change that caused it

Documentation cleanup purged `UC-*` / `ST-*` headings in `docs/USE_CASES_GUI.md` without updating `HelpLinker.TOPIC_TARGETS` / `TOPIC_ANCHORS` or `ImportExportView.SOURCE_TYPES`.

#### Why it broke

`help_linker.py` lines 76–134 bind legacy keys (`UC1_IMPORT_EXPORT`, `"Compact a Notebook"`) to `("USE_CASES_GUI.md", "uc1-import-export")` and `("USE_CASES_GUI.md", "uc2-compact")`, while `open_topic()` writes a fixed non-unique temp path (`notebookbridge_help_{anchor}.html`, TD-033). Meanwhile `import_export.py` lines 11–20 hardcode stale `SOURCE_TYPES` (`"Files & Folders"`, `"Existing Notebooks"`) that fail the static legacy-label AST guard once enforced.

#### How it was caught

`scripts/verify_docs_integrity.py` checks Markdown links between docs, not Python string literals inside `HelpLinker.TOPIC_TARGETS`. Only a BDD test verifying every `HelpTopic` and `(i)` icon resolves a real non-empty section in `docs/` catches the mismatch.

#### Hardening suggestions

1. Point `HelpLinker` primary topics to `HELP_GUI.md` / updated `USE_CASES_GUI.md` & `USER_GUIDE.md` plain-English anchors (keeping legacy aliases mapped cleanly to valid existing sections), and use `tempfile.NamedTemporaryFile(delete=False, suffix=".html")` per TD-033.
2. Add a Gherkin BDD test verifying every `HelpTopic` and view `(i)` tooltip key resolves a real non-empty Markdown section.

---

### 8. PM-39-08: Silent Media/Crawl Stubs, Swallowed Network Errors, and 0-Text PDFs / OneDrive Placeholders

**Severity:** Critical
**Component:** [src/notebookbridge/extractors/recursive_url_crawler.py](../../../src/notebookbridge/extractors/recursive_url_crawler.py), [src/notebookbridge/extractors/media.py](../../../src/notebookbridge/extractors/media.py), [src/notebookbridge/extractors/parsers.py](../../../src/notebookbridge/extractors/parsers.py), [src/notebookbridge/gui/views/add_sync_wizard.py](../../../src/notebookbridge/gui/views/add_sync_wizard.py)
**Fragility type:** Coincidental correctness & Silent error swallowing

#### What happened

1. Crawling an unreachable domain (`https://foo.bar/`), an HTTP 403/404 page, or a `robots.txt`-disallowed URL displayed `[OK] Crawled web resources from https://foo.bar/ (0 candidate(s) added).` instead of an actionable error banner.
2. Staging a scanned 0-text PDF produced an empty `SourceDocument` with no OCR attempt, and staging an un-hydrated OneDrive cloud-only placeholder silently staged 0 bytes or raised an unhandled OS timeout.
3. Staging a YouTube video without captions silently inserted fake stub text or failed without offering JIT Google transcription or `faster-whisper` fallback.

#### The change that caused it

A non-technical user staged real-world files and web URLs rather than clean synthetic UTF-8 text fixtures.

#### Why it broke

1. `RecursiveUrlCrawler._default_fetcher()` (`recursive_url_crawler.py` lines 167–180) catches `httpx.HTTPError` / `OSError` and returns `None`, and `crawl()` silently returns `[]` when the seed URL fails, so `_on_crawl_web_clicked` emits `[OK] ... (0 candidate(s) added).`! And when `policy.can_fetch(seed)` is `False`, `crawl()` raises `"No valid HTTP/HTTPS seed URLs provided"` instead of a distinct `robots.txt` disallowed message.
2. `PDFParser.parse()` (`parsers.py` lines 599–607) extracts text via `pdfplumber` and returns empty content if pages contain only scanned raster images, never invoking `OCREngineAdapter`.
3. Local folder scanning (`add_sync_wizard.py`, `universal_app.py`) calls `Path.read_text()` / `parser.parse()` without checking Windows/macOS cloud placeholder attributes (`FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS` / `0`-byte sparse files) or reporting skipped placeholders.

#### How it was caught

Existing mock tests pass `"https://example.com"` with injectable stub fetchers and text-based PDFs; only an external-boundary fault-injection E2E matrix (DNS failure, HTTP 403/404/429/500, `robots.txt` disallow, 0-text scanned PDF, OneDrive placeholder, captionless media) triggers these paths.

#### Hardening suggestions

1. Teach `RecursiveUrlCrawler` (or structured `CrawlOutcome` wrapper) to distinguish DNS/transport failures, HTTP 4xx/5xx status codes, and `robots.txt` disallowance, raising structured `NetworkError` / `ValidationError` translated by `FriendlyErrorTranslator` whenever `0` pages succeed.
2. Wire `PDFParser` / `CompositeDocumentParser` with optional `ocr_fallback: OCREngineAdapter` so 0-text pages render to images and run [Tesseract](https://github.com/tesseract-ocr/tesseract) OCR automatically (recording OCR fallback notice when JIT auth is skipped).
3. Add cross-platform OneDrive cloud placeholder detection (`is_cloud_only_placeholder` / `hydrate_cloud_placeholder`) that pauses/prompts `Download & Retry` hydration or lists skipped cloud-only files clearly.
4. Replace `_on_extract_media_clicked` stub with the 4-tier **Transcription Waterfall** service (`MediaTranscriptionWaterfall`) unifying `## Description` + `## Transcript` and recording a **JIT Fallback Notice** whenever local STT/OCR runs in place of Google sign-in.

---

### 9. PM-39-09: E2E Helper Signatures Coupled to Retired Labels and Pre-Populated Config

**Severity:** High
**Component:** [tests/e2e/gui/flet_helpers.py](../../../tests/e2e/gui/flet_helpers.py), [tests/e2e/gui/test_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_gui_playwright_browser_e2e.py), [tests/e2e/gui/test_gui_full_matrix_e2e.py](../../../tests/e2e/gui/test_gui_full_matrix_e2e.py)
**Fragility type:** Stringly-typed contracts & Coincidental correctness

#### What happened

Removing `Scan Path`, renaming `Seed Web URL` -> `URL`, renaming `[? Guide]` -> `Help`, and changing `Import, Process & Export` references broke the Playwright E2E suite, while cold-start onboarding regressions in Screen 1 slipped past because existing E2E scenarios ran `Complete Setup` on Settings before visiting Screen 1.

#### The change that caused it

Capability 39 updated UI labels across `AddSyncWizardView` and `NotebookBridgeUniversalApp` for non-technical clarity.

#### Why it broke

`flet_helpers.py` line 21 maps `_WORKSPACE_SIGNATURES["Import, Process & Export"] = "Add & Sync Sources"`, and `test_gui_playwright_browser_e2e.py` lines 89, 157, and 163 explicitly click `"Import, Process & Export"` and `"Scan Path"`, while always completing Settings Setup first.

#### How it was caught

Running `uv run pytest -m gui_e2e` catches broken selectors immediately, whereas cold-start persona gaps only show up when a dedicated scenario starts with zero `config.json` and exercises Screen 1–3 directly.

#### Hardening suggestions

1. Update `flet_helpers.py` and Tier 2 E2E suites in lockstep with Capability 39 UI labels (`Add & Sync Sources`, `Select Files`, `Select Folder`, `URL`, `Help`), enforcing real user clicks, `bounding_box()` checks, and `0` overlay assertions.
2. Add a dedicated cold-start "non-technical user" Playwright E2E journey starting with zero `config.json` and zero Settings pre-setup alongside the external-boundary fault-injection matrix and `1280x720` Light/Dark screenshot inspection.

---

## Themes and Recommendations

1. **Single Shared Infrastructure Over Per-View Copies:** Centralize dialog open/close/ESC handling (`NotebookBridgeUniversalApp`), browser channel/cache resolution (`BrowserRuntimeResolver`), async worker guards (`PipelineCoordinator`), and error translation (`FriendlyErrorTranslator`) so no view can drift or swallow exceptions silently.
2. **External-Boundary Honesty:** Every boundary (DNS/HTTP, `robots.txt`, scanned PDFs, OneDrive placeholders, captionless media, missing Chromium) must return structured outcomes or plain-English `[ERROR]` + `[NEXT STEP]` guidance—never fake stubs or `[OK] ... (0 candidate(s) added)`.
3. **Static & Cold-Start CI Gates:** Pair `--onedir` functional clean-room probes (`package-smoke`) with static AST UX/import checks and cold-subprocess timing budgets in [scripts/validate_all.sh](../../../scripts/validate_all.sh).

---

## Deferred Medium/Low Tech Debt

Logged to [docs/backlog/tech-debt-register.md](../../backlog/tech-debt-register.md):
- `TD-039` (Low / P3): Provision paid EV/OV Windows Authenticode and Apple Developer ID notarization certificates (optional CI secret hooks delivered in Feature 39.1; certificate procurement excluded from Capability 39).
- `TD-040` (Low / P3): Add streaming SAX parser for `BookmarkImporter` to handle extreme `50,000+` bookmark exports with constant memory.
- `TD-041` (Low / P3): Extend the static Flet AST anti-pattern gate to inspect any future custom `ft.Control` subclasses introduced outside `views/`.

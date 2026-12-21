# EGM Design Specification: Capability 40 — Windows App, Ingestion Fidelity & GUI Hardening

**Date:** 2026-12-20
**Status:** Stage C Draft (Pending Read-Only UX/Flet Goldfish Check & Docs-Only Review PR)
**UX Contract:** [2026-12-20-cap40-ux-contract.md](2026-12-20-cap40-ux-contract.md) (`Status: UX APPROVED (2026-12-20)`)
**Pre-Mortem Report:** `.scratch/pre-mortem-cap40.md` *(local gitignored working artifact)*
**GitHub Issues:** `#16`, `#18`, `#19` (`#17` fixed in PR #20, awaiting nightly CI verification)

## Table of Contents

- [Capability Definition & Acceptance Criteria](#capability-definition--acceptance-criteria)
- [Features & WSJF Breakdown](#features--wsjf-breakdown)
- [Module Boundaries & Architecture](#module-boundaries--architecture)
- [Complete Finding-to-Feature Traceability Matrix](#complete-finding-to-feature-traceability-matrix)
- [Pre-Mortem Hardening Integration](#pre-mortem-hardening-integration)
- [UX Contract Alignment (Flet 1.1.4)](#ux-contract-alignment-flet-114)
- [Automated Verification & Testing Mandate](#automated-verification--testing-mandate)

## Capability Definition & Acceptance Criteria

- **Capability 40:** *Windows App, Ingestion Fidelity & GUI Hardening*
- **Capability AC:** *Desktop users on Windows, macOS, and Linux open [NotebookBridge](../../../README.md) with zero [Flet](https://flet.dev) `1.1.4` runtime API errors, inspect full extracted source content (never silently truncated to 280 characters) with low-yield PDF raw-upload guidance, recover gracefully from legacy `.doc` files and OneDrive cloud-only placeholders off the UI thread, sign in through their real default system browser without automation blocks, experience WCAG AA Dark/Light mode parity across all five views with unique accessibility semantics and zero static AST violations, and verify every finding through 100% Gherkin BDD + [Playwright](https://playwright.dev) E2E persistence gates.*

## Features & WSJF Breakdown

| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |
| :---: | :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | **40.2** Full Source Content, NotebookLM-Parity Extraction Fidelity & Low-Yield PDF Guard | Preserve full `"content"` separately from `[:280]` `"content_preview"` across all producers/consumers; match [Google NotebookLM](https://notebooklm.google.com) extraction fidelity across PDF (tables, outline, 200+ DPI preprocessed OCR), DOCX (headers/footers, footnotes, lists, inline emphasis, links, image captions), PPTX (speaker notes, grouped shapes, chart labels), XLSX (comments, uncalculated-formula & hidden-sheet warnings), and podcast/video (`<podcast:transcript>`, paragraph/speaker/timestamp structure, HTML show notes); attach `extraction_quality`/`fidelity_warnings` metadata with raw-PDF/URL passthrough; enforce typed candidate contract | [cap40_pdf_preview_and_low_yield_guard.feature](../../../tests/features/sources_discovery/cap40_pdf_preview_and_low_yield_guard.feature) | 10 | 2 | **5.00** | Planned |
| 2 | **40.1** `.doc` Magic-Byte Routing & Off-Thread OneDrive Hydration | Sniff OLE2 vs ZIP magic bytes before calling `python-docx`, emit actionable legacy `.doc` skip cards, and run cancellable bounded OneDrive hydration off the UI thread | [cap40_doc_and_onedrive_hydration.feature](../../../tests/features/sources_discovery/cap40_doc_and_onedrive_hydration.feature) | 9 | 2 | **4.50** | Planned |
| 3 | **40.4** Flet `1.1.4` API Compliance, Headless Services & AST Gate Zero | Replace removed Flet APIs, wrap non-supporting controls in `ft.Semantics`, clear all 10 `scripts/audit_ux_patterns.py` violations, harden `config.json` cold-start & modal stack, and clamp `set_status_bar()` | [cap40_flet_api_and_service_boundaries.feature](../../../tests/features/core_domain/cap40_flet_api_and_service_boundaries.feature) | 10 | 3 | **3.33** | Planned |
| 4 | **40.3** Windows Default Browser (`UserChoice`) & Non-Automated Sign-In | Detect Windows `UserChoice` `ProgId`, expose `preferred_browser` (`auto`/`chrome`/`msedge`), drop Linux sandbox flags on desktop OSes, and launch real browser subprocess with clean cancel/shutdown | [cap40_browser_runtime_selection.feature](../../../tests/features/security_resilience/cap40_browser_runtime_selection.feature) | 9 | 3 | **3.00** | Planned |
| 5 | **40.5** All-View GUI Hardening, Dark Mode Contrast, Resets & Live E2E Parity | Migrate ~65+ light-mode tokens to `get_semantic_palette(is_dark)`, enforce cross-notebook resets, fix stale `StateDiagnosticsWorkspace` E2E import, harden all 5 views, and pass strict snapshot + Vision Goldfish gates | [cap40_gui_hardening_and_e2e_parity.feature](../../../tests/features/e2e/cap40_gui_hardening_and_e2e_parity.feature) | 10 | 4 | **2.50** | Planned |

## Module Boundaries & Architecture

All new helpers follow `modern-python` typing compatible with [ty](https://docs.astral.sh/ty/) and [Ruff](https://docs.astral.sh/ruff/), emit ASCII-only stdout on Windows `cp1252`, and avoid direct filesystem I/O inside `src/notebookbridge/gui/views/`:

- **Ingestion & Content Contract ([src/notebookbridge/extractors/parsers.py](../../../src/notebookbridge/extractors/parsers.py), [src/notebookbridge/extractors/media.py](../../../src/notebookbridge/extractors/media.py), [src/notebookbridge/services/transcription_waterfall.py](../../../src/notebookbridge/services/transcription_waterfall.py), [src/notebookbridge/utils/cloud_placeholders.py](../../../src/notebookbridge/utils/cloud_placeholders.py)):**
  - `DocxParser` sniffs the first 8 stream bytes (`D0 CF 11 E0 A1 B1 1A E1` OLE2 vs `50 4B 03 04` ZIP vs `b""`) and rewinds before parsing. Raises `LegacyDocumentFormatError` (subclass of `UnsupportedFormatError`) on OLE2 instead of `DocumentCorruptedError`. Extracts **headers/footers, footnotes/endnotes, hyperlinks, bullet/numbered list markers, inline bold/italic/code runs**, and **embedded image alt-text/captions** without silently dropping structural context.
  - `PptxParser` extracts **speaker notes** (`slide.notes_slide.notes_text_frame`), **recursively traverses grouped shapes**, and captures **chart titles/data labels** alongside slide text and Markdown tables.
  - `XlsxParser` flags **uncalculated formula cells** (`data_only=True` yielding `None` when a formula exists), extracts **cell comments/notes**, and records skipped hidden sheets in metadata.
  - `PDFParser` adds per-page low-yield OCR fallback (`< 80` non-whitespace chars with images) using `ImagePreprocessingOptions()` at 200+ DPI, extracts **embedded tables via `page.extract_tables()` as Markdown tables** and **PDF outline/bookmark headings & annotations**, attaches `char_count`, `page_count`, `chars_per_page`, `low_yield_warning`, and `fidelity_warnings`, and offers **raw-PDF passthrough** when local extraction cannot match native NotebookLM ingestion.
  - `MediaTranscriptExtractor` and `MediaTranscriptionWaterfall` parse **Podcasting 2.0 `<podcast:transcript>` tags** (VTT/SRT/JSON/TXT), preserve **rich HTML structure** in RSS show notes, preserve **paragraph boundaries, speaker labels, and optional timestamps** in YouTube/Vimeo/podcast transcripts (never collapsing cues into a single wall of text), surface explicit `transcription_tier` / `auto_generated_captions` / `jit_fallback_notice` metadata, and support **direct source URL passthrough** to NotebookLM.
  - `hydrate_cloud_placeholder()` accepts cooperative `cancel_event`, `progress_callback`, and batch deadline without spawning unbounded `ThreadPoolExecutor` instances per file.
  - Shared headless helper `build_candidate_dict(...)` enforces explicit full `"content"` alongside derived `[:280]` `"content_preview"` and `extraction_quality` / `fidelity_warnings`.
- **Browser Runtime & Auth ([src/notebookbridge/services/browser_runtime.py](../../../src/notebookbridge/services/browser_runtime.py), [src/notebookbridge/services/auth_sessions.py](../../../src/notebookbridge/services/auth_sessions.py), [src/notebookbridge/adapters/dynamic_scraper.py](../../../src/notebookbridge/adapters/dynamic_scraper.py)):**
  - `detect_os_default_browser()` reads Windows `HKCU\Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice` `ProgId` via injectable reader (`ChromeHTML*` -> `("chrome", "msedge")`, `MSEdgeHTM*` -> `("msedge", "chrome")`, fallback `("chrome", "msedge")`).
  - `build_default_launch_args(platform_name)` strips Linux-only `--disable-setuid-sandbox` on `win32` and `darwin`.
  - Interactive sign-in launches the real Chrome/Edge executable via `subprocess.Popen` with dedicated `--user-data-dir`, guarded by a single-flight `_is_authenticating` lock and deterministic `terminate()`/`wait()`/`clean_stale_locks()` cleanup on Cancel, Timeout, or shutdown.
- **GUI Shared Primitives ([src/notebookbridge/gui/theme.py](../../../src/notebookbridge/gui/theme.py), [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py)):**
  - `with_semantics(label: str, control: ft.Control) -> ft.Semantics` centralizes Flet `1.1.4` accessibility wrapping (`R8-01`).
  - `build_light_theme()` / `build_dark_theme()` add `ft.ScrollbarTheme(thumb_visibility=True)` so `960x640` scrollbars stay visible.
  - `apply_theme_mode()` immediately re-syncs `_sync_reauth_banner()` and `_sync_error_banner()` (`R2-09`).
  - `set_status_bar()` normalizes `> 1.0` ratios via `/ 100.0`, clamps to `[0.0, 1.0]`, and sets `visible=False` at idle `0.0` (`R5-03`).
  - Ordered modal stack (`list[ft.AlertDialog]`) replaces `set[int]` (`R5-02`).
  - `universal_app.py` owns the single shared `ft.FilePicker()` (`add_sync_wizard.py:971` removed) and dispatches `ft.Clipboard()` via `page.services.append(...)` (`R2-02`) and `ft.UrlLauncher().launch_url()` (`R2-01`).
- **View Monolith Service Extractions ([src/notebookbridge/gui/views/](../../../src/notebookbridge/gui/views/)):**
  - Move the remaining 9 direct synchronous filesystem calls (`iterdir`, `read_text`, `write_text`) out of `add_sync_wizard.py`, `compact_notebook.py`, `merge_notebooks.py`, and `source_library.py` into headless service methods (`SourceLibraryService` / `NotebookSyncCoordinator` / `DocumentPipeline`) so `scripts/audit_ux_patterns.py` reports **0 violations**.

## Complete Finding-to-Feature Traceability Matrix

Every finding listed in `.scratch/handoff-cap40-stage-b.md` *(local gitignored working artifact)* is assigned to a specific Feature and automated Gherkin scenario:

| Source / Round | Finding IDs | Target Feature |
| :--- | :--- | :--- |
| **GitHub Issues** | `#16` | **40.1** |
| **GitHub Issues** | `#18` | **40.2** |
| **GitHub Issues** | `#19` | **40.3** |
| **GitHub Issues** | `#17` (PR #20 merged, nightly verify) | **40.5** |
| **Round 1** | `NF-01` | **40.1** |
| **Round 1** | `F-03`, `F-04`, `F-08`, `NF-06`, `NF-07` | **40.4** |
| **Round 1** | `F-01`, `F-02`, `F-05`, `F-06`, `F-07`, `F-09`, `NF-02`, `NF-03`, `NF-04`, `NF-05` | **40.5** |
| **Round 2** | `R2-01`, `R2-02`, `R2-06`, `R2-07` | **40.4** |
| **Round 2** | `R2-03`, `R2-04`, `R2-05`, `R2-08`, `R2-09`, `R2-10` | **40.5** |
| **Round 3** | `R3-02` | **40.2** & **40.5** |
| **Round 3** | `R3-07`, `R3-08` | **40.3** |
| **Round 3** | `R3-01`, `R3-03`, `R3-04`, `R3-05`, `R3-06`, `R3-09`, `R3-10` | **40.5** |
| **Round 4** | `R4-01`, `R4-04` | **40.2** |
| **Round 4** | `R4-02`, `R4-03`, `R4-05`, `R4-06`, `R4-07`, `R4-08` | **40.5** |
| **Round 5** | `R5-01`, `R5-02`, `R5-03`, `R5-05`, `R5-06` | **40.4** |
| **Round 5** | `R5-04`, `R5-07` | **40.5** |
| **Round 6** | `R6-01`, `R6-02`, `R6-03`, `R6-04`, `R6-05`, `R6-06`, `R6-07` | **40.5** |
| **Round 7** | `R7-04` | **40.2** |
| **Round 7** | `R7-01`, `R7-02`, `R7-03`, `R7-05` | **40.5** |
| **Round 8** | `R8-01`, `R8-02`, `R8-03` | **40.4** |
| **Round 8** | `R8-04` (`tests/e2e/gui/test_gui_full_matrix_e2e.py:29, 398`) | **40.5** |
| **Static AST Gate** | `10` violations in `scripts/audit_ux_patterns.py` | **40.4** |

## Pre-Mortem Hardening Integration

| Pre-Mortem ID | Severity | Hardening Embedded in Cap 40 | Target Feature |
| :--- | :---: | :--- | :---: |
| **PM-1** (Silent 280-char producer drift) | Critical | Single `build_candidate_dict(...)` requiring explicit `content` + contract BDD test across all producers | **40.2** |
| **PM-2** (`0-100` vs `0.0-1.0` progress scale) | High | Normalize `> 1.0` -> `/ 100.0`, clamp `[0.0, 1.0]`, default `_set_status(..., progress: float = 0.0)` | **40.4** |
| **PM-3** (`ThreadPoolExecutor` hydration leak) | Critical | Cooperative `cancel_event`, batch deadline, and condition-based polling inside single coordinator worker | **40.1** |
| **PM-4** (Orphaned sign-in browser / `SingletonLock`) | High | Single-flight `_is_authenticating` lock + `try/finally` `terminate()`/`wait()` + `clean_stale_locks()` | **40.3** |
| **PM-5** (Extension-only `.doc` routing) | Medium | Stream magic-byte sniffing (`OLE2` vs `ZIP` vs `b""`) with `seek(0)` rewind before `python-docx` | **40.1** |
| **PM-6** (View I/O refactor breaking mocks) | High | Explicit service injection, remove `add_sync_wizard.py:971` fallback `ft.FilePicker()`, shared YAML strip helper | **40.4** |
| **PM-7** (Flet `1.1.4` kwarg `TypeError`) | High | `with_semantics(...)` wrapper, `ft.Container` bottom padding, bounded `ft.Container(width=880)` in dialogs | **40.4** |
| **PM-8** (Missed destructive checkbox resets) | Medium | Single `_reset_target_selection_state()` per view (`Compact`, `Merge`) on every target switch | **40.5** |

## UX Contract Alignment (Flet 1.1.4)

This spec adheres strictly to the locked contract in [2026-12-20-cap40-ux-contract.md](2026-12-20-cap40-ux-contract.md) (`1A`–`6A`):
- **Single contextual error banner** + demoted `OutlinedButton("Create GitHub Issue")` (`FilledButton` only on unexpected crashes).
- **Plain-English Copy Table** enforced verbatim (no `[OK]`/`[WARN]` tags, no `ContentLossGuardrail`, no `Preflight Health Check`, no `zero-PII`, no duplicate `"+ "` prefix, no stale `setup_completed=False` copy).
- **Unique `semantics_label` contract:** wrapped via `ft.Semantics(label=..., content=...)` for non-supporting Flet `1.1.4` classes; direct `semantics_label=` only on `ft.Checkbox`, `ft.ProgressBar`, and `ft.AlertDialog` (`R8-01`).
- **Scroll & Layout:** `ft.ScrollbarTheme(thumb_visibility=True)`, `ft.ScrollMode.ALWAYS`, `ft.Padding.all(24)` outer host / `ft.Padding.only(bottom=24)` bottom clearance on enclosing `ft.Container` (never `padding=` on `ft.Column`), `ft.Container(width=880)` inside `Source Preview` `ft.AlertDialog` (never `max_width=`).
- **Hostile Input & Service Resilience Mechanics (`40.4`):** atomic temp-file cloud backup with deterministic collision suffixing (`F-04`), `shutil.which("gh")` with `timeout=30.0` (`F-08`), redacted subprocess stderr before activity logging (`NF-06`), cold-start `AppConfig()` fallback coercing malformed `schema_version` to `2` (`R5-01`), and `html.escape(anchor, quote=True)` in `HelpLinker` (`R5-05`).
- **Focus Preservation:** `wiz_path_input` and `modal_review_staged` filter `TextField` remain mounted outside rebuilt containers (`R7-01`).

## Automated Verification & Testing Mandate

- **100% Gherkin BDD:** All tests use `.feature` files paired 1:1 with [pytest-bdd](https://pytest-bdd.readthedocs.io) `@scenario` step definitions (zero standalone `def test_*` functions).
- **Determinism:** Every created/modified test runs `uv run pytest -p randomly --count=5 <touched_tests>`.
- **Static Gates:** `uv run scripts/audit_ux_patterns.py` (**0 violations**), `uv run ty check`, `uv run ruff check . && uv run ruff format --check .`, and `uv run python scripts/verify_docs_integrity.py`.
- **GUI E2E & Vision Goldfish Gate:** Fix `tests/e2e/gui/test_gui_full_matrix_e2e.py:29, 398` (`R8-04`), run real click-through + persistence assertions across all Tier 1 Golden Journeys, and pass `uv run scripts/capture_gui_snapshots.py --strict` plus a read-only Vision Goldfish audit against `DESIGN.md` (`Operate` mode, `P0`–`P3` rubric).

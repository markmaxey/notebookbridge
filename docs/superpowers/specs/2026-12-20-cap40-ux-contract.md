# UX Specification: Capability 40 — Windows App, Ingestion Fidelity & GUI Hardening

**Date:** 2026-12-20
**Branch Baseline:** `chore/qa-skills-and-vision-gate` @ `cee3bd7`
**Mode:** `Operate` (task-completion utility — preserves existing layout identity, working copy, and out-of-scope controls per `PRODUCT.md` & `DESIGN.md`)
**Issues Covered:** `#16` (`.doc` & OneDrive hydration), `#18` (280-char PDF preview & low-yield guard), `#19` (Windows `UserChoice` default browser & non-automated sign-in); `#17` (PR #20 merged, awaiting nightly verification)
**Baseline Inputs:**
- `.scratch/gui-functional-audit-baseline.md` (local scratch — 194 event bindings / 38 action groups)
- `.scratch/gui-visual-audit-findings.md` (local scratch — Bucket 1A + confirmed populated defects + Bucket 2)
- `.scratch/open-issues-plan.md` (local scratch — `#16`, `#18`, `#19`, **10** live static AST violations in [scripts/audit_ux_patterns.py](../../../scripts/audit_ux_patterns.py))
- [PRODUCT.md](../../../PRODUCT.md) & [DESIGN.md](../../../DESIGN.md) ([src/notebookbridge/gui/theme.py](../../../src/notebookbridge/gui/theme.py))

## Table of Contents

- [1. Decisions Log](#1-decisions-log)
- [2. ASCII Wireframes (`1280x720` & `960x640`)](#2-ascii-wireframes-1280x720--960x640)
- [3. Control, Semantics & Reset Contract Table](#3-control-semantics--reset-contract-table)
- [4. Plain-English Copy Table](#4-plain-english-copy-table)
- [5. Hostile Input & OS Parity Matrix](#5-hostile-input--os-parity-matrix)
- [6. Approval Gate Stamp](#6-approval-gate-stamp)
- **Fresh Audit Baseline (2026-12-20):**
  - Round 1 (`ses_d69c9f6fcffe6nOOLuUVBECypP`): 16 NEW findings (`F-01`–`F-09`, `NF-01`–`NF-07`).
  - Round 2 (`ses_d69c7c860ffesLQ0Q56mLTzsbN`): 10 NEW findings (`R2-01`–`R2-10` — including **2 × P0 [Flet](https://flet.dev) `1.1.4` API breakages**: `Page.launch_url` & `page.services.register()`).
  - Round 3 (`ses_d69c614afffek1QCKvdBdmgiOY`): 10 NEW findings (`R3-01`–`R3-10` — **0 P0**, `3 P1`, `6 P2`, `1 P3`; confirmed `Dropdown.on_select`, `TextField.error`, `FilePicker` async awaits, and zero unguarded divisions are clean).
  - Round 4 (`ses_d69c4bddfffeYW40uw4RBGbAu5`): 8 NEW findings (`R4-01`–`R4-08` — **0 P0**, `3 P1`, `4 P2`, `1 P3`; confirmed `navigate_to_view`, `_on_cancel_crawl_clicked`, `create_reader_dialog`, `_on_refresh_clicked`, `apply_suggested_destination_name`, and `capture_gui_snapshots.py` are clean).
  - Round 5 (`ses_d69c37eeaffeh0oO58QHWUHccs`): 7 NEW findings (`R5-01`–`R5-07` — **0 P0**, `1 P1`, `3 P2`, `3 P3`; 8 helper modules verified completely clean: `theme.py`, `desktop_installer.py`, `wizard.py`, `bookmark_wizard.py`, `dashboard.py`, `diagnostics.py`, `targets.py`, `web_dashboard.py`).
  - Round 6 (`ses_d69c22209ffe0RixHdgj6dtkHF`): 7 NEW findings (`R6-01`–`R6-07` — **0 P0**, `2 P1`, `5 P2`; confirmed zero `ScrollMode.AUTO`/`ADAPTIVE` sites, zero late-binding `lambda` captures in `on_click`, and zero extra `subprocess`/`os.startfile` sites).
  - Round 7 (`ses_d69c109c5ffeWohaUhs3p6517n`): 5 NEW findings (`R7-01`–`R7-05` — **0 P0**, `1 P1`, `4 P2`; completed full line-range audit of all 5 view monoliths + all 8 helper modules + `universal_app.py`).
  - Round 8 (`ses_d69bff814ffevOkfPByJe6AcyM`): **0 new runtime defects in `src/notebookbridge/gui/`** (application code converged!). Caught **3 Flet `1.1.4` spec typos (`R8-01`–`R8-03`)** + **1 stale E2E import (`R8-04`: `tests/e2e/gui/test_gui_full_matrix_e2e.py:29, 398` → `notebookbridge.gui.workspaces.state_diagnostics`)**. All 4 patched below.

---

## 1. Decisions Log

All 6 `ux-grill` questions answered with recommended defaults (`1A–6A`):

| # | Decision Locked | Rejected Options (Do Not Reintroduce) |
| :--- | :--- | :--- |
| **1A** | **Single contextual error banner + demoted bug report CTA + persistent scrollbar theme + bottom padding:** Deduplicate global+inline error cards into one contextual banner. Demote `Create GitHub Issue` to `ft.OutlinedButton` for ordinary validation errors (`ft.FilledButton` reserved for unexpected crashes). Show inline `"Waiting for OneDrive to finish downloading <filename>..."` during `#16` hydration retries (executed **off the UI thread** via `coordinator.run_background_task`, never synchronous `suppress(OSError)` — **NF-01**). Because all 17 `ScrollMode.` sites in `src/notebookbridge/gui/` are **already** `ft.ScrollMode.ALWAYS`, fix `960x640` clipping via `ft.ScrollbarTheme(thumb_visibility=True)` in the app theme + `padding=ft.Padding.only(bottom=24)` on the enclosing `ft.Container` (or a `ft.Container(height=24)` bottom spacer — `ft.Column` has **no** `padding` parameter in Flet `1.1.4`, **R8-02**). | Dual global + inline error banners (40% viewport height); modal error dialogs blocking edits; assuming `ScrollMode.AUTO -> ALWAYS` fixes clipping. |
| **2A** | **Full scrollable `Source Preview` + Low-Yield PDF warning + actionable `.doc` skip card:** Store full `"content"` separately from 280-char `"content_preview"` across all producers and downstream consumers (`universal_app.py`, `add_sync_wizard.py`, `compact_notebook.py`, `pipeline.py`). Open/auto-scroll a readable `Source Preview` modal/pane showing word/char counts + full extracted text. Show an amber warning banner with an `"Upload original PDF directly"` toggle when `chars_per_page` is low. Replace `DocumentCorruptedError` for OLE2 `.doc` files with a plain-English card inside a collapsible skipped-files `ExpansionTile`. | Silent automatic raw-PDF fallback with no toggle; truncating previews at 2,000 chars. |
| **3A** | **Windows `UserChoice` default browser + `preferred_browser` override + direct non-automated sign-in:** Read Windows `HKCU\Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice` `ProgId`, strip Linux-only `--disable-setuid-sandbox` on Windows/macOS (`browser_runtime.py` & `dynamic_scraper.py`), expose `Preferred Browser` (`auto` / `chrome` / `msedge`) in `Settings -> Connections`, and launch the real system browser via subprocess with dedicated `--user-data-dir` (no [Playwright](https://playwright.dev) automation banner / `navigator.webdriver`) plus `"Waiting for sign-in..."` + `Cancel`. | Prompting to pick Chrome/Edge on every sign-in; keeping Playwright `launch_persistent_context` as primary interactive sign-in path. |
| **4A** | **Plain-English GUI copy & semantic icons (CLI stdout stays ASCII-only):** Remove duplicate literal `"+ "` on `+ Create New` buttons (`ft.Icons.ADD` only). Replace `Force Prune (override ContentLossGuardrail)` with `"Force prune (allow removing more content than usual)"`. Replace `[OK]`/`[WARN]` with semantic Material 3 icons + `get_semantic_palette(is_dark)` colors. Rename `Preflight Health Check` → `System Health Check`, `Traceback (Optional)` → `Technical details (optional)`, remove `zero-PII` shorthand, hide footer `ProgressBar` track when idle (`value=0.0`, `visible=False`), and remove redundant `?` icons next to fields that already have visible helper text. | Retaining `[OK]`/`[WARN]` CLI tags in GUI; hiding helper text behind `?` popovers. |
| **5A** | **Full-width cards (`MAX_CONTENT_WIDTH = 960px`) + concise chip/tab labels + `Tooltip`/wrap + `Source Library` empty state:** Match `Connections & Auth` card width across `Diagnostics`, `Step 3`, and `Compact`. Shorten `Source Library` dropdown labels & date hints (`YYYY-MM-DD`) so nothing clips. Shorten orphaned chip/tab labels (`"Connected Apps"`, `"Diagnostics"`) for balanced `960x640` wrapping. Add `flet.Tooltip` showing full text on long OneDrive paths and `modal_review_staged` filenames. Add an empty-state card in `Source Library` with a `"Go to Add & Sync Sources"` CTA. | Horizontal scrolling on chip/tab rows; 2-column masonry refactor. |
| **6A** | **Strict upstream-change invalidation + single shared `FilePicker` + headless service boundaries + Tier 1 Playwright persistence assertions:** Changing staged files, source type, or cleaning options clears stale Step 2 bundles, previews, and error banners. Switching tabs/notebooks mid-flight uses safe mounted `.update()` checks and resets `ProgressBar(value=0.0)`. Remove the competing `ft.FilePicker()` (`add_sync_wizard.py:971`) and move the 9 direct sync filesystem calls out of `gui/views/` into headless services (clearing `scripts/audit_ux_patterns.py`). Add real Playwright click-through + on-disk persistence assertions for all Tier 1 actions. | Soft "Out of date" badges keeping stale bundles selectable; deferring `audit_ux_patterns.py` violations to another capability. |

### `shape` & `harden` Pre-Code Check
- **Out-of-scope (untouched):** CLI flags/stdout ASCII parity, overall 5-destination shell layout, color seed (`ft.Colors.BLUE`), existing working flows in Tier 2/3 adapters beyond shared error/scroll/boundary fixes.
- **Data ranges:** Empty (`0` files), typical (`5–20` files, `1–5` MB PDFs), extreme (`1,000+` staged items/bookmarks, `200+` char OneDrive filenames, RTL/emoji/non-ASCII filenames, `0`-byte or locked cloud stubs, offline/timeout).
- **WCAG AA (`4.5:1`) pairings (NF-03, R2-09):** All banners, warnings, and badges across `add_sync_wizard.py`, `compact_notebook.py`, `merge_notebooks.py`, `settings_tools.py`, and **`universal_app.py` (`_sync_reauth_banner`)** must migrate **all ~65+ hardcoded light-mode tokens** (`ft.Colors.*_{50,100,300,600,700,800,900}` — including `AMBER_*`, `RED_*`, `GREEN_*`, `BLUE_*`, `GREY_*`) to `get_semantic_palette(is_dark)` from `src/notebookbridge/gui/theme.py` (never rendered directly on Dark `#121212` surfaces). `apply_theme_mode()` MUST re-sync `_sync_reauth_banner()` and `_sync_error_banner()` immediately on theme toggle.
- **Accessibility Baseline (NF-02):** `src/notebookbridge/gui/` currently has **zero** `semantics_label=` attributes (only 1 dynamic `setattr(guide_btn, "semantics_label", "Help")` at `universal_app.py:1286`). Do not assume sibling controls already carry unique labels — verify every new/modified control and its touched siblings in §3.

---

## 2. ASCII Wireframes (`1280x720` & `960x640`)

### 2.1 Add & Sync Sources — Step 1 (Local Files, Error/Hydration, Review & Preview)

**`1280x720` Desktop:**
```text
+------------------------------------------------------------------------+
| [Shell Header] NotebookBridge   (5-dest nav rail/tabs)     [Theme]     | <- Sticky top
+------------------------------------------------------------------------+
| [Nav]  |  Step 1 of 3: Select Sources                                  |
| > Add  |  +----------------------------------------------------------+ |
|   Lib  |  | [!] Could not read path. Check folder exists.  [Dismiss] | | <- Single contextual banner
|   Cmp  |  |     [Create GitHub Issue (Outlined)]  (Filled on crash)  | |    (no duplicate top+inline)
|   Mrg  |  +----------------------------------------------------------+ |
|   Set  |  Source Type (ft.Row(wrap=True), NO expand=True inside!):     |
|        |  [Local Files] [Web URL] [Bookmarks] [Cloud] [Media]          |
|        |  [Email (IMAP)] [Discover] [Connected Apps]                   | <- Shortened label
|        |  +--- Focus-Preservation Boundary (never rebuilt on type) --+ |
|        |  | Directory or File Path (ft.TextField, full width)        | |
|        |  | [ C:\Users\...\OneDrive\Docs...  (Tooltip: full path)  ] | |
|        |  | [Browse Folder] [Browse Files] [Scan Files]              | |
|        |  | (i) Waiting for OneDrive to finish downloading Foo.pdf.. | | <- #16 hydration inline
|        |  +----------------------------------------------------------+ |
|        |  > Skipped files (2)  [ft.ExpansionTile — collapsed default]  |
|        |    * Mark 2nd Letter.doc — Legacy Word .doc (save as .docx)   |
|        |  +--- Bounded Card (max 960px, padding=16) -----------------+ |
|        |  | 17 / 17 staged  [Review Staged (17)] [Clear All]         | |
|        |  +----------------------------------------------------------+ |
|        |                                                             ||| <- ScrollMode.ALWAYS
+--------+---------------------------------------------------------------+    thumb always visible
| [Sticky Footer] (ProgressBar hidden when idle, value=0.0)   [Next >]  | <- Sticky bottom
+------------------------------------------------------------------------+
```

**`960x640` Compact:**
```text
+------------------------------------------------------------+
| NotebookBridge  [Add] [Lib] [Compact] [Merge] [Settings]   | <- Sticky top
+------------------------------------------------------------+
| Step 1 of 3: Select Sources                                |
| +--------------------------------------------------------+ |
| | [!] Folder not found. Check path.   [Dismiss] [Report] | | <- Single banner
| +--------------------------------------------------------+ |
| [Local Files] [Web URL] [Bookmarks] [Cloud]                | <- ft.Row(wrap=True)
| [Media] [Email] [Discover] [Connected Apps]                |    balanced 2 rows
| +--- Focus-Preservation Boundary ------------------------+ |
| | Directory or File Path                                 | |
| | [ ...OneDrive\Docs... (Tooltip: full path)           ] | |
| | [Browse Folder] [Browse Files] [Scan Files]            | |
| +--------------------------------------------------------+ |
| > Skipped files (2)                                        |
| [17 / 17 staged]  [Review Staged (17)]                     |
|                                                          ||| <- ScrollMode.ALWAYS
+------------------------------------------------------------+    bottom padding=24
| [Sticky Footer]  Idle (bar hidden)                [Next >] | <- Sticky bottom
+------------------------------------------------------------+
```

**Scroll & Nesting Annotation:**
- Outer host: `ft.Container(expand=True, padding=ft.Padding.all(24))` (provides bottom clearance `24px` above sticky footer — **R8-02**)
- Primary vertical scroll container: `ft.Column(scroll=ft.ScrollMode.ALWAYS, expand=True, spacing=16)` (no `padding=` arg on `ft.Column`; append `ft.Container(height=24)` bottom spacer if extra clearance is needed inside the scrollable viewport).
- Inside `modal_review_staged` (`ft.AlertDialog`): bounded `ft.ListView(height=360, spacing=4)` (nested scroll inside dialog, NOT inside root `Column`). Long filenames show single-line ellipsis + `flet.Tooltip` with full path + `[doc]` prefix stripped in favor of subtle file-type icon.
- Inside `Source Preview` (`ft.AlertDialog`): wrap content in `ft.Container(width=880, ...)` (do **not** pass `max_width=` to `ft.AlertDialog` — **R8-03**) containing a bounded `ft.Column(scroll=ft.ScrollMode.ALWAYS, height=440)` displaying word/char count header, optional amber Low-Yield warning banner + `"Upload original PDF directly"` `ft.Checkbox`, and full selectable extracted text (`ft.Text(selectable=True)`).

### 2.2 Source Library (`view2_source_library`) & Settings -> Connections / Diagnostics

**`Source Library` (`1280x720` / `960x640`):**
```text
+------------------------------------------------------------+
| Source Library                               [Refresh]     |
| Search [ ft.TextField (focus preserved)      ] [Apply]     |
| Filters (ft.Row(wrap=True), explicit widths, NO expand):   |
| [Date By: Created v (200px)] [Type: All v (180px)]         | <- No clipping!
| [From: YYYY-MM-DD (140px)]   [To: YYYY-MM-DD (140px)]      | <- No 2-line wrap!
|                                                            |
| (When empty) +-------------------------------------------+ |
|              | No sources in your library yet.           | |
|              | Scan local files or crawl a site to start.| |
|              |       [Go to Add & Sync Sources]          | |
|              +-------------------------------------------+ |
|                                                            |
| (When populated) [Select All] [Stage to Wizard] [Delete]   | <- Never sliced at
| Bounded table/list rows (tooltip for long titles/paths)  |||    bottom (ScrollMode
+------------------------------------------------------------+    .ALWAYS + pad=24)
```

**`Settings & Tools` (`Connections` & `Diagnostics`, max `960px`, full-width cards):**
```text
+------------------------------------------------------------+
| Sub-tabs (ft.Row(wrap=True)):                              |
| [General] [Connections] [Activity] [Diagnostics]           | <- Balanced 1-2 rows
|                                                            |
| +-- Card: Browser & Authentication (width=full up to 960)-+|
| | Preferred Browser: [Auto (System Default) v]             |
| |   Options: Auto (System Default) | Chrome | Edge         |
| |   Helper: Uses your default OS browser without automation|
| | Google NotebookLM:  [Sign In]  [Disconnect]              |
| | (In-flight) Waiting for sign-in in Chrome...   [Cancel]  |
| +----------------------------------------------------------+
|                                                            |
| +-- Card: System Health Check (width=full up to 960) ------+
| | [Run Health Check]   (no shrink-wrap!)                   |
| +----------------------------------------------------------+
| +-- Card: Report a Problem (width=full up to 960) ---------+
| | Technical details (optional) [ multiline TextField ]     |
| | [Create Bug Report]                                      |
| +----------------------------------------------------------+
+------------------------------------------------------------+
```

---

## 3. Control, Semantics & Reset Contract Table

Every Flet `1.1.4` class below was verified via `flet-mcp` (`tools["flet"].get_api`). Every new or modified interactive control (and touched sibling control in the same card/row) has a **unique** accessible label:
- **Flet `1.1.4` Semantics API Rule (`R8-01`):** Only `ft.Checkbox`, `ft.ProgressBar`, and `ft.AlertDialog` accept `semantics_label="..."` directly in `__init__`. For all other controls (`ft.TextButton`, `ft.OutlinedButton`, `ft.FilledButton`, `ft.IconButton`, `ft.Chip`, `ft.TextField`, `ft.ExpansionTile`, `ft.ListView`, `ft.SnackBar`, `ft.Dropdown`), wrap the control in `ft.Semantics(label="...", content=...)` (verified via `flet-mcp`) instead of passing `semantics_label=` directly.
- **E2E Import Cleanup (`R8-04`):** Update/remove the stale `StateDiagnosticsWorkspace` import and line `398` reference in `tests/e2e/gui/test_gui_full_matrix_e2e.py:29, 398` (`notebookbridge.gui.workspaces` no longer exists).

| `control_id` | Flet 1.1.4 Class | Unique `semantics_label` | Layout / Width Rule | `disabled_when` | `resets_when` | Targeted `.update()` Target | User Action | Visible Effect (Sync / Async) | Persisted / Backend Effect | Error / Empty / Cancel Behavior |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `wiz_error_banner_dismiss` | `ft.TextButton` | `"Dismiss error banner"` | Inside single contextual error card, `8px` spacing | never | cleared when error resolved or source changes | `_error_banner_container` | click | Hides error banner immediately (sync) | UI-only (`last_error = None`) | No crash if already hidden |
| `wiz_error_banner_report` | `ft.OutlinedButton` (crash: `ft.FilledButton`) | `"Report error on GitHub"` | `ft.Row(wrap=True)`, `spacing=8`; `"Technical details"` toggle hidden/disabled when `not tech_payload` & uses `on_surface` on `surface_container` (**R5-04**) | `is_reporting` | new error replaces previous report | `_error_banner_container` | click | Opens pre-filled Bug Report dialog (sync); `_update_ui()` updates banners & calls `page.update()` **once** per transition (**R5-06**) | None until user submits issue | Shows plain-English guidance if `gh` unavailable |
| `wiz_chip_connected_apps` | `ft.Chip` | `"Source type Connected Apps"` | Inside `ft.Row(wrap=True)`, no `expand=True` | `is_scanning` | never | `_source_chips_row` | click | Switches Step 1 panel to Connected Apps (sync) | UI-only | Preserves staged files |
| `wiz_path_input` | `ft.TextField` | `"Directory or file path input"` | Full card width (`>=48px` height), `flet.Tooltip` with full path | `is_scanning` | never (focus preserved) | `_path_input` only | type / Enter | Updates value without rebuilding Step 1; Enter triggers scan (async) | UI-only until scan | Empty/missing path shows single contextual error banner |
| `wiz_skipped_files_tile` | `ft.ExpansionTile` | `"Toggle skipped files list"` | Full card width, collapsed by default | never | cleared on new scan | `_skipped_files_tile` | click | Expands list of `.doc`/cloud-skipped files with plain-English fix copy | UI-only | Hidden when `len(skipped) == 0` |
| `wiz_preview_dialog_raw_pdf` | `ft.Checkbox` | `"Upload original PDF directly"` | Inside `Source Preview` Low-Yield banner; align `"content_preview"` to `[:280]` and add truncation indicator + `"Open full preview"` link when inline `_select_candidate_preview()` exceeds `4000` chars (**R7-04**) | `not is_pdf` | reset on source removal or new scan | `_preview_banner_container` | toggle | Marks candidate for raw-PDF passthrough (sync) | Candidate metadata `raw_pdf_passthrough=True` | Plain-English amber hint explains why raw upload is recommended |
| `wiz_review_modal_list` | `ft.ListView` | `"Staged sources list"` | `height=360`, nested scroll inside `AlertDialog`; wrap candidate label/checkbox in `expand=True` with single-line ellipsis + `Tooltip` so trailing `Preview`/`Remove` icons stay visible at `960x640` (**R6-07**); keep `filter_field` & `header_row` **outside** the rebuilt container so typing never drops focus (**R7-01**) | never | refreshed on filter/toggle/remove (updates `ListView` only) | `_review_dialog_list` | scroll / click | Scrolls 17–1,000+ items smoothly; row `Tooltip` shows full filename; `collect_documents()` filters `extracted_documents` against selected `candidate_sources` IDs & `_on_remove_candidate` prunes removed IDs (**R4-01**) | Updates `staged_candidates` & `extracted_documents` selection | Empty filter shows `"No matching staged sources."` |
| `wiz_clear_undo_snackbar` | `ft.SnackBar` *(via `page.show_dialog`)* | `"Undo clear staged sources"` | Flet `1.1.4` `DialogControl` — replaces removed `page.snack_bar` (**F-03**) | never | auto-dismiss or next clear | `page.show_dialog(snack)` | click `"Undo"` | Restores staged candidates cleanly without self-wiping restored bundles (or explicitly prompts to rebuild Step 2 bundles) | Restores `ClearStagedSnapshot` in state | Never silently swallowed by `suppress(Exception)` |
| `wiz_retry_hydration_btn` | `ft.OutlinedButton` | `"Retry OneDrive downloads"` | Inside `Skipped files` `ExpansionTile` header/body | `is_hydrating` | cleared when no cloud placeholders skipped | `_skipped_files_tile` | click | Dispatches `hydrate_cloud_placeholder` **off UI thread** via `coordinator.run_background_task` (**NF-01**) with per-file progress | Re-attempts local hydration & stages recovered files | Surfaces failed files with plain-English error (no `suppress(OSError)`) |
| `wiz_footer_progress` | `ft.ProgressBar` | `"Task progress indicator"` | Full footer width; `visible=False` & `value=0.0` when idle | never | terminal / error / switch / cancel | `_footer_progress_bar` | none (output) | `value=None` only during active async task; `set_status_bar()` normalizes `>1.0` ratios (`val/100.0`) and clamps to `[0.0, 1.0]` (**R5-03**) | UI-only | Always resets to `value=0.0, visible=False` on error/cancel |
| `lib_date_filter_by` | `ft.Dropdown` | `"Filter library by date field"` | Explicit `width=200` inside `ft.Row(wrap=True)` | `is_loading` | `"Reset Filters"` clicked | `_filter_controls_row` | select | Updates active date field without clipping label | UI-only | Falls back to `"Created"` |
| `lib_content_type` | `ft.Dropdown` | `"Filter library by content type"` | Explicit `width=180` inside `ft.Row(wrap=True)` | `is_loading` | `"Reset Filters"` clicked | `_filter_controls_row` | select | Filters table rows immediately (sync) | UI-only | Shows `"No sources match your filters."` |
| `lib_linked_notebook_dd` | `ft.Dropdown` | `"Filter library by linked notebook"` | Explicit `width=200` inside `ft.Row(wrap=True)` | `is_loading` | `"Reset Filters"` clicked | `_filter_controls_row` | select (`on_select`) | Immediately filters rows to match `_sort_desc_chk` (**F-05**) | UI-only | Empty/All shows all entries |
| `lib_sort_by_dd` | `ft.Dropdown` | `"Sort library sources by"` | Explicit `width=180` inside `ft.Row(wrap=True)` | `is_loading` | `"Reset Filters"` clicked | `_filter_controls_row` | select (`on_select`) | Immediately re-sorts rows to match `_sort_desc_chk` (**F-05**) | UI-only | Stable fallback sort order |
| `wiz_crawl_web_btn` | `ft.FilledButton` | `"Start web crawl"` | Step 1 Web URL panel | `_is_crawling` (**R6-02**) | cleared on completion/error/cancel | `_crawl_controls_row` | click / Enter | Disables Crawl button & `on_submit` fields during flight so `_crawl_cancel_event` is never orphaned (**R6-02**) | Stages crawled pages | Cancel stops active crawl cleanly; guard resets on error & completion |
| `lib_start_date` | `ft.TextField` | `"Filter start date"` | Explicit `width=140`, `hint_text="YYYY-MM-DD"` | `is_loading` | `"Reset Filters"` clicked | `_start_date_field` | type / Enter | Single-line hint (no 2-line wrap); `validate_date_range()` parses ISO dates & resets `_date_error_text.value` (**R6-05**) | UI-only | Invalid date or `start > end` shows accurate inline error |
| `lib_end_date` | `ft.TextField` | `"Filter end date"` | Explicit `width=140`, `hint_text="YYYY-MM-DD"` | `is_loading` | `"Reset Filters"` clicked | `_end_date_field` | type / Enter | Single-line hint (no 2-line wrap); filters rows | UI-only | End < Start shows plain-English validation error |
| `lib_empty_cta` | `ft.FilledButton` | `"Go to Add and Sync Sources"` | Centered inside empty-state card | never | hidden once `len(entries) > 0` | `_library_content_col` | click | Navigates shell to `Add & Sync Sources` Step 1 | UI-only | Always enabled when visible |
| `cmp_create_new_btn` | `ft.OutlinedButton` | `"Create new notebook in Compact"` | `icon=ft.Icons.ADD`, text `"Create New Notebook"` (no `"+ "`) | `is_running` | never | `_compact_header_row` | click | Opens inline new-notebook input (focus preserved) | UI-only until submitted | Inline validation on blank/duplicate name |
| `cmp_confirm_replace_chk` | `ft.Checkbox` | `"Confirm replace existing notebook sources"` | Inside Compact guardrails card (`STRETCH`, `max 960px`) | `is_running` | **cleared on target notebook change (F-01)** | `_guardrail_section` | toggle | Arms replacement confirmation for current notebook only | UI-only per run | Always resets to `False` + clears preview when switching notebooks |
| `cmp_force_prune_chk` | `ft.Checkbox` | `"Allow extra content pruning"` | Plain-English label (no `ContentLossGuardrail`) | `is_running` | **cleared on target notebook change (F-01)** | `_guardrail_section` | toggle | Enables override for next compaction run | UI-only per run | Resets to `False` + clears preview when switching notebooks |
| `mrg_create_new_btn` | `ft.OutlinedButton` | `"Create new destination notebook in Merge"` | `icon=ft.Icons.ADD`, text `"Create New"` (no `"+ "`) | `is_running` | never | `_merge_dest_row` | click | Opens inline destination name field; checks `candidate.strip().lower() in existing` so suggested names never collide case-insensitively (**R7-05**) | UI-only until submitted | Inline validation on blank/duplicate name |
| `mrg_jit_overwrite_chk` | `ft.Checkbox` | `"Confirm overwrite existing destination"` | Inside Merge collision warning banner | `is_running` | **cleared on destination change (F-02)** | `_merge_collision_banner` | toggle | Sets `allow_overwrite` for current destination only | UI-only per run | Resets `allow_overwrite=False` & checkbox to `False` on any destination edit/selection |
| `set_whisper_model_dd` | `ft.Dropdown` | `"Whisper transcription model size"` | Full card width (max `420px`) inside `General` card | `is_saving` | reset on `"Reset Preferences"` | `_whisper_model_dropdown` | select (`on_select`) | Immediately persists model choice matching `theme_mode_dropdown` (**F-06**) | `config.json` (`whisper_model`) | Falls back to default model if saved value invalid |
| `set_preferred_browser` | `ft.Dropdown` | `"Preferred browser for sign-in"` | Full card width (max `420px`) inside `Connections` card | `is_authenticating` | reset on `"Reset Preferences"` | `_browser_dropdown` | select | Updates default sign-in browser immediately (sync) | `config.json` (`preferred_browser`: `auto`/`chrome`/`msedge`) | Falls back to `auto` if saved value invalid |
| `set_auth_cancel_btn` | `ft.TextButton` | `"Cancel browser sign-in"` | Visible only while auth subprocess active | `not is_authenticating` | hidden on auth complete/cancel/error | `_auth_status_row` | click | Terminates sign-in wait cleanly, resets `ProgressBar(value=0.0)` | None (no partial cookies committed) | Shows `"Sign-in cancelled. You can retry anytime."` |
| `set_health_check_btn` | `ft.FilledButton` | `"Run system health check"` | Inside `System Health Check` card (`STRETCH` parent `Column`, `max 960px`, **NF-05**) | `_is_checking_health` (**R7-02**) | never | `_health_check_card` | click | Runs single async health-check task (disables button until complete/error; no overlapping sync/async status overwrites in `run_preflight_check()`, **R7-03**) | Read-only probe | Actionable plain-English fix per failing check |
| `set_activity_log_list` | `ft.ListView` | `"Activity log entries"` | Bounded height inside `Activity` panel; capped at last `500` entries (**NF-04**) | never | `"Clear Log"` clicked | `_activity_log_list` | scroll | Caps DOM/frame growth during long crawls/syncs | In-memory ring buffer; raw subprocess stderr redacted (**NF-06**) | Shows `"No activity recorded yet."` when empty |
| `set_bug_report_notes` | `ft.TextField` | `"Optional technical details"` | Multiline, full width inside `Report a Problem` card | `is_submitting` | cleared on dialog close/success | `_bug_report_notes` | type | Focus preserved while typing; modal copy reflects `clipboard_ok` flag (**F-07**); diagnostic bundle generation runs off-thread (**R2-07**) | Registers `ft.Clipboard()` via `page.services.append(cb)` (**R2-02**); opens URL via `ft.UrlLauncher().launch_url()` (**R2-01**, never `page.launch_url`) only on user click; `gh` via `shutil.which("gh")` with `timeout=30.0` (**F-08**) | Timeout/missing-`gh`/clipboard-fail shows plain-English fallback copy |
| `wiz_imap_folder_input` | `ft.TextField` | `"IMAP mailbox folder"` | Inside Step 1 IMAP settings (`>=48px`) | `is_scanning` | never | `_imap_folder_field` | type / Enter | Captures value on UI thread and passes to `adapter.search_inbox(...)` (**R2-04**); validates required IMAP `host`/`user`/`password` & numeric bounds (`depth`/`max_pages`/`port`/`max_recs`/`min_rel`) with inline `field.error` (**R2-08**) | UI-only until scan | Shows inline `field.error` instead of silent default fallback |
| `wiz_connected_pull_btn` | `ft.FilledButton` | `"Pull and stage connected sources"` | Inside Connected Apps modal | `is_pulling` | cleared on modal close | `_connected_pull_dialog` | click | Runs `execute_pull` off-thread (**R2-07**), reuses returned docs (no double `pull_sources`), merges into `state.candidate_sources`, calls `invalidate_compaction()`, and refreshes `_update_candidate_list()` (**R2-03**) | Updates staged candidates in state | Surfaces error banner on pull failure |
| `wiz_step3_export_btn` | `ft.FilledButton` | `"Export and sync selected destinations"` | Step 3 sticky/primary action | `is_exporting` | cleared on step edit/change | `_export_status_panel` | click | Runs `execute_export` off-thread via `coordinator.run_background_task` with in-flight guard (**R2-05**); shows success vs. partial-warning vs. error state matching real destination results | Commits `sync_ledger.json` and surfaces ledger write errors (no `suppress(Exception)`) | Never shows green `"Export completed"` if any destination failed |
| `wiz_media_extract_btn` | `ft.FilledButton` | `"Extract media transcript"` | Step 1 Media panel | `_is_extracting_media` (**R3-01**) | cleared on URL change | `_media_status_panel` | click | Worker captures URL on UI thread, returns `(doc, candidate)`, mutates state in `on_complete`, deduplicates repeat clicks (**R3-01**); validates `media_max_items_field` with inline `field.error` (**R3-10**) | Appends non-empty transcript doc | Blocks empty transcripts with error banner (never reports `"[OK] 1 added"`) |
| `wiz_discover_btn` | `ft.FilledButton` | `"Discover related resources"` | Step 1 Discover panel | `_is_discovering` (**R3-02**) | cleared on topic change | `_discover_results_panel` | click | Snapshots `notebook_title` & `docs` on UI thread, rejects empty topic + empty staged docs, populates `"content"` separately from `"content_preview"` (**R3-02**) | Stages discovered candidates | Shows inline validation when both topic and staged docs are empty |
| `wiz_step2_build_btn` | `ft.FilledButton` | `"Build and verify bundles"` | Step 2 primary action | `_is_building_bundles` | invalidated by `apply_metadata_auto_fixes()` (**R3-03**) & bookmark/source changes (no-op when 0 bookmarks selected, **R3-10**) | `_step2_status_panel` | click | Runs consolidation + round-trip verification off-thread (**R3-10**); validates `max_words` with inline `field.error` | Writes verified bundles to state | Empty/invalid `max_words` shows inline error instead of `suppress(ValueError)` |
| `wiz_save_dest_prefs_btn` | `ft.OutlinedButton` | `"Save destination preferences"` | Step 3 provider config cards | `is_saving` | never | `_provider_prefs_status` | click | Validates vault/backup paths & [AnythingLLM](https://anythingllm.com) endpoint URL before saving; clearly labels API key as session-only unless stored in OS keyring (**R3-08**) | Persists non-secret prefs to `config.json` | Inline error for empty/malformed paths or URLs |
| `wiz_import_existing_btn` | `ft.OutlinedButton` | `"Import existing notebook sources"` | Step 1 Existing Notebooks panel | `is_importing` | cleared on source change | `_existing_notebook_status` | click | Runs `gateway.list_sources` off-thread, upserts by doc ID (no duplicates), surfaces gateway errors & warns when `0` sources imported (**R4-02**) | Upserts staged docs | Never reports `"[OK] Imported 0 source(s)"` |
| `wiz_queue_cloud_btn` | `ft.OutlinedButton` | `"Queue cloud storage path"` | Step 1 Cloud panel | `is_scanning` | cleared on URL change | `_cloud_url_field` | click | Validates URL scheme (`http`/`https`/provider URI) with inline `field.error`; marks queued items as unresolved remote refs instead of passing placeholder preview text as doc content (**R4-04**) | Adds remote-ref candidate | Inline error for invalid/blank URL |
| `wiz_imap_save_btn` | `ft.OutlinedButton` | `"Save IMAP primary email"` | Step 1 IMAP panel | `is_saving` | never | `_imap_user_field` | click | Validates non-empty email format before saving `cfg.primary_email` (**R4-05**) | Persists `primary_email` in `config.json` | Inline `field.error` instead of overwriting with blank text |
| `lib_entries_list` | `ft.ListView` | `"Source library entries list"` | Bounded `ft.ListView` / paginated `50–100` rows (**R3-05**) | never | refreshed on filter/sort/delete | `_table_column` | scroll / toggle | Smooth 1,000+ row scrolling; batch removal clears `_selected_entry_ids` & shows summary; local deletion checks `exists()` off-thread & warns on missing files (**R3-06**); `open_source_library_selection_in_update()` strips YAML frontmatter via `SourceLibraryService` and skips/warns on unreadable files (**R4-03**); `_resolve_linked_targets()` warns if sync ledger unreadable (**R6-06**) | Updates `sync_ledger.json` & disk | Plain-English count + missing-file/unreadable/ledger warning |
| `cmp_mrg_confirm_cancel` | `ft.OutlinedButton` | `"Cancel preview"` | Inside Compact & Merge preview bars | `is_mutating_remote` (**R3-04**) | cleared on completion/error | `_preview_action_row` | click | `run_merge()` guarded by `merge_in_progress`, calls `update_page()` when starting progress, moves `_collect_source_groups()` into `_task()` (**R3-04**); `check_destination_collision()` normalizes `.strip().lower()` (**R6-01**); cloud backup standardizes `timestamped=True` & single default dir (**R6-03**); `refresh_notebooks()` surfaces errors (**R4-06**); `resolve_notebook_sources()` surfaces `list_sources()` errors (**R6-04**); `get_unextractable_sources()` warns instead of returning `[]` silently (**R4-08**) | Aborts preview only before remote write | Disabled during active remote mutation |
| `set_provider_auth_btns` | `ft.OutlinedButton` / `ft.TextButton` | `"Sign in or disconnect provider"` | Inside `Connections` card | `_is_authenticating` (**R3-07**) | hidden/re-synced only when `active_section == "connections"` | `_connections_section` | click | Guards double-click across Settings/Compact/Merge Sign In; confirms before disconnecting provider (**R3-07**) | Updates provider auth state | Prevents duplicate browser auth windows & mid-flight section clobber |
| `set_reset_dashboard_btns` | `ft.OutlinedButton` | `"Reset setup and dashboard controls"` | Inside `General` / `Activity` cards | `is_busy` | never | `_settings_status` | click | `delete_and_recreate_setup()` resets `whisper_model_dropdown`, reapplies `theme_mode`, & removes stale `setup_completed=False` jargon (**R3-09**, **R5-07**); dashboard `start`/`stop` call `update_page()` on error & warn when coordinator absent (**R3-09**) | Resets `config.json` (non-destructive); cold-start `main()`, `SettingsToolsView.__init__`, & `reset_non_destructive()` fall back to `AppConfig()` on corrupt JSON & coerce malformed `schema_version` (**R5-01**) | Always surfaces error/missing-coordinator feedback |

### 3a. State Transition & Navigation Matrix

| Transition Scenario | Expected UI & State Behavior | Guard / Reset Contract |
| :--- | :--- | :--- |
| **Tab switch mid-flight** (async scan / health check / auth running → switch destination → return) | Active destination remains responsive; returning shows accurate current status/results or terminal state | `_apply_mounted_update()` checks `getattr(ctrl, "page", None) is not None`; no `RuntimeError`; task never clobbers the newly active view |
| **Back/Next round-trip & cross-notebook invalidation** (Step 1 → 2 → 3 → Back to 1 → edit inputs; Compact switch notebook; Merge change destination) | Stale Step 2 bundles, old previews, and old error banners clear automatically so user cannot sync/compact/merge stale data | `invalidate_compaction()` fires on staged mutation, source type change, or cleaning change. In `Compact`: `_clear_preview()`, `confirm_replace_checkbox=False`, `force_prune_checkbox=False` (**F-01**). In `Merge`: `_clear_preview()`, `allow_overwrite=False`, `_jit_overwrite_confirm_checkbox=False` (**F-02**). `ProgressBar(value=0.0, visible=False)`. |
| **Cancel / Dismiss / Retry recovery** | Cancel stops crawl/auth/preview cleanly; buttons re-enable immediately; user can retry without restarting app | `ProgressBar(value=0.0, visible=False)`, in-flight flag cleared, error banner dismissible |
| **Restart persistence** (save `preferred_browser`, theme mode, export destination, sync ledger → restart app) | Exact values reload from `config.json` / `sync_ledger.json` / disk on next launch | Verified by Playwright E2E persistence assertions on Tier 1 actions |
| **Double-click / Enter spam debounce** | Duplicate clicks/Enters during active scan, build, export, merge, or compact are ignored safely | In-flight boolean guard disables trigger button before dispatching `coordinator.run_background_task(...)` |
| **Worker-thread UI mutation & Escape dismissal (`R2-06`, `R2-10`)** | Background workers capture control values on UI thread before dispatch and return results/errors; UI updates, state merges, and error banners run **strictly** in `on_complete`/`on_error`. Shell handles modal `Escape` dismissal cleanly via `on_keyboard_event` where appropriate. | Zero off-thread `.update()` / `page.update()` calls inside `load_candidate_sources_from_path`, `_crawl_web_worker`, or `_on_scan_imap_clicked` |
| **Responsive `600px` breakpoint resize (`R4-07`)** | Crossing `DESKTOP`/`MOBILE` (`600px`) swaps shell `NavigationRail` sidebar vs. bottom `NavigationBar` and resizes `_bottom_progress_bar.width` (`150` vs `70`). | Active destination & staged state preserved across resize |
| **Stacked modal dialogs (`R5-02`)** | Opening Help or Bug Report over another modal tracks open dialogs in an ordered stack (`list[ft.AlertDialog]`); closing a non-top dialog never pops the wrong top dialog. | Dismiss handlers remain synced with visible dialog order |

---

## 4. Plain-English Copy Table

| Location / State | Exact Copy | Notes (`ux-writing` check) |
| :--- | :--- | :--- |
| Compact / Merge Create CTA | `"Create New Notebook"` / `"Create New"` (with `ft.Icons.ADD`) | No duplicate literal `"+ "` prefix |
| Force Prune Checkbox | `"Force prune (allow removing more content than usual)"` | Removes internal `ContentLossGuardrail` class name |
| Status Bar Prefixes | Semantic Material 3 icon + plain text (e.g., `check_circle` `"Ready"` / `warning_amber` `"Attention needed"`) | Removes CLI-style `[OK]` / `[WARN]` tags from GUI (CLI stays ASCII) |
| Diagnostics Card Title | `"System Health Check"` / CTA `"Run Health Check"` | Replaces jargon `"Preflight Health Check"` |
| Bug Report Optional Field | `"Technical details (optional)"` | Replaces `"Traceback (Optional)"` |
| Settings Email Helper | `"Optional. Only used if you configure email imports."` | Removes `"zero-PII"` shorthand & truncation |
| OneDrive Hydration Progress | `"Waiting for OneDrive to finish downloading <filename>..."` | Tells user what is happening during bounded wait |
| Legacy `.doc` Skipped File | `"Legacy Word .doc format — save as .docx or PDF (or install LibreOffice to convert automatically)."` | Plain language, actionable fix, zero blame |
| Low-Yield PDF Warning | `"This PDF has very little selectable text (it may be scanned or image-based). Enable 'Upload original PDF directly' to preserve full visual layout."` | Clear reason + 1-click fix |
| Source Library Empty State | `"No sources in your library yet."` + `"Scan local files or add links to build your library."` + CTA `"Go to Add & Sync Sources"` | Replaces bare `"Ready."` |
| Source Type Chip (Step 1) | `"Connected Apps"` | Replaces wrapping `"Import from NotebookLM, Obsidian & Connected Apps"` |
| Settings Sub-Tab | `"Diagnostics"` | Replaces wrapping `"Diagnostics & Bug Report"` |
| Browser Sign-In Active | `"Waiting for you to finish signing in in <Browser>..."` + `"Cancel"` | Clear handoff & recovery |
| Browser Sign-In Cancelled | `"Sign-in cancelled. You can retry anytime."` | Zero blame, clear next action |
| Bug Report Clipboard Feedback (**F-07**) | When copied: `"Scrubbed diagnostics copied to your clipboard."` / When unavailable: `"Could not copy automatically — use the text box or download bundle below."` | Truthful feedback matching `clipboard_ok` flag |
| Legacy `ImportExportView` (**F-09**) | `"Switched active notebook to <name>."` (no `[OK]` prefix) | Consistent plain-English GUI copy across all wrappers |
| Reveal Folder Missing (**NF-07**) | `"Folder no longer exists. It may have been moved or deleted."` | Guarded with `exists()` before `os.startfile`/`open`/`xdg-open` |
| Error + Recovery Pattern | `"[What failed]. [Why]. [How to fix]."` + `OutlinedButton("Create GitHub Issue")` (`FilledButton` on unexpected crashes) | Consistent plain-English recovery |

---

## 5. Hostile Input & OS Parity Matrix

| Scenario | Visible UX Behavior | Recovery Path |
| :--- | :--- | :--- |
| **Legacy binary `.doc` (`D0 CF 11 E0`)** (`#16`) | Never passed to `python-docx`. Listed under collapsible `"Skipped files"` `ExpansionTile` with plain-English message; valid sibling files still stage normally. | Convert to `.docx`/PDF or install LibreOffice for automatic conversion. |
| **OneDrive cloud-only / hydrating placeholder** (`#16`) | Triggers bounded condition-based hydration wait with inline status `"Waiting for OneDrive to finish downloading <filename>..."`. Transient empty/locked reads retry before failing. | If hydration times out, item moves to `"Skipped files"` with `"Wait for OneDrive sync to complete and scan again."` |
| **Low-yield / scanned / two-column PDF** (`#18`) | Per-page OCR fallback runs when page yields `< 80` chars and has images. If still low-yield, `Source Preview` shows amber warning banner + `"Upload original PDF directly"` checkbox. | Toggle raw-PDF passthrough or review extracted word/char count before syncing. |
| **Truncated/corrupted `.docx` (bad ZIP)** | Distinguished cleanly from OLE2 `.doc` via magic bytes; shows `"File appears incomplete or damaged."` | Re-download/repair file or remove from staged list. |
| **Long OneDrive filenames (`200+` chars), emoji, RTL, non-ASCII** | Single-line ellipsis inside bounded cards/modals + `flet.Tooltip` showing full filename/path; zero horizontal document overflow (`overflow=False`). | Hover for full path; safe UTF-8/OS path handling. |
| **High-volume overflow (`1,000+` items)** | `modal_review_staged` uses bounded `ft.ListView(height=360)` virtualization + search filter. | Filter by keyword or use `Select All` / `Clear All` + `Undo`. |
| **Rate-limited / blocked URL or offline** | Single contextual error banner explaining network/timeout failure; `ProgressBar(value=0.0, visible=False)`. | Retry button or cancel active crawl cleanly. |
| **Windows default browser (`UserChoice`) & `--onedir`** (`#19`) | Reads `HKCU\...\https\UserChoice` `ProgId` (`ChromeHTML`→Chrome, `MSEdgeHTM`→Edge, fallback for non-Chromium). Drops Linux `--disable-setuid-sandbox` on `win32`/`darwin`. Launches real browser subprocess with `--user-data-dir` (no automation banner). | User can override via `Preferred Browser` dropdown in `Settings -> Connections` (`auto` / `chrome` / `msedge`). |
| **macOS native prompts & permissions** | Drops Linux-only flags on `darwin`; clean OS path/permission errors guide user to System Settings without raw tracebacks. | Retry after granting folder access; `--onedir` verified by `ci_macos_nightly.yml` (PR #20). |
| **Colliding cloud backup slugs (`#F-04`)** | Headless service writes atomically via temp file + deterministic suffixing when two docs share a slug or have empty IDs. | Zero silent overwrites on Windows/macOS/Linux. |
| **Subprocess stderr & `gh` hangs (`#F-08`, `#NF-06`)** | Resolves `gh` via `shutil.which("gh")` with `timeout=30.0`; redacts local paths/tokens from stderr before logging to `activity_log_list`. | Actionable timeout message + manual browser URL fallback. |
| **Corrupted `config.json` / bad `schema_version` (`#R5-01`)** | Cold-start `main()`, `SettingsToolsView.__init__`, & `reset_non_destructive()` catch corrupt JSON and fall back to `AppConfig()` with a warning banner; malformed `schema_version` coerces safely to `2`. | Offers 1-click `"Reset configuration"` without crashing before UI renders. |
| **Unescaped help HTML anchor (`#R5-05`)** | `HelpLinker.open_topic()` escapes `anchor` with `html.escape(anchor, quote=True)` (or uses `slug_anchor`) inside `<div id="...">`. | Safe offline HTML help rendering for free-form topic names. |

---

## 6. Approval Gate Stamp

```markdown
Status: UX APPROVED (2026-12-20)
```

UX contract locked after 8 iterative fresh-subagent audit rounds (`0` remaining app defects in Round 8). Proceed to Stage B (`pre-mortem`) with automated test coverage required for every finding.

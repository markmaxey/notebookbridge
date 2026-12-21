# Capability 40: Windows App, Ingestion Fidelity & GUI Hardening Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Deliver Capability 40 across Features **40.1–40.5**—hardening `.doc` magic-byte routing, off-thread OneDrive hydration, full source content preservation, low-yield PDF passthrough, Windows `UserChoice` browser sign-in, [Flet](https://flet.dev) `1.1.4` API compliance, `scripts/audit_ux_patterns.py` zero-violation service boundaries, WCAG AA Light/Dark parity, and live [Playwright](https://playwright.dev) E2E persistence gates.

**Architecture:** Headless ingestion, browser-runtime, and service-boundary fixes are decomposed into disjoint backend modules first (`extractors/parsers.py`, `utils/cloud_placeholders.py`, `services/browser_runtime.py`, `services/auth_sessions.py`, `adapters/dynamic_scraper.py`, `services/source_library.py`), followed by shared Flet `1.1.4` shell primitives (`gui/theme.py`, `gui/universal_app.py`, `gui/config.py`), monolith view extractions clearing all 10 static AST violations, all-view WCAG AA/reset hardening, and finally live Playwright E2E + strict snapshot + Vision Goldfish verification. Every task maps 1:1 to planned Gherkin `.feature` files paired with [pytest-bdd](https://pytest-bdd.readthedocs.io) `@scenario` step definitions.

**Tech Stack:** Python 3.11+, [uv](https://docs.astral.sh/uv/), [Flet](https://flet.dev) `1.1.4`, [Playwright](https://playwright.dev), [pytest](https://docs.pytest.org) / [pytest-bdd](https://pytest-bdd.readthedocs.io), [ty](https://docs.astral.sh/ty/), [Ruff](https://docs.astral.sh/ruff/).

**Spec:** [2026-12-20-cap40-windows-ingestion-gui-hardening-design.md](../specs/2026-12-20-cap40-windows-ingestion-gui-hardening-design.md) *(and locked UX contract [2026-12-20-cap40-ux-contract.md](../specs/2026-12-20-cap40-ux-contract.md), `Status: UX APPROVED (2026-12-20)`)*

## Table of Contents

- [Global Constraints](#global-constraints)
- [Review Focus](#review-focus)
- [Parallel Execution & Isolation Matrix](#parallel-execution--isolation-matrix)
- [Task 1: Feature 40.1 — `.doc` Magic-Byte Routing & Off-Thread OneDrive Hydration](#task-1-feature-401--doc-magic-byte-routing--off-thread-onedrive-hydration)
- [Task 2: Feature 40.2 — Full Source Content Preservation & Low-Yield PDF Guard](#task-2-feature-402--full-source-content-preservation--low-yield-pdf-guard)
- [Task 3: Feature 40.3 — Windows Default Browser (`UserChoice`) & Non-Automated Sign-In](#task-3-feature-403--windows-default-browser-userchoice--non-automated-sign-in)
- [Task 4: Feature 40.4a — Flet `1.1.4` Shared Primitives, Config Resilience & Safe Subprocesses](#task-4-feature-404a--flet-114-shared-primitives-config-resilience--safe-subprocesses)
- [Task 5: Feature 40.4b — View Monolith Headless Service Extraction & AST Gate Zero](#task-5-feature-404b--view-monolith-headless-service-extraction--ast-gate-zero)
- [Task 6: Feature 40.5a — All-View `SemanticPalette` Dark Mode, Copy Cleanup & Destructive Resets](#task-6-feature-405a--all-view-semanticpalette-dark-mode-copy-cleanup--destructive-resets)
- [Task 7: Feature 40.5b — Wizard, Source Library, Settings & Diagnostics Hardening](#task-7-feature-405b--wizard-source-library-settings--diagnostics-hardening)
- [Task 8: Feature 40.5c — Stale E2E Import Fix, Live Playwright Persistence & Vision Goldfish Gate](#task-8-feature-405c--stale-e2e-import-fix-live-playwright-persistence--vision-goldfish-gate)

## Global Constraints

- **100% Gherkin BDD:** Zero standalone `def test_*` functions; every test is paired 1:1 with a `.feature` file via `@scenario` under the 9-domain taxonomy (`tests/features/<domain>/<topic>.feature` + `tests/step_defs/<domain>/test_<topic>.py`).
- **Toolchain (`uv` exclusively):** Never invoke bare `python`, `pip`, `pipx`, `poetry`, or `virtualenv`. Emit ASCII-only stdout in `src/` and `scripts/` for Windows `cp1252` parity.
- **Static UX AST Gate:** `uv run scripts/audit_ux_patterns.py` MUST exit with **0 violations** at completion (currently 10 violations: 1 competing `ft.FilePicker()` at `add_sync_wizard.py:971` + 9 sync `iterdir()`/`read_text()`/`write_text()` calls across `add_sync_wizard.py`, `compact_notebook.py`, `merge_notebooks.py`, and `source_library.py`).
- **Flet `1.1.4` API Invariants:** Wrap non-supporting controls with `with_semantics(label, control)` (`ft.Semantics`); put bottom padding on enclosing `ft.Container` (never `padding=` on `ft.Column`); size `Source Preview` via `ft.Container(width=880)` inside `ft.AlertDialog` (never `max_width=`); register `ft.Clipboard()` via `page.services.append(...)`; open URLs via `ft.UrlLauncher().launch_url()`; show Undo snackbars via `page.show_dialog(ft.SnackBar(...))`.
- **Stage D Gate:** Do **not** begin `src/` implementation until the Stage C Docs-Only Review PR (`docs/cap40-review`) is approved and merged on GitHub.

## Review Focus

1. **OLE2 `.doc` renamed to `.docx`:** `DocxParser` must sniff stream magic bytes before invoking `python-docx`, rewind to offset `0`, and distinguish `0`-byte hydrating streams from truncated ZIPs.
2. **Producer drift to 280-char preview:** Any new/existing candidate producer omitting full `"content"` must fail the `build_candidate_dict(...)` contract check rather than silently truncating Step 2 bundles.
3. **OneDrive offline hydration thread leak:** Cancelling or timing out a batch of cloud-only placeholders must stop spawning threads via cooperative `cancel_event` + batch deadline inside a single coordinator worker.
4. **Orphaned browser process / `SingletonLock` on Sign-In cancel:** Rapid double-clicks across Settings/Compact/Merge must be blocked by `_is_authenticating`, and Cancel/Timeout/shutdown must terminate the child process and clear stale locks.
5. **Flet `1.1.4` kwarg & worker-thread regressions:** Passing unsupported kwargs (`semantics_label=` on non-supporting controls, `padding=` on `ft.Column`, `max_width=` on `ft.AlertDialog`) or calling `.update()` from worker threads must be caught by automated tests and `scripts/audit_ux_patterns.py`.

## Parallel Execution & Isolation Matrix

| Wave | Task(s) | Feature | Touched Code Scopes | Execution Classification | Merge / Coupling Rationale |
| :---: | :--- | :--- | :--- | :--- | :--- |
| **1** | **Task 1** | **40.1** | `domain/exceptions.py`, `extractors/parsers.py`, `utils/cloud_placeholders.py` | **Parallel across worktrees** (with Task 3) | Disjoint from browser runtime & GUI config |
| **1** | **Task 3** | **40.3** | `services/browser_runtime.py`, `services/auth_sessions.py`, `adapters/dynamic_scraper.py`, `gui/config.py` | **Parallel across worktrees** (with Task 1) | Disjoint from `parsers.py` & `cloud_placeholders.py` |
| **2** | **Task 2** | **40.2** | `extractors/parsers.py`, `services/candidate_contract.py` (new) | **Sequential** (after Task 1) | Shares `extractors/parsers.py` with Task 1 |
| **2** | **Task 4** | **40.4a** | `gui/theme.py`, `gui/universal_app.py`, `gui/help_linker.py`, `cli/bug_reporter.py`, `gui/config.py` | **Parallel within wave** (disjoint from Task 2; after Task 3) | Consumes `gui/config.py` updated in Task 3 |
| **3** | **Task 5** | **40.4b** | `services/source_library.py`, `gui/views/{add_sync_wizard,compact_notebook,merge_notebooks,source_library}.py` | **Sequential** (after Task 4) | Needs `with_semantics` & shared `ft.FilePicker` from Task 4 |
| **4** | **Task 6** | **40.5a** | `gui/views/*.py`, `gui/universal_app.py` | **Sequential** (after Task 5) | Edits same view monoliths after service extraction |
| **5** | **Task 7** | **40.5b** | `gui/views/{add_sync_wizard,source_library,settings_tools,compact_notebook,merge_notebooks,import_export}.py` | **Sequential** (after Task 6) | Hardens interaction logic on top of migrated palette/resets |
| **6** | **Task 8** | **40.5c** | `tests/e2e/gui/test_gui_full_matrix_e2e.py`, `tests/step_defs/e2e/test_cap40_gui_hardening_and_e2e_parity.py` | **Sequential** (final gate) | Requires all production changes merged before live E2E + Vision Goldfish |

---

### Task 1: Feature 40.1 — `.doc` Magic-Byte Routing & Off-Thread OneDrive Hydration

**Files:**
- Modify: `src/notebookbridge/domain/exceptions.py`
- Modify: `src/notebookbridge/extractors/parsers.py`
- Modify: `src/notebookbridge/utils/cloud_placeholders.py`
- Create: `tests/step_defs/sources_discovery/test_cap40_doc_and_onedrive_hydration.py`
- Planned Feature: `tests/features/sources_discovery/cap40_doc_and_onedrive_hydration.feature`

**Interfaces:**
- Consumes: `UnsupportedFormatError`, `DocumentCorruptedError` from `notebookbridge.domain.exceptions`.
- Produces:
  - `LegacyDocumentFormatError(UnsupportedFormatError)` with plain-English save-as-`.docx` message.
  - `DocxParser` header-byte sniffing (`D0 CF 11 E0 A1 B1 1A E1` OLE2, `50 4B 03 04` ZIP, `b""` retryable incomplete) with `seek(0)` rewind before `python-docx`.
  - `hydrate_cloud_placeholder(path: Path, *, timeout_s: float = 15.0, cancel_event: threading.Event | None = None, progress_callback: Callable[[str], None] | None = None, batch_deadline: float | None = None) -> HydrationResult` supporting cooperative cancellation without per-file unbounded `ThreadPoolExecutor` spawning.

- [ ] **Step 1: Write failing `pytest-bdd` step definitions for all 3 scenarios in `tests/features/sources_discovery/cap40_doc_and_onedrive_hydration.feature`**
  - Implement 1:1 `@scenario` bindings in `tests/step_defs/sources_discovery/test_cap40_doc_and_onedrive_hydration.py` (zero standalone `def test_*`).
  - Cover OLE2 `.doc`, OLE2 renamed to `.docx`, valid ZIP `.docx`, `0`-byte hydrating stream, truncated invalid ZIP, cooperative `cancel_event`, batch deadline, and non-silent `OSError` retry surfacing.
- [ ] **Step 2: Run tests to verify they fail**
  - Run: `uv run pytest tests/step_defs/sources_discovery/test_cap40_doc_and_onedrive_hydration.py -q --tb=short --no-cov`
  - Expected: FAIL (`LegacyDocumentFormatError` missing / magic-byte sniffing and cooperative cancellation unimplemented).
- [ ] **Step 3: Implement `LegacyDocumentFormatError`, `DocxParser` magic-byte sniffing, and cancellable `hydrate_cloud_placeholder(...)`**
  - Add `LegacyDocumentFormatError(UnsupportedFormatError)` in `src/notebookbridge/domain/exceptions.py`.
  - Sniff first 8 bytes and rewind (`seek(0)`) in `DocxParser` before invoking `python-docx`.
  - Update `hydrate_cloud_placeholder(...)` in `src/notebookbridge/utils/cloud_placeholders.py` to honor `cancel_event`, `progress_callback`, and `batch_deadline`.
- [ ] **Step 4: Run verification gates**
  - Run: `uv run pytest -p randomly --count=5 tests/step_defs/sources_discovery/test_cap40_doc_and_onedrive_hydration.py -q --tb=short --no-cov`
  - Run: `uv run ty check && uv run ruff check src/notebookbridge/domain/exceptions.py src/notebookbridge/extractors/parsers.py src/notebookbridge/utils/cloud_placeholders.py tests/step_defs/sources_discovery/test_cap40_doc_and_onedrive_hydration.py`
- [ ] **Step 5: Commit**
  - `git commit -m "feat(cap40): route legacy .doc by magic bytes and bound OneDrive hydration (40.1)"`

---

### Task 2: Feature 40.2 — Full Source Content Preservation & Low-Yield PDF Guard

**Files:**
- Create: `src/notebookbridge/services/candidate_contract.py`
- Modify: `src/notebookbridge/extractors/parsers.py`
- Create: `tests/step_defs/sources_discovery/test_cap40_pdf_preview_and_low_yield_guard.py`
- Planned Feature: `tests/features/sources_discovery/cap40_pdf_preview_and_low_yield_guard.feature`

**Interfaces:**
- Consumes: `PDFParser` output metadata from `notebookbridge.extractors.parsers`.
- Produces:
  - `build_candidate_dict(*, candidate_id: str, title: str, content: str, source_type: str, metadata: dict[str, object] | None = None, **extra: object) -> dict[str, object]` guaranteeing explicit full `"content"` separately from `content[:280]` `"content_preview"`.
  - `filter_selected_candidates(extracted_documents: Sequence[dict[str, object]], selected_ids: set[str], removed_ids: set[str]) -> list[dict[str, object]]`.
  - `PDFParser` extraction metadata keys: `char_count`, `page_count`, `chars_per_page`, `low_yield_warning` (triggered when `< 80` non-whitespace chars/page with images and OCR unavailable/still low yield).
  - `validate_cloud_storage_url(url: str) -> tuple[bool, str]` rejecting blank or non-`http(s)`/cloud-scheme URLs.

- [ ] **Step 1: Write failing `pytest-bdd` step definitions for all 4 scenarios in `tests/features/sources_discovery/cap40_pdf_preview_and_low_yield_guard.feature`**
  - Verify full `"content"` vs `<= 280` `"content_preview"`, `collect_documents` filtering against `selected_ids`/`removed_ids`, low-yield PDF metadata + `raw_pdf_passthrough` flag, and cloud URL validation.
- [ ] **Step 2: Run tests to verify they fail**
  - Run: `uv run pytest tests/step_defs/sources_discovery/test_cap40_pdf_preview_and_low_yield_guard.py -q --tb=short --no-cov`
  - Expected: FAIL (`candidate_contract` missing / low-yield metadata missing).
- [ ] **Step 3: Implement `candidate_contract.py` and low-yield OCR fallback metadata in `PDFParser`**
  - Keep `build_candidate_dict` strict (required keyword-only `content: str`, never deriving `content` from `content_preview`).
  - Attach `char_count`, `page_count`, `chars_per_page`, and `low_yield_warning` in `PDFParser`.
- [ ] **Step 4: Run verification gates**
  - Run: `uv run pytest -p randomly --count=5 tests/step_defs/sources_discovery/test_cap40_pdf_preview_and_low_yield_guard.py -q --tb=short --no-cov`
  - Run: `uv run ty check && uv run ruff check src/notebookbridge/services/candidate_contract.py src/notebookbridge/extractors/parsers.py tests/step_defs/sources_discovery/test_cap40_pdf_preview_and_low_yield_guard.py`
- [ ] **Step 5: Commit**
  - `git commit -m "feat(cap40): enforce full content candidate contract and low-yield PDF guard (40.2)"`

---

### Task 3: Feature 40.3 — Windows Default Browser (`UserChoice`) & Non-Automated Sign-In

**Files:**
- Modify: `src/notebookbridge/services/browser_runtime.py`
- Modify: `src/notebookbridge/services/auth_sessions.py`
- Modify: `src/notebookbridge/adapters/dynamic_scraper.py`
- Modify: `src/notebookbridge/gui/config.py`
- Create: `tests/step_defs/security_resilience/test_cap40_browser_runtime_selection.py`
- Planned Feature: `tests/features/security_resilience/cap40_browser_runtime_selection.feature`

**Interfaces:**
- Consumes: Injectable registry reader callable for unit-testing Windows `HKCU\Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice` `ProgId`.
- Produces:
  - `detect_os_default_browser(preferred_browser: str = "auto", prog_id_reader: Callable[[], str | None] | None = None) -> tuple[str, str]`.
  - `build_default_launch_args(platform_name: str | None = None) -> list[str]` (strips `--disable-setuid-sandbox` and `--no-sandbox` on `win32` and `darwin`, retains on `linux`; reused by `dynamic_scraper.py`).
  - `AppConfig.preferred_browser: str = "auto"` persisted in `config.json`.
  - Single-flight `_is_authenticating` lock, `subprocess.Popen` real browser launch with dedicated `--user-data-dir`, and `clean_stale_locks(profile_dir: Path)` cleanup in `try/finally` on Cancel/Timeout/shutdown.

- [ ] **Step 1: Write failing `pytest-bdd` step definitions for all 4 scenarios in `tests/features/security_resilience/cap40_browser_runtime_selection.feature`**
  - Cover `ChromeHTML`, `MSEdgeHTM`, `FirefoxURL` fallback, `preferred_browser` override persistence, `win32`/`darwin`/`linux` launch args in both `browser_runtime` and `dynamic_scraper`, single-flight guard + `Popen` cleanup, and Step 3 destination preference / [AnythingLLM](https://anythingllm.com) key validation.
- [ ] **Step 2: Run tests to verify they fail**
  - Run: `uv run pytest tests/step_defs/security_resilience/test_cap40_browser_runtime_selection.py -q --tb=short --no-cov`
  - Expected: FAIL (`detect_os_default_browser` / `build_default_launch_args` / `preferred_browser` missing).
- [ ] **Step 3: Implement `detect_os_default_browser`, `build_default_launch_args`, `preferred_browser`, and single-flight `Popen` auth cleanup**
  - Share `build_default_launch_args()` between `browser_runtime.py` and `dynamic_scraper.py`.
  - Ensure `auth_sessions.py` terminates spawned browser process and calls `clean_stale_locks()` in `finally`.
- [ ] **Step 4: Run verification gates**
  - Run: `uv run pytest -p randomly --count=5 tests/step_defs/security_resilience/test_cap40_browser_runtime_selection.py -q --tb=short --no-cov`
  - Run: `uv run ty check && uv run ruff check src/notebookbridge/services/browser_runtime.py src/notebookbridge/services/auth_sessions.py src/notebookbridge/adapters/dynamic_scraper.py src/notebookbridge/gui/config.py tests/step_defs/security_resilience/test_cap40_browser_runtime_selection.py`
- [ ] **Step 5: Commit**
  - `git commit -m "feat(cap40): add Windows UserChoice browser detection and non-automated sign-in (40.3)"`

---

### Task 4: Feature 40.4a — Flet `1.1.4` Shared Primitives, Config Resilience & Safe Subprocesses

**Files:**
- Modify: `src/notebookbridge/gui/theme.py`
- Modify: `src/notebookbridge/gui/universal_app.py`
- Modify: `src/notebookbridge/gui/config.py`
- Modify: `src/notebookbridge/gui/help_linker.py`
- Modify: `src/notebookbridge/cli/bug_reporter.py`
- Create: `tests/step_defs/core_domain/test_cap40_flet_api_and_service_boundaries.py`
- Planned Feature: `tests/features/core_domain/cap40_flet_api_and_service_boundaries.feature`

**Interfaces:**
- Produces:
  - `with_semantics(label: str, control: ft.Control) -> ft.Semantics` in `gui/theme.py`.
  - `ft.ScrollbarTheme(thumb_visibility=True)` in `build_light_theme()` and `build_dark_theme()`.
  - Ordered modal stack `list[ft.AlertDialog]` (replacing `set[int]`) in `gui/universal_app.py`.
  - `set_status_bar(text: str, progress: float = 0.0)` normalizing `> 1.0` via `/ 100.0`, clamping to `[0.0, 1.0]`, and setting `visible=False` at idle `0.0`.
  - `ft.Clipboard()` via `page.services.append(...)`, `ft.UrlLauncher().launch_url()`, and `page.show_dialog(ft.SnackBar(...))`.
  - Safe `config.json` cold-start fallback coercing malformed `schema_version` to `2` with warning banner.
  - `html.escape(anchor, quote=True)` in `HelpLinker`.
  - `shutil.which("gh")` with `timeout=30.0` and redacted stderr in `cli/bug_reporter.py`.

- [ ] **Step 1: Write failing `pytest-bdd` step definitions for scenarios 2–4 in `tests/features/core_domain/cap40_flet_api_and_service_boundaries.feature`**
  - Verify `with_semantics`, `ScrollbarTheme`, `Clipboard`/`UrlLauncher`/`SnackBar` Flet `1.1.4` APIs, corrupted `config.json` fallback, ordered modal stack, `set_status_bar` clamping, `HelpLinker` escaping, single `_update_ui()` emission, atomic cloud backup collision suffixing, and safe `gh` subprocess invocation.
- [ ] **Step 2: Run tests to verify they fail**
  - Run: `uv run pytest tests/step_defs/core_domain/test_cap40_flet_api_and_service_boundaries.py -q --tb=short --no-cov`
- [ ] **Step 3: Implement shared Flet `1.1.4` primitives, config fallback, HTML escaping, and safe `gh` reporting**
- [ ] **Step 4: Run verification gates**
  - Run: `uv run pytest -p randomly --count=5 tests/step_defs/core_domain/test_cap40_flet_api_and_service_boundaries.py -q --tb=short --no-cov`
  - Run: `uv run ty check && uv run ruff check src/notebookbridge/gui/theme.py src/notebookbridge/gui/universal_app.py src/notebookbridge/gui/config.py src/notebookbridge/gui/help_linker.py src/notebookbridge/cli/bug_reporter.py`
- [ ] **Step 5: Commit**
  - `git commit -m "feat(cap40): harden Flet 1.1.4 primitives, config fallback, and safe subprocesses (40.4a)"`

---

### Task 5: Feature 40.4b — View Monolith Headless Service Extraction & AST Gate Zero

**Files:**
- Modify: `src/notebookbridge/services/source_library.py`
- Modify: `src/notebookbridge/gui/views/add_sync_wizard.py` (clear 7 violations: lines `971`, `1543`, `1590`, `1622`, `2279`, `2295`, `3296`)
- Modify: `src/notebookbridge/gui/views/compact_notebook.py` (clear line `719`)
- Modify: `src/notebookbridge/gui/views/merge_notebooks.py` (clear line `1154`)
- Modify: `src/notebookbridge/gui/views/source_library.py` (clear line `569`)
- Modify: `tests/step_defs/core_domain/test_cap40_flet_api_and_service_boundaries.py` (enable scenario 1: AST gate == 0)

**Interfaces:**
- Consumes: Shared `ft.FilePicker` owned by `universal_app.py` (Task 4); `with_semantics` from `gui/theme.py`.
- Produces: Headless service helpers on `SourceLibraryService` (including shared YAML frontmatter strip helper and atomic file read/write/list operations) replacing all 9 direct synchronous filesystem calls in `gui/views/`.

- [ ] **Step 1: Add scenario 1 assertion verifying `scripts/audit_ux_patterns.py` exits `0` with zero violations**
- [ ] **Step 2: Run `uv run scripts/audit_ux_patterns.py` to confirm all 10 baseline violations**
- [ ] **Step 3: Extract the 9 sync filesystem calls into `SourceLibraryService` and remove competing `ft.FilePicker()` at `add_sync_wizard.py:971`**
- [ ] **Step 4: Run verification gates**
  - Run: `uv run scripts/audit_ux_patterns.py` (Expected: exit `0`, zero output violations)
  - Run: `uv run pytest -p randomly --count=5 tests/step_defs/core_domain/test_cap40_flet_api_and_service_boundaries.py -q --tb=short --no-cov`
  - Run: `uv run ty check && uv run ruff check src/notebookbridge/services/source_library.py src/notebookbridge/gui/views/`
- [ ] **Step 5: Commit**
  - `git commit -m "refactor(cap40): extract view filesystem I/O to services and clear AST gate (40.4b)"`

---

### Task 6: Feature 40.5a — All-View `SemanticPalette` Dark Mode, Copy Cleanup & Destructive Resets

**Files:**
- Modify: `src/notebookbridge/gui/universal_app.py` (`_sync_reauth_banner`, `_sync_error_banner` re-sync on `apply_theme_mode()`)
- Modify: `src/notebookbridge/gui/views/add_sync_wizard.py`
- Modify: `src/notebookbridge/gui/views/compact_notebook.py`
- Modify: `src/notebookbridge/gui/views/merge_notebooks.py`
- Modify: `src/notebookbridge/gui/views/settings_tools.py`
- Modify: `src/notebookbridge/gui/views/source_library.py`
- Modify: `src/notebookbridge/gui/views/import_export.py`
- Create: `tests/step_defs/e2e/test_cap40_gui_hardening_and_e2e_parity.py`
- Planned Feature: `tests/features/e2e/cap40_gui_hardening_and_e2e_parity.feature`

**Interfaces:**
- Consumes: `get_semantic_palette(is_dark)` and `with_semantics` from `gui/theme.py` (Task 4).
- Produces: `_reset_target_selection_state()` on `CompactNotebookView` and `MergeNotebooksView`; zero hardcoded `ft.Colors.*_{50,100,300,600,700,800,900}` light-mode tokens on Dark surfaces; Plain-English Copy Table compliance (`[OK]`/`[WARN]`, `ContentLossGuardrail`, `Preflight Health Check`, `zero-PII`, duplicate `"+ "`, `setup_completed=False` removed).

- [ ] **Step 1: Write failing `pytest-bdd` step definitions for scenarios 1–2 of `cap40_gui_hardening_and_e2e_parity.feature`**
- [ ] **Step 2: Run tests to verify they fail**
  - Run: `uv run pytest tests/step_defs/e2e/test_cap40_gui_hardening_and_e2e_parity.py -q --tb=short --no-cov`
- [ ] **Step 3: Migrate ~65+ hardcoded light-mode color tokens, re-sync banners in `apply_theme_mode()`, enforce plain-English copy, and wire `_reset_target_selection_state()` + case-insensitive Merge/Create guards**
- [ ] **Step 4: Run verification gates**
  - Run: `uv run pytest -p randomly --count=5 tests/step_defs/e2e/test_cap40_gui_hardening_and_e2e_parity.py -q --tb=short --no-cov`
  - Run: `uv run scripts/audit_ux_patterns.py && uv run ty check && uv run ruff check src/notebookbridge/gui/`
- [ ] **Step 5: Commit**
  - `git commit -m "feat(cap40): migrate views to SemanticPalette and enforce target resets (40.5a)"`

---

### Task 7: Feature 40.5b — Wizard, Source Library, Settings & Diagnostics Hardening

**Files:**
- Modify: `src/notebookbridge/gui/views/add_sync_wizard.py` (single-flight guards, focus-preserving filter `TextField`, `Source Preview` `ft.Container(width=880)`, inline hydration status + collapsed `Skipped files` `ExpansionTile`, `raw_pdf_passthrough` toggle, `build_candidate_dict` wiring)
- Modify: `src/notebookbridge/gui/views/source_library.py` (bounded `ListView`/pagination, `on_select` parity, ISO date validation, batch removal summary, ledger warnings)
- Modify: `src/notebookbridge/gui/views/settings_tools.py` (`preferred_browser` dropdown, `whisper_model_dropdown` persistence, IMAP inline validation, `activity_log_list` 500-entry cap, `clipboard_ok` feedback)
- Modify: `src/notebookbridge/gui/views/compact_notebook.py` & `src/notebookbridge/gui/views/merge_notebooks.py` (refresh/resolve/unextractable errors, timestamped backup default)
- Modify: `src/notebookbridge/gui/views/import_export.py` (plain-English switch copy)
- Modify: `tests/step_defs/e2e/test_cap40_gui_hardening_and_e2e_parity.py` (scenario 3)

**Interfaces:**
- Consumes: `hydrate_cloud_placeholder` (Task 1), `build_candidate_dict` / `filter_selected_candidates` / `validate_cloud_storage_url` (Task 2), `detect_os_default_browser` / `preferred_browser` (Task 3).

- [ ] **Step 1: Add failing scenario 3 step definitions in `test_cap40_gui_hardening_and_e2e_parity.py`**
- [ ] **Step 2: Run tests to verify they fail**
- [ ] **Step 3: Wire Task 1–3 backend helpers and apply all Step 1–3, Source Library, Settings, and Diagnostics hardening controls**
  - Ensure `wiz_path_input` and `modal_review_staged` filter `TextField` remain mounted outside rebuilt containers (`R7-01`).
  - Ensure `ft.Container(padding=ft.Padding.only(bottom=24))` provides bottom scroll clearance.
- [ ] **Step 4: Run verification gates**
  - Run: `uv run pytest -p randomly --count=5 tests/step_defs/e2e/test_cap40_gui_hardening_and_e2e_parity.py -q --tb=short --no-cov`
  - Run: `uv run scripts/audit_ux_patterns.py && uv run ty check && uv run ruff check src/notebookbridge/gui/`
- [ ] **Step 5: Commit**
  - `git commit -m "feat(cap40): harden wizard, source library, settings, and diagnostics views (40.5b)"`

---

### Task 8: Feature 40.5c — Stale E2E Import Fix, Live Playwright Persistence & Vision Goldfish Gate

**Files:**
- Modify: `tests/e2e/gui/test_gui_full_matrix_e2e.py` (remove stale `StateDiagnosticsWorkspace` import at lines `29, 398` — `R8-04`)
- Modify: `tests/step_defs/e2e/test_cap40_gui_hardening_and_e2e_parity.py` (scenario 4)
- Verify: `.github/workflows/ci_macos_nightly.yml` (`--onedir` binary path check for Issue `#17` / PR #20)

- [ ] **Step 1: Remove stale `StateDiagnosticsWorkspace` import in `tests/e2e/gui/test_gui_full_matrix_e2e.py` and add scenario 4 step definitions**
- [ ] **Step 2: Run live Playwright E2E persistence suite across `1280x720` and `960x640` in Light and Dark modes**
  - Run: `uv run pytest tests/e2e/gui/ -m gui_e2e -q --tb=short`
  - Run: `uv run scripts/capture_gui_snapshots.py --strict`
- [ ] **Step 3: Run read-only Vision Goldfish audit against `DESIGN.md` (`Operate` mode, `P0`–`P3` rubric)**
  - Gate fails on any `P0`/`P1` finding; append deferred `P2`/`P3` items to `docs/backlog/tech-debt-register.md`.
- [ ] **Step 4: Run full pre-commit validation gate & docs integrity**
  - Run: `./scripts/validate_all.sh`
  - Run: `uv run python scripts/verify_docs_integrity.py`
  - Run: `uv run scripts/audit_ux_patterns.py` (0 violations)
- [ ] **Step 5: Commit**
  - `git commit -m "test(cap40): fix stale E2E import and pass live Playwright + Vision Goldfish gates (40.5c)"`

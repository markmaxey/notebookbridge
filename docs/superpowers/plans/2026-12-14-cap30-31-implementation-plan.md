# Capabilities 30 & 31 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
>
> **Stage D Kickoff Prerequisite:** Once the Stage C Docs-Only Review PR (`docs/cap30-cap31-review`) is approved and merged into `master`, the Stage D kickoff MUST confirm the user's **Execution Mode** (`Interactive` vs. `Overnight / Unattended`) and **Context-Transition Strategy** (`New Top-Level Session [default]` vs. optional post-phase `Self-Compaction`) before executing Task 1.

**Goal:** Implement Capability 30 (`v3.6.0`: logical content hashing, versioned replacement with periodic report exemption, mutation-triggered compaction with before/after & per-source capacity metrics, cross-OS/WSL hardening, and promoted tech debt `TD-001`/`TD-002`/`TD-003`/`TD-021`/`TD-022`) and Capability 31 (`v3.7.0`: live [Google NotebookLM](https://notebooklm.google.com) workspace discovery/targeting/merge, CLI+GUI metrics feedback, CLI-to-GUI parity, Quick Ingest + Diff Preview, OS-native background scheduling, user-first [README.md](../../../README.md) + GUI/CLI Quick Starts, and zero-dependency Python LLOC telemetry) using 100% Gherkin BDD.

**Architecture:** Changes preserve strict unidirectional layering in [src/notebookbridge/](../../../src/notebookbridge/): pure stdlib logic in [domain/](../../../src/notebookbridge/domain/) (zero third-party imports), orchestration and compaction in [services/](../../../src/notebookbridge/services/), OS/protocol adapters in [adapters/](../../../src/notebookbridge/adapters/) and [extractors/](../../../src/notebookbridge/extractors/), and reactive UI state/controls in [gui/](../../../src/notebookbridge/gui/). Capability 30 ships first (`v3.6.0` milestone gate), followed sequentially by Capability 31 (`v3.7.0` milestone gate).

**Tech Stack:** Python 3.11+, [uv](https://docs.astral.sh/uv/), [ty](https://docs.astral.sh/ty/), [Ruff](https://docs.astral.sh/ruff/), [pytest](https://docs.pytest.org), [pytest-bdd](https://pytest-bdd.readthedocs.io), [Flet](https://flet.dev), [Playwright](https://playwright.dev), [BeautifulSoup](https://www.crummy.com/software/BeautifulSoup/), [Tesseract](https://github.com/tesseract-ocr/tesseract), and stdlib `tokenize`/`unicodedata`/`hashlib`/`subprocess`.

**Spec:** [2026-12-14-cap30-31-design-spec.md](../specs/2026-12-14-cap30-31-design-spec.md) (Pre-Mortem: [2026-12-14-cap30-31-pre-mortem-audit.md](../specs/2026-12-14-cap30-31-pre-mortem-audit.md); WSJF Matrix: [0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md))

---

## Table of Contents

- [Global Constraints](#global-constraints)
- [Review Focus](#review-focus)
- [Parallel Execution & Isolation Matrix](#parallel-execution--isolation-matrix)
- [Wave 1: Capability 30 (Target v3.6.0)](#wave-1-capability-30-target-v360)
  - [Task 1 (Story 30.1.1): Logical Normalization, State Schema, `StateEntry.url` & Windows Atomic Replace](#task-1-story-3011-logical-normalization-state-schema-stateentryurl--windows-atomic-replace)
  - [Task 2 (Story 30.1.2): Scoped Deduplication, Version Families & Periodic Report Exemption](#task-2-story-3012-scoped-deduplication-version-families--periodic-report-exemption)
  - [Task 3 (Story 30.2.1): Mutation-Triggered Compaction, Capacity Re-Packing & Two-Phase Prune](#task-3-story-3021-mutation-triggered-compaction-capacity-re-packing--two-phase-prune)
  - [Task 4 (Story 30.3.1): OS-Native Playwright Profiles, WSL Web Fallback, Process-Tree Kill & Windows Tesseract](#task-4-story-3031-os-native-playwright-profiles-wsl-web-fallback-process-tree-kill--windows-tesseract)
  - [Task 5 (Story 30.4.1): Extractor Fallbacks, Zero-PII Wizard Scrub & Event-Wait TrayScheduler (`TD-001`–`TD-003`, `TD-021`)](#task-5-story-3041-extractor-fallbacks-zero-pii-wizard-scrub--event-wait-trayscheduler-td-001td-003-td-021)
  - [Task 6 (Milestone 30.M): Capability 30 Architecture Sync, Tech Debt Update & `v3.6.0` Release Gate](#task-6-milestone-30m-capability-30-architecture-sync-tech-debt-update--v360-release-gate)
- [Wave 2: Capability 31 (Target v3.7.0)](#wave-2-capability-31-target-v370)
  - [Task 7 (Story 31.1.1): Protocol & Provider Extensions (`list_notebooks`, `list_sources`, `delete_source`)](#task-7-story-3111-protocol--provider-extensions-list_notebooks-list_sources-delete_source)
  - [Task 8 (Story 31.1.2): Live GUI Inventory, Single-Target Compaction, Unextractable Preservation & Merge Guard](#task-8-story-3112-live-gui-inventory-single-target-compaction-unextractable-preservation--merge-guard)
  - [Task 9 (Story 31.2.1): CLI-to-GUI Parity Controls (JSON Source-File, Watchlist CRUD, State Upsert & Auth Options)](#task-9-story-3121-cli-to-gui-parity-controls-json-source-file-watchlist-crud-state-upsert--auth-options)
  - [Task 10 (Story 31.2.2): Shared `active_notebook`, Quick Ingest Drawer, Diff Preview & 1-Click Re-Auth](#task-10-story-3122-shared-active_notebook-quick-ingest-drawer-diff-preview--1-click-re-auth)
  - [Task 11 (Story 31.4.1): Cross-Platform OS Background Scheduling (`crontab`, `launchd`, `schtasks`) & GUI Schedule Controls](#task-11-story-3141-cross-platform-os-background-scheduling-crontab-launchd-schtasks--gui-schedule-controls)
  - [Task 12 (Story 31.3.1): Zero-Dependency `measure_lloc.py` & Validation Gate Integration](#task-12-story-3131-zero-dependency-measure_llocpy--validation-gate-integration)
  - [Task 13 (Story 31.3.2): User-First `README.md`, GUI/CLI Quick Starts & LLOC Metrics Sync](#task-13-story-3132-user-first-readmemd-guicli-quick-starts--lloc-metrics-sync)
  - [Task 14 (Milestone 31.M): Capability 31 `v3.7.0` Release Gate, Archiving & ADR Sync](#task-14-milestone-31m-capability-31-v370-release-gate-archiving--adr-sync)

---

## Global Constraints

- **Zero new dependencies:** Add zero PyPI packages to [pyproject.toml](../../../pyproject.toml); use only Python 3.11+ stdlib (`hashlib`, `re`, `unicodedata`, `tokenize`, `os`, `sys`, `pathlib`, `subprocess`, `threading`) and existing runtime libraries.
- **Pure domain boundary:** Modules in [src/notebookbridge/domain/](../../../src/notebookbridge/domain/) MUST contain zero third-party imports and zero imports from `services/`, `adapters/`, `extractors/`, `gui/`, or `cli/`.
- **100% Gherkin BDD AST compliance:** Every test under `tests/step_defs/<domain>/test_<topic>.py` MUST map 1:1 to `tests/features/<domain>/<topic>.feature`, contain zero standalone `def test_*` functions without `@scenario`, and pass `test_bdd_compliance_cross_platform_gui_e2e.py`.
- **Toolchain & determinism gates:** Every Story MUST pass `uv run pytest -q --tb=short --no-cov`, `uv run pytest -p randomly --count=5 <touched_tests>`, `uv run ty check src`, `uv run ruff check .`, and `uv run ruff format --check .`.
- **Cross-OS & ASCII parity:** Emit ASCII-only CLI/script `print()` output (`cp1252` safe), mark executable scripts `chmod +x` (`EXE001`), and use `Event.wait` instead of fixed `sleep` loops.
- **Doc integrity (ADR 0015):** All active Markdown docs must satisfy [verify_docs_integrity.py](../../../scripts/verify_docs_integrity.py) (document-relative links for real files, backticked virtual/uncreated paths, `## Table of Contents`, and first-mention third-party homepages).

---

## Review Focus

1. **Concatenated & periodic report names (`2026Q1_Earnings.pdf`, `FY2025Q4_Summary.docx`, `Daily_Brief_2026-01-15.md`, `Weekly_Status_W02_2026.md`, `Monthly_Summary_2026-01.pdf`)**: Without lookaround handling `(?:\d{4})` and `monthly|weekly|daily|W\d{1,2}`, periodic reports could have ISO dates stripped as version markers and be overwritten; pinned in Task 2 (`test_logical_idempotency_and_versioning.py`).
2. **Markdown `~~~` vs ```` ``` ```` fenced code blocks**: Whitespace collapsing outside code blocks must track the opening fence character and minimum fence length so nested backticks inside `~~~` fences do not prematurely close the fence and corrupt indentation; pinned in Task 2.
3. **Unauthenticated or DOM-drifted live notebook refresh**: When `PlaywrightNotebookLMGateway.list_notebooks()` raises `InterfaceDriftError` or unauthenticated `ValidationError`, the GUI must surface manual-entry fallback / 1-click re-auth rather than crashing the background thread; pinned in Task 8 and Task 10.
4. **Partial Phase 1 upload failure during mutation compaction & zero-capacity guard**: If bundle 2 of 2 fails to upload, bundle 1 must not trigger `delete_source` on existing remote sources and `state.json` must remain untouched; `SourceCapacityMetric` must guard `capacity_limit_words <= 0` without `ZeroDivisionError`; pinned in Task 3.
5. **WSL `/mnt/c/...` Chromium locks, inactive WSL `cron` daemon, & `tokenize` docstrings**: Passing `/mnt/*` under WSL must warn/reject cleanly, `OSSchedulerAdapter` must preserve existing user `crontab` entries via `# BEGIN/END NOTEBOOKBRIDGE SCHEDULE` markers and detect stopped WSL `cron`, and `measure_lloc.py` must ignore module/class/function AST docstrings and `NL` continuation lines; pinned in Task 4, Task 11, and Task 12.

---

## Parallel Execution & Isolation Matrix

| Unit / Story | Execution Classification | Disjoint / Shared Files & Dependencies | Coordinator / Worktree Rule |
| :--- | :--- | :--- | :--- |
| **Task 1 (30.1.1)** | **Sequential (Wave 1 Root)** | Touches `domain/models.py`, `domain/state.py`, `domain/watchlist.py`, `adapters/atomic_json_state.py`, `test_logical_idempotency_and_versioning.py` | Must land before Task 2, Task 3, Task 4 |
| **Task 5 (30.4.1)** | **Parallel across worktrees** or **Parallel within a worktree (disjoint files + Coordinator-serialized commits)** | Touches `extractors/parsers.py`, `gui/wizard.py`, `adapters/tray_scheduler.py`, `test_tech_debt_extractor_wizard_tray_fixes.py` | Zero file overlap with Tasks 1–4; can run concurrently with Wave 1 |
| **Task 2 (30.1.2)** | **Parallel within a worktree (disjoint files + Coordinator-serialized commits)** *(with Task 4 & Task 5 after Task 1)* | Touches `domain/models.py` (version helpers), `services/deduplication_service.py`, `test_logical_idempotency_and_versioning.py` | Depends on Task 1; must finish before Task 3 |
| **Task 4 (30.3.1)** | **Parallel within a worktree (disjoint files + Coordinator-serialized commits)** *(with Task 2 & Task 5 after Task 1)* | Touches `adapters/playwright_gateway.py`, `gui/universal_app.py`, `services/subprocess_guard.py`, `adapters/ocr_engine.py`, `test_cross_os_wsl_hardening.py` | Consumes `normalize_source_id_key` from Task 1 |
| **Task 3 (30.2.1)** | **Sequential** *(after Task 2)* | Touches `services/notebook_compaction.py`, `gui/pipeline.py`, `test_mutation_triggered_compaction.py` | Depends on Task 1 (`StateEntry`) & Task 2 (`DeduplicationService`) |
| **Task 6 (30.M)** | **Sequential (Cap 30 Gate)** | Release bump `3.6.0`, `tech-debt-register.md`, `0009` ADR, `./scripts/validate_all.sh`, CI watch | Blocks Wave 2 start until Cap 30 is green |
| **Task 7 (31.1.1)** | **Sequential (Wave 2 Root)** | Touches `domain/protocols.py`, `domain/target.py`, `adapters/playwright_gateway.py`, `adapters/target_provider.py`, `gui/targets.py`, `test_live_notebooklm_sync_and_merge.py` | Must land before Task 8, Task 9, Task 10 |
| **Task 11 (31.4.1)** | **Parallel across worktrees** or **Parallel within a worktree (disjoint files + Coordinator-serialized commits)** *(after Task 9)* | Touches `adapters/os_scheduler.py`, `cli/__init__.py` (`watch` schedule flags), `gui/workspaces/monitor_extract.py` (OS schedule card), `test_os_scheduled_background_sync.py` | Wait until Task 9 finishes `monitor_extract.py`; disjoint from Tasks 10 & 12 |
| **Task 12 (31.3.1)** | **Parallel across worktrees** or **Parallel within a worktree (disjoint files + Coordinator-serialized commits)** | Touches `scripts/measure_lloc.py`, `scripts/validate_all.sh`, `scripts/README.md`, `test_quickstart_docs_and_lloc_telemetry.py` | Zero overlap with Tasks 7–11; can run alongside Tasks 7–11 |
| **Task 8 (31.1.2)** | **Sequential** *(after Task 7)* | Touches `services/notebook_compaction.py`, `services/notebook_consolidation.py`, `cli/__init__.py` (metrics), `gui/workspaces/process_targets.py`, `test_live_notebooklm_sync_and_merge.py` | Shares `process_targets.py` with Task 9; must precede Task 9 |
| **Task 9 (31.2.1)** | **Sequential** *(after Task 8)* | Touches `gui/state.py`, `gui/workspaces/process_targets.py`, `gui/workspaces/monitor_extract.py`, `gui/workspaces/state_diagnostics.py`, `test_gui_cli_parity_and_quick_ingest.py` | Must precede Task 10 & Task 11 |
| **Task 10 (31.2.2)** | **Sequential** *(after Task 9)* | Touches `gui/state.py`, `gui/universal_app.py`, `gui/pipeline.py`, `test_gui_cli_parity_and_quick_ingest.py` | Consumes Task 7–9 workspace state & live inventory |
| **Task 13 (31.3.2)** | **Sequential** *(after Task 10, Task 11 & Task 12)* | Touches `README.md`, `docs/QUICKSTART_GUI.md`, `docs/QUICKSTART_CLI.md`, `docs/README.md`, `docs/architecture/6_Development_View.md`, `test_quickstart_docs_and_lloc_telemetry.py` | Runs `--update-docs` after all Cap 31 source changes |
| **Task 14 (31.M)** | **Sequential (Cap 31 Gate)** | Release bump `3.7.0`, `smart-docs` final sync, ADR/archive move, `./scripts/validate_all.sh`, CI watch | Final Cap 31 release closure |

---

## Wave 1: Capability 30 (Target `v3.6.0`)

### Task 1 (Story 30.1.1): Logical Normalization, State Schema, `StateEntry.url` & Windows Atomic Replace

**Files:**
- Modify: [src/notebookbridge/domain/models.py](../../../src/notebookbridge/domain/models.py) (`ContentHash`)
- Modify: [src/notebookbridge/domain/state.py](../../../src/notebookbridge/domain/state.py) (`StateEntry`, `SourceState`, `IngestionState`, `normalize_source_id_key`)
- Modify: [src/notebookbridge/domain/watchlist.py](../../../src/notebookbridge/domain/watchlist.py) (`SourceChangeStatus`)
- Modify: [src/notebookbridge/adapters/atomic_json_state.py](../../../src/notebookbridge/adapters/atomic_json_state.py) (`AtomicJsonStateRepository`)
- Create: `tests/step_defs/core_domain/test_logical_idempotency_and_versioning.py`
- Feature: [logical_idempotency_and_versioning.feature](../../../tests/features/core_domain/logical_idempotency_and_versioning.feature)

**Interfaces:**
- Consumes: `ContentHash`, `StateEntry`, `SourceState`, `IngestionState`, `SourceChangeStatus`
- Produces:
  - `ContentHash.from_logical_payload(cls, text: str) -> ContentHash`
  - `normalize_source_id_key(source_id: str) -> str`
  - `StateEntry(..., logical_hash: ContentHash | str | None = None, url: str = "")`
  - `SourceState(..., logical_hash: ContentHash | str | None = None)`
  - `IngestionState.register_source(self, source_id: str, content_hash: ContentHash | str, notebooklm_id: str, last_synced_at: str | None = None, *, url: str = "", logical_hash: ContentHash | str | None = None) -> StateEntry`
  - `SourceChangeStatus.VERSION_UPGRADE`, `SourceChangeStatus.SUPERSEDED_OLDER`

- [ ] **Step 1: Write the failing BDD test for `state.json` URL persistence & legacy `logical_hash` backfill**

Create `tests/step_defs/core_domain/test_logical_idempotency_and_versioning.py` binding `../../features/core_domain/logical_idempotency_and_versioning.feature` with `@scenario` for `"Persisting StateEntry url and backfilling logical_hash across state.json round-trips"`. Verify:
- Loading a legacy `state.json` lacking `"logical_hash"` and `"url"` succeeds with `entry.url == ""` and `entry.logical_hash == entry.content_hash`.
- Saving and reloading a new `StateEntry` with `url="https://example.com/spec"` and `logical_hash` preserves both fields in JSON and in memory.
- Also assert `normalize_source_id_key("C:\\docs\\spec.md") == "C:/docs/spec.md"` and `normalize_source_id_key("https://a.com/x\\y")` keeps URI scheme intact.
- Also assert simulated transient `PermissionError` on `Path.replace` retries and succeeds within `<= 0.5s`.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/core_domain/test_logical_idempotency_and_versioning.py -v --no-cov`
Expected: FAIL (`AttributeError` / missing `logical_hash`, `url` not persisted).

- [ ] **Step 3: Implement logical hash normalization, state fields, enum values & Windows retry**

1. In [models.py](../../../src/notebookbridge/domain/models.py): add `@classmethod def from_logical_payload(cls, text: str) -> ContentHash`:
   - `unicodedata.normalize("NFC", text)` and normalize `\r\n`/`\r` to `\n`.
   - Iterate lines tracking fence state (` ``` ` or `~~~ `, preserving fence char and min length `>= 3` until matching closing fence).
   - Inside fences: strip trailing line whitespace only (`line.rstrip(" \t")`), preserving leading indentation.
   - Outside fences: strip trailing whitespace, collapse `[ \t]+` -> `" "`, and collapse `3+` consecutive blank lines to `\n\n`.
   - Preserve character casing and hash UTF-8 bytes via `cls.from_payload(normalized)`.
2. In [state.py](../../../src/notebookbridge/domain/state.py):
   - Add `normalize_source_id_key(source_id: str) -> str`: if `"://"` in `source_id`, return `source_id.strip()`; else replace `"\\"` with `"/"` and normalize via `PurePosixPath` semantics without breaking Windows drive letters (`C:/...`).
   - Add `logical_hash: ContentHash | None = None` to `StateEntry` (coerced in `__post_init__` via `_coerce_content_hash` when provided) and `SourceState.__init__`.
   - Update `IngestionState.register_source` to accept keyword-only `url: str = ""` and `logical_hash: ContentHash | str | None = None` and store under `normalize_source_id_key(source_id)` (checking normalized key in `is_present` / `get_entry`).
3. In [watchlist.py](../../../src/notebookbridge/domain/watchlist.py): add `VERSION_UPGRADE = "VERSION_UPGRADE"` and `SUPERSEDED_OLDER = "SUPERSEDED_OLDER"` to `SourceChangeStatus`.
4. In [atomic_json_state.py](../../../src/notebookbridge/adapters/atomic_json_state.py):
   - `save()` writes `"url": entry.url` and `"logical_hash": str(entry.logical_hash or entry.content_hash)`.
   - `load()` reads `"url"` (default `""`) and `"logical_hash"` (backfilling from `"content_hash"` when absent/empty).
   - Replace `temp_path.replace(self.file_path)` with bounded retry helper `_replace_with_retry(temp_path, self.file_path)` retrying `PermissionError` up to 5 attempts (`0.02, 0.04, 0.08, 0.16, 0.20`s <= `0.50`s total).

- [ ] **Step 4: Run test and quality gates to verify pass**

Run:
- `uv run pytest tests/step_defs/core_domain/test_logical_idempotency_and_versioning.py -q --tb=short --no-cov`
- `uv run pytest -p randomly --count=5 tests/step_defs/core_domain/test_logical_idempotency_and_versioning.py --no-cov`
- `uv run ty check src && uv run ruff check . && uv run ruff format --check .`
Expected: PASS (zero non-`@scenario` `def test_*` functions).

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/domain/models.py src/notebookbridge/domain/state.py src/notebookbridge/domain/watchlist.py src/notebookbridge/adapters/atomic_json_state.py tests/step_defs/core_domain/test_logical_idempotency_and_versioning.py
git commit -m "feat(domain,state): add logical_hash, StateEntry.url persistence, and Windows replace retry"
```

---

### Task 2 (Story 30.1.2): Scoped Deduplication, Version Families & Periodic Report Exemption

**Files:**
- Modify: [src/notebookbridge/domain/models.py](../../../src/notebookbridge/domain/models.py) (`DocumentVersionInfo`, `is_periodic_report`, `parse_document_version`)
- Modify: [src/notebookbridge/services/deduplication_service.py](../../../src/notebookbridge/services/deduplication_service.py) (`DeduplicationResult`, `DeduplicationService`)
- Modify: `tests/step_defs/core_domain/test_logical_idempotency_and_versioning.py`

**Interfaces:**
- Consumes: `ContentHash.from_logical_payload`, `normalize_source_id_key`, `SourceChangeStatus.VERSION_UPGRADE`, `SourceChangeStatus.SUPERSEDED_OLDER`
- Produces:
  - `is_periodic_report(name: str) -> bool`
  - `DocumentVersionInfo(doc_family: str, version_key: tuple[int, tuple[int, ...]], raw_marker: str, is_periodic: bool)`
  - `parse_document_version(title_or_id: str) -> DocumentVersionInfo | None`
  - `DeduplicationResult(status: SourceChangeStatus, superseded_entry: StateEntry | None = None, doc_family: str = "", logical_hash: ContentHash | None = None)`
  - `DeduplicationService.classify_change_detailed(self, source: SourceDocument, state: IngestionState) -> DeduplicationResult`
  - `DeduplicationService.classify_source_change(self, source: SourceDocument, state: IngestionState) -> SourceChangeStatus`

- [ ] **Step 1: Add the 4 remaining failing `@scenario` tests to `test_logical_idempotency_and_versioning.py`**

Bind the remaining 4 scenarios from [logical_idempotency_and_versioning.feature](../../../tests/features/core_domain/logical_idempotency_and_versioning.feature):
1. `"Skipping re-upload when only whitespace or line endings change"` — assert `classify_source_change` returns `SourceChangeStatus.UNCHANGED` for identical `source_id`/`url` when CRLF -> LF and extra spaces/blank lines appear outside code fences.
2. `"Preserving semantic differences inside fenced code blocks and case changes"` — assert `MODIFIED` when fenced Python indentation or prose casing changes, and assert `NEW` when a *different* folder/path has identical content (`FR-02` scoped matching). Also cover `~~~` fences containing nested ```` ``` ```` lines (Review Focus #2).
3. `"Replacing an older versioned document locally and remotely when a newer version arrives"` — assert `classify_change_detailed` returns `VERSION_UPGRADE` with `superseded_entry.source_id == "Architecture_Spec_v1.md"` and `superseded_entry.notebooklm_id == "remote-v1"`, and that ingesting `v1` after `v2` returns `SUPERSEDED_OLDER`.
4. `"Preserving annual, quarterly, monthly, weekly, and daily reports without cross-period version replacement"` — assert `"Q2_2026_Earnings.pdf"`, `"2026Q1_Earnings.pdf"`, `"FY2025Q4_Summary.docx"`, `"Annual_Report_FY2026.pdf"`, `"Monthly_Summary_2026-02.pdf"`, `"Weekly_Status_W03_2026.md"`, and `"Daily_Brief_2026-01-16.md"` all return `NEW` with `is_periodic_report(...) is True` (Review Focus #1).

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/core_domain/test_logical_idempotency_and_versioning.py -v --no-cov`
Expected: FAIL (`ImportError` / `VERSION_UPGRADE` not returned).

- [ ] **Step 3: Implement `is_periodic_report`, `DocumentVersionInfo`, `parse_document_version` & scoped `DeduplicationService`**

1. In [models.py](../../../src/notebookbridge/domain/models.py):
   - Compile `_PERIODIC_REPORT_RE = re.compile(r"(?i)(?:^|[\s_./-]|(?:\d{4}))(?:Q[1-4]|quarterly|annual|monthly|weekly|daily|biweekly|semiannual|FY\d{2,4}|10-[KQ]|year[- ]end|W\d{1,2}|week[-_]?\d{1,2}|month[-_]?\d{1,2})(?:$|[\s_./-])")`.
   - Implement `is_periodic_report(name: str) -> bool` checking stem and full name.
   - Implement `DocumentVersionInfo` dataclass and `parse_document_version(title_or_id: str) -> DocumentVersionInfo | None`:
     - If `is_periodic_report(title_or_id)` is True, return `None` (never participates in version family replacement).
     - Strip extension, extract trailing/delimited version markers (`v1`, `v1.2.3`, `rev2`, `r3`, `draft-1`, `(2)`, ISO date `2025-01-15`), compute normalized `doc_family` (lowercased stem without marker) and comparable `version_key` (`(2, (major, minor, patch))` for semver/rev/copy, `(1, (year, month, day))` for ISO date).
2. In [deduplication_service.py](../../../src/notebookbridge/services/deduplication_service.py):
   - Implement `DeduplicationResult` dataclass and `classify_change_detailed(source, state)`:
     - Compute `logical_hash = ContentHash.from_logical_payload(source.content)` and normalized `norm_id = normalize_source_id_key(source.id)`.
     - First check scoped identity match: entry matching `norm_id` (via `normalize_source_id_key(entry.source_id)`) OR matching non-empty canonicalized `url`. If matched: compare `entry.logical_hash` (falling back to `entry.content_hash`) or raw hash -> `UNCHANGED` if equal, else `MODIFIED`.
     - Never return `UNCHANGED` across distinct `source_id`/`url` values (`FR-02`).
     - Next, if `parse_document_version(source.title or source.id)` returns `DocumentVersionInfo`: search state entries in the same `doc_family` (checking non-periodic entries); if `new_info.version_key > existing_info.version_key` return `VERSION_UPGRADE` with `superseded_entry=existing_entry`; if `new_info.version_key < existing_info.version_key` return `SUPERSEDED_OLDER`.
     - Otherwise return `NEW`.
   - Delegate `classify_source_change()` to `classify_change_detailed().status` and update `is_duplicate()` to treat `UNCHANGED` and `SUPERSEDED_OLDER` as skip/duplicate when `allow_url_update=True`.

- [ ] **Step 4: Run test and quality gates to verify pass**

Run:
- `uv run pytest tests/step_defs/core_domain/test_logical_idempotency_and_versioning.py -q --tb=short --no-cov`
- `uv run pytest -p randomly --count=5 tests/step_defs/core_domain/test_logical_idempotency_and_versioning.py --no-cov`
- `uv run ty check src && uv run ruff check . && uv run ruff format --check .`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/domain/models.py src/notebookbridge/services/deduplication_service.py tests/step_defs/core_domain/test_logical_idempotency_and_versioning.py
git commit -m "feat(dedup): add scoped logical_hash classification and version-family replacement"
```

---

### Task 3 (Story 30.2.1): Mutation-Triggered Compaction, Capacity Re-Packing & Two-Phase Prune

**Files:**
- Modify: [src/notebookbridge/domain/models.py](../../../src/notebookbridge/domain/models.py) (`SourceCapacityMetric`, `MutationMetrics`)
- Modify: [src/notebookbridge/services/notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py) (`CompactionResult`, `SingleNotebookCompactionEngine.apply_source_mutations`)
- Modify: [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py) (`PipelineCoordinator`)
- Create: `tests/step_defs/processing_targets/test_mutation_triggered_compaction.py`
- Feature: [mutation_triggered_compaction.feature](../../../tests/features/processing_targets/mutation_triggered_compaction.feature)

**Interfaces:**
- Consumes: `DeduplicationService`, `StateEntry`, `IngestionState`, `TargetProvider.upload_document`, `TargetProvider.delete_source` *(note: `delete_source` used via protocol/hasattr in Wave 1 and formalized on `TargetProvider` protocol in Task 7)*
- Produces:
  - `SourceCapacityMetric(source_id: str, title: str, word_count: int, byte_size: int, capacity_limit_words: int, capacity_used_pct: float, remaining_capacity_words: int)` + `.from_document(cls, doc: SourceDocument | ConsolidatedSource, capacity_limit_words: int = 500_000) -> SourceCapacityMetric`
  - `MutationMetrics(added_count: int = 0, updated_count: int = 0, deleted_count: int = 0, unchanged_skipped_count: int = 0, superseded_skipped_count: int = 0, unextractable_preserved_count: int = 0)`
  - `CompactionResult(..., deleted_remote_ids: list[str] = ..., uploaded_remote_ids: dict[str, str] = ..., skipped_unextractable: list[str] = ..., before_source_metrics: list[SourceCapacityMetric] = ..., after_bundle_metrics: list[SourceCapacityMetric] = ..., mutation_metrics: MutationMetrics = ...)` + `.format_metrics_summary() -> str`
  - `SingleNotebookCompactionEngine.apply_source_mutations(self, notebook_name: str, added_or_updated: Sequence[SourceDocument] = (), removed_source_ids: Sequence[str] = (), existing_sources: Sequence[SourceDocument] | None = None, target_provider: TargetProvider | None = None, archive_dir: Path | str | None = None, max_words: int | None = None, dry_run: bool = False, obsolete_remote_ids: Sequence[str] = ()) -> CompactionResult`

- [ ] **Step 1: Write the failing BDD tests in `tests/step_defs/processing_targets/test_mutation_triggered_compaction.py`**

Bind all 3 scenarios from [mutation_triggered_compaction.feature](../../../tests/features/processing_targets/mutation_triggered_compaction.feature):
1. `"Compacting and combining a newly added source into an existing under-capacity bundle"` — assert an existing 200-word bundle + newly added 150-word source with boilerplate compacts into 1 `ConsolidatedSource` bundle under `max_words=1000`, `StateEntry.notebooklm_id` stores the returned `remote_source_id` (not `notebook_name`), `before_source_metrics` / `after_bundle_metrics` record each source's `word_count`, `byte_size`, `capacity_limit_words`, `capacity_used_pct`, and `remaining_capacity_words` (guarding `capacity_limit_words <= 0` without `ZeroDivisionError`), and `mutation_metrics.added_count == 1`.
2. `"Re-compacting and re-packing remaining sources after version replacement or deletion"` — assert replacing `v1` with `v2` and passing `removed_source_ids=["doc_deleted"]` removes both `v1` and `doc_deleted` from the re-packed bundle, records `mutation_metrics.updated_count == 1` and `mutation_metrics.deleted_count == 1`, uploads Phase 1, and calls `delete_source` for obsolete remote IDs in Phase 2.
3. `"Preserving existing remote bundles if compacted replacement upload fails"` — assert when mock `TargetProvider.upload_document` raises `RuntimeError` on bundle 2 (Review Focus #4), `delete_source` is NEVER called (`0` calls) and `state.json` on disk remains identical to pre-mutation state.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/processing_targets/test_mutation_triggered_compaction.py -v --no-cov`
Expected: FAIL (`AttributeError: 'SingleNotebookCompactionEngine' object has no attribute 'apply_source_mutations'`).

- [ ] **Step 3: Implement `SourceCapacityMetric`, `MutationMetrics`, `apply_source_mutations()`, remote ID state tracking & two-phase safety**

1. In [models.py](../../../src/notebookbridge/domain/models.py): add pure domain dataclasses `SourceCapacityMetric` (with `.from_document(doc, capacity_limit_words=500_000)` computing `byte_size = len(doc.content.encode("utf-8"))`, `word_count`, `capacity_used_pct = round((word_count / capacity_limit_words) * 100.0, 2)` when `capacity_limit_words > 0` else `0.0`, and `remaining_capacity_words = max(0, capacity_limit_words - word_count)`) and `MutationMetrics`.
2. In [notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py):
   - Extend `CompactionResult` with `deleted_remote_ids`, `uploaded_remote_ids`, `skipped_unextractable`, `before_source_metrics`, `after_bundle_metrics`, `mutation_metrics`, and `format_metrics_summary()` formatting before/after words & `% saved`, bundle counts, mutation counts (`added`, `updated`, `deleted`, `unchanged_skipped`, `unextractable_preserved`), and per-source size + capacity usage lines.
   - Fix `compact_notebook()` so Phase 1 stores the returned `remote_id = target_provider.upload_document(notebook_id, bundle_doc)` into `StateEntry.notebooklm_id` (falling back to `notebook_name` only when `target_provider` is `None`), and populate `before_source_metrics` / `after_bundle_metrics`.
   - Implement `apply_source_mutations(...)`:
     - Build active working set from `existing_sources` (or `self._notebooks.get(notebook_name, [])`), track `added_count`, `updated_count`, `deleted_count`, remove `removed_source_ids` and any superseded `source_id`s, merge/replace with `added_or_updated`.
     - Populate `before_source_metrics` for every pre-compaction source using `effective_max_words = max_words or self.consolidation_service.default_max_words`.
     - Strip boilerplate + deduplicate paragraphs + call `self.consolidation_service.consolidate(deduped_docs, notebook_name=notebook_name, max_words=max_words)` and populate `after_bundle_metrics`.
     - If `dry_run`: return `CompactionResult` without backup, upload, deletion, or state save.
     - **Phase 0:** `create_local_backup(...)`.
     - **Phase 1:** Upload every compacted bundle via `target_provider.upload_document(notebook_id, bundle_doc)` capturing `uploaded_remote_ids[bundle.id] = remote_id`. If any upload raises, let exception propagate immediately (no Phase 2 deletion, no state save).
     - **Phase 2:** After 100% Phase 1 uploads succeed, prune `obsolete_remote_ids` (plus any superseded state `notebooklm_id` values not in `uploaded_remote_ids.values()`) via `delete_fn = getattr(target_provider, "delete_source", None)` and persist updated `IngestionState` (removing `removed_source_ids` / superseded IDs and registering active entries with `logical_hash` and `notebooklm_id=remote_id`).
3. In [pipeline.py](../../../src/notebookbridge/gui/pipeline.py):
   - Wire `PipelineCoordinator` ingestion helper (`run_target_compaction` / `execute_target_pipeline`) to call `SingleNotebookCompactionEngine.apply_source_mutations(...)` when `state.auto_compaction` is enabled.

- [ ] **Step 4: Run test and quality gates to verify pass**

Run:
- `uv run pytest tests/step_defs/processing_targets/test_mutation_triggered_compaction.py -q --tb=short --no-cov`
- `uv run pytest -p randomly --count=5 tests/step_defs/processing_targets/test_mutation_triggered_compaction.py --no-cov`
- `uv run ty check src && uv run ruff check . && uv run ruff format --check .`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/services/notebook_compaction.py src/notebookbridge/gui/pipeline.py tests/step_defs/processing_targets/test_mutation_triggered_compaction.py
git commit -m "feat(compaction): add mutation-triggered re-packing and two-phase upload-then-prune"
```

---

### Task 4 (Story 30.3.1): OS-Native Playwright Profiles, WSL Web Fallback, Process-Tree Kill & Windows Tesseract

**Files:**
- Modify: [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py) (`resolve_default_playwright_profile_dir`, `validate_wsl_profile_path`)
- Modify: [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`should_fallback_to_web_gui`, `run_universal_app`)
- Modify: [src/notebookbridge/services/subprocess_guard.py](../../../src/notebookbridge/services/subprocess_guard.py) (`SubprocessGuard.run`)
- Modify: [src/notebookbridge/adapters/ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py) (`resolve_windows_tesseract_cmd`, `OCREngineAdapter.__init__`)
- Create: `tests/step_defs/security_resilience/test_cross_os_wsl_hardening.py`
- Feature: [cross_os_wsl_hardening.feature](../../../tests/features/security_resilience/cross_os_wsl_hardening.feature)

**Interfaces:**
- Consumes: `normalize_source_id_key` (Task 1), `SubprocessTimeoutError`
- Produces:
  - `resolve_default_playwright_profile_dir(platform_name: str | None = None, env: Mapping[str, str] | None = None, home_dir: Path | None = None) -> Path`
  - `validate_wsl_profile_path(profile_dir: Path | str, env: Mapping[str, str] | None = None) -> None`
  - `should_fallback_to_web_gui(env: Mapping[str, str] | None = None, platform_name: str | None = None, force_desktop: bool = False) -> bool`
  - `resolve_windows_tesseract_cmd(env: Mapping[str, str] | None = None, platform_name: str | None = None) -> str | None`

- [ ] **Step 1: Write the failing BDD tests in `tests/step_defs/security_resilience/test_cross_os_wsl_hardening.py`**

Bind all 4 scenarios from [cross_os_wsl_hardening.feature](../../../tests/features/security_resilience/cross_os_wsl_hardening.feature):
1. `"Selecting OS-native Playwright profile directories with legacy fallback"` — assert Windows resolves `%LOCALAPPDATA%\notebooklm\playwright` (or existing legacy `~/.config/notebooklm/playwright`), macOS resolves `~/Library/Application Support/notebooklm/playwright`, Linux resolves `~/.config/notebooklm/playwright`, and WSL `/mnt/c/...` triggers `ValidationError` / warning via `validate_wsl_profile_path` (Review Focus #5).
2. `"Falling back to web GUI mode automatically on WSL or headless displays"` — assert `should_fallback_to_web_gui({"WSL_DISTRO_NAME": "Ubuntu"}, "linux")` returns `True`, `{"DISPLAY": ":0"}` on non-WSL Linux returns `False`, and `run_universal_app(desktop=True)` switches to web mode when headless.
3. `"Terminating child process trees on Windows subprocess timeout"` — mock `sys.platform == "win32"` + `subprocess.Popen` timing out and assert `taskkill /F /T /PID <pid>` is invoked and `SubprocessTimeoutError` is raised; also test real POSIX child-process group termination (`os.killpg`) cleanly!
4. `"Auto-discovering Windows Tesseract binaries and normalizing cross-OS source paths"` — assert `resolve_windows_tesseract_cmd` probes `C:\Program Files\Tesseract-OCR\tesseract.exe`, `C:\Program Files (x86)\Tesseract-OCR\tesseract.exe`, and `%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe` when `shutil.which("tesseract")` is `None`, and `IngestionState` normalizes `C:\a\b.md` == `C:/a/b.md`.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/security_resilience/test_cross_os_wsl_hardening.py -v --no-cov`
Expected: FAIL (`ImportError` / missing helper functions).

- [ ] **Step 3: Implement cross-OS profile resolution, WSL web fallback, process-tree cleanup & Windows Tesseract probe**

1. In [playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py):
   - Add `resolve_default_playwright_profile_dir(...)` and `validate_wsl_profile_path(...)`; call them in `PlaywrightNotebookLMGateway.__init__` when `user_data_dir` is omitted or under `/mnt/<drive>/` in WSL (`WSL_DISTRO_NAME` or `WSL_INTEROP`).
2. In [universal_app.py](../../../src/notebookbridge/gui/universal_app.py):
   - Add `should_fallback_to_web_gui(...)`: returns `True` when `not force_desktop` and `platform_name.startswith("linux")` and (`bool(env.get("WSL_DISTRO_NAME"))` and not `env.get("DISPLAY")` or (`not env.get("DISPLAY")` and not env.get("WAYLAND_DISPLAY"))).
   - Call `should_fallback_to_web_gui()` at top of `run_universal_app()` when `web=False`, switching `web = True` and logging an ASCII message.
3. In [subprocess_guard.py](../../../src/notebookbridge/services/subprocess_guard.py):
   - Refactor `SubprocessGuard.run()` to launch via `subprocess.Popen`:
     - On Windows (`sys.platform == "win32"`): pass `creationflags=subprocess.CREATE_NEW_PROCESS_GROUP` (unless caller provided).
     - On POSIX: pass `start_new_session=True` (unless caller provided).
     - Wait with `proc.communicate(input=input, timeout=effective_timeout)`. On `subprocess.TimeoutExpired`: kill tree (`taskkill /F /T /PID <pid>` on Windows, `os.killpg(proc.pid, signal.SIGKILL)` on POSIX), drain `proc.communicate()`, and raise `SubprocessTimeoutError`.
4. In [ocr_engine.py](../../../src/notebookbridge/adapters/ocr_engine.py):
   - Add `resolve_windows_tesseract_cmd(...)` probing the 3 Windows standard install paths when `shutil.which("tesseract")` is `None` and `sys.platform == "win32"` (or injected `platform_name`). Wire into `OCREngineAdapter.__init__` when `tesseract_cmd is None`.

- [ ] **Step 4: Run test and quality gates to verify pass**

Run:
- `uv run pytest tests/step_defs/security_resilience/test_cross_os_wsl_hardening.py -q --tb=short --no-cov`
- `uv run pytest -p randomly --count=5 tests/step_defs/security_resilience/test_cross_os_wsl_hardening.py --no-cov`
- `uv run ty check src && uv run ruff check . && uv run ruff format --check .`
Expected: PASS. *(Local Linux parity note: Windows `taskkill` & `Program Files` paths verified via mocked `sys.platform == "win32"` locally and executed natively on `windows-latest` CI runner.)*

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/adapters/playwright_gateway.py src/notebookbridge/gui/universal_app.py src/notebookbridge/services/subprocess_guard.py src/notebookbridge/adapters/ocr_engine.py tests/step_defs/security_resilience/test_cross_os_wsl_hardening.py
git commit -m "feat(resilience): harden OS Playwright profiles, WSL web fallback, process-tree kill, and Windows Tesseract"
```

---

### Task 5 (Story 30.4.1): Extractor Fallbacks, Zero-PII Wizard Scrub & Event-Wait TrayScheduler (`TD-001`–`TD-003`, `TD-021`)

**Files:**
- Modify: [src/notebookbridge/extractors/parsers.py](../../../src/notebookbridge/extractors/parsers.py#L198-L201) & [parsers.py](../../../src/notebookbridge/extractors/parsers.py#L294)
- Modify: [src/notebookbridge/gui/wizard.py](../../../src/notebookbridge/gui/wizard.py#L259-L268)
- Modify: [src/notebookbridge/adapters/tray_scheduler.py](../../../src/notebookbridge/adapters/tray_scheduler.py#L138-L168)
- Create: `tests/step_defs/core_domain/test_tech_debt_extractor_wizard_tray_fixes.py`
- Feature: [tech_debt_extractor_wizard_tray_fixes.feature](../../../tests/features/core_domain/tech_debt_extractor_wizard_tray_fixes.feature)

**Interfaces:**
- Consumes: `HTMLParserStrategy`, `DOCXParserStrategy`, `_format_docx_paragraph`, `SetupWizardController`, `TrayScheduler`
- Produces: hardened `HTMLParserStrategy.parse`, `_format_docx_paragraph`, `SetupWizardController.generate_zero_pii_config`, `TrayScheduler._run_loop` (using `_stop_event.wait` + `_wake_event.wait`)

- [ ] **Step 1: Write the failing BDD tests in `tests/step_defs/core_domain/test_tech_debt_extractor_wizard_tray_fixes.py`**

Bind all 4 scenarios from [tech_debt_extractor_wizard_tray_fixes.feature](../../../tests/features/core_domain/tech_debt_extractor_wizard_tray_fixes.feature):
1. `"HTMLParserStrategy falls back to BeautifulSoup plain text when markdown cleaning is empty"` — monkeypatch `clean_html_to_markdown` to return `""` on `"<html><body><p>Short fallback snippet</p></body></html>"` and assert `doc.content` contains `"Short fallback snippet"`.
2. `"DOCX body paragraphs preceding headings do not populate first_heading metadata"` — build a real in-memory `docx.Document()` with a leading body paragraph `"Intro body paragraph"` followed by `Heading 1` `"Actual Document Heading"`, parse via `DOCXParserStrategy`, and assert `doc.title == "Actual Document Heading"` (not `"Intro body paragraph"`).
3. `"Zero-PII wizard config generation explicitly scrubs secondary_email"` — set `controller.secondary_email = "leak@personal.org"`, call `generate_zero_pii_config(tmp_path)`, and assert `controller.secondary_email == ""` and `config.profile.secondary_email is None`.
4. `"TrayScheduler waits on condition Event with pause awareness instead of polling sleep"` — assert `_run_loop` uses `Event.wait` (zero `time.sleep(0.02)` polling calls), `pause()`/`resume()`/`stop()` wake promptly within `< 0.2s` even when `interval_seconds=30.0`.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/core_domain/test_tech_debt_extractor_wizard_tray_fixes.py -v --no-cov`
Expected: FAIL on all 4 assertions.

- [ ] **Step 3: Implement `TD-001`, `TD-002`, `TD-003`, and `TD-021` fixes**

1. In [parsers.py](../../../src/notebookbridge/extractors/parsers.py#L198-L201): if `not sanitized_content.strip()` and `raw_html` and `raw_html.strip()`, compute fallback text via `BeautifulSoup(raw_html, "html.parser").get_text(separator="\n", strip=True)` and pass through `_sanitize_extracted_text()`.
2. In [parsers.py](../../../src/notebookbridge/extractors/parsers.py#L294): change `return text, text` to `return text, ""` in `_format_docx_paragraph()`.
3. In [wizard.py](../../../src/notebookbridge/gui/wizard.py#L259-L268): set `self.secondary_email = ""` inside `generate_zero_pii_config()` before instantiating `GatedRegistrationProfile`.
4. In [tray_scheduler.py](../../../src/notebookbridge/adapters/tray_scheduler.py#L45-L168): add `self._wake_event = threading.Event()`, remove `import time` polling, set `_wake_event` in `pause()`, `resume()`, and `stop()`, and in `_run_loop()` wait with `self._stop_event.wait(timeout=self.interval_seconds)` (or `self._wake_event.wait(timeout=self.interval_seconds)` while paused, clearing `_wake_event` before each wait).

- [ ] **Step 4: Run test and quality gates to verify pass**

Run:
- `uv run pytest tests/step_defs/core_domain/test_tech_debt_extractor_wizard_tray_fixes.py -q --tb=short --no-cov`
- `uv run pytest -p randomly --count=5 tests/step_defs/core_domain/test_tech_debt_extractor_wizard_tray_fixes.py --no-cov`
- `uv run ty check src && uv run ruff check . && uv run ruff format --check .`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/extractors/parsers.py src/notebookbridge/gui/wizard.py src/notebookbridge/adapters/tray_scheduler.py tests/step_defs/core_domain/test_tech_debt_extractor_wizard_tray_fixes.py
git commit -m "fix(extractors,wizard,tray): resolve TD-001, TD-002, TD-003, and TD-021"
```

---

### Task 6 (Milestone 30.M): Capability 30 Architecture Sync, Tech Debt Update & `v3.6.0` Release Gate

**Files:**
- Modify: [docs/backlog/tech-debt-register.md](../../../docs/backlog/tech-debt-register.md) (mark `TD-001`, `TD-002`, `TD-003`, `TD-021`, `TD-022` Resolved)
- Modify: [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../../docs/adr/0009-wsjf-feature-prioritization-matrix.md) (Cap 30 Features `30.1`–`30.4` -> `Done`)
- Modify: [pyproject.toml](../../../pyproject.toml), [src/notebookbridge/__init__.py](../../../src/notebookbridge/__init__.py), [uv.lock](../../../uv.lock), [CHANGELOG.md](../../../CHANGELOG.md), and all workspace `3.5.0` -> `3.6.0` references found via `grep` (including [test_packaging_ci_version_bdd.py](../../../tests/step_defs/packaging_ci/test_packaging_ci_version_bdd.py))

- [ ] **Step 1: Update tech debt register, WSJF ADR status, and `smart-docs` views**

Mark `TD-001`, `TD-002`, `TD-003`, `TD-021`, and `TD-022` resolved in [tech-debt-register.md](../../../docs/backlog/tech-debt-register.md); mark `30.1`–`30.4` `Done` in [0009-wsjf-feature-prioritization-matrix.md](../../../docs/adr/0009-wsjf-feature-prioritization-matrix.md); refresh any changed Cap 30 signatures in [4_Logical_View.md](../../../docs/architecture/4_Logical_View.md) / [5_Process_View.md](../../../docs/architecture/5_Process_View.md).

- [ ] **Step 2: Synchronize version `3.6.0` across workspace and run `uv sync --all-groups`**

Grep for `3.5.0` across the workspace, bump to `3.6.0`, add the `3.6.0` section to [CHANGELOG.md](../../../CHANGELOG.md), and run `uv sync --all-groups`.

- [ ] **Step 3: Run full validation gate, push working branch, watch CI, and tag `v3.6.0` after green CI**

Run:
- `./scripts/validate_all.sh`
- `git commit`, rebase onto `origin/master`, re-run `./scripts/validate_all.sh`, `git push`, `gh run watch --exit-status`, then integrate & tag `v3.6.0` per [AGENTS.md](../../../AGENTS.md).

---

## Wave 2: Capability 31 (Target `v3.7.0`)

### Task 7 (Story 31.1.1): Protocol & Provider Extensions (`list_notebooks`, `list_sources`, `delete_source`)

**Files:**
- Modify: [src/notebookbridge/domain/protocols.py](../../../src/notebookbridge/domain/protocols.py) (`NotebookLMGateway`)
- Modify: [src/notebookbridge/domain/target.py](../../../src/notebookbridge/domain/target.py) (`TargetProvider`)
- Modify: [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py) (`SELECTOR_FALLBACKS`, `PlaywrightNotebookLMGateway.list_notebooks`, `list_sources`)
- Modify: [src/notebookbridge/adapters/target_provider.py](../../../src/notebookbridge/adapters/target_provider.py) (`NotebookLMTargetProvider`, `AnythingLLMProvider`, `LocalRAGProvider`)
- Modify: [src/notebookbridge/gui/targets.py](../../../src/notebookbridge/gui/targets.py) (`ObsidianTargetProvider`)
- Create: `tests/step_defs/processing_targets/test_live_notebooklm_sync_and_merge.py`
- Feature: [live_notebooklm_sync_and_merge.feature](../../../tests/features/processing_targets/live_notebooklm_sync_and_merge.feature)

**Interfaces:**
- Consumes: `NotebookLMGateway`, `TargetProvider`, `SELECTOR_FALLBACKS`, `InterfaceDriftError`
- Produces:
  - `NotebookLMGateway.list_notebooks(self) -> list[dict[str, str]]`
  - `NotebookLMGateway.list_sources(self, notebook_id: str) -> list[dict[str, str]]`
  - `TargetProvider.list_sources(self, notebook_id: str) -> list[dict[str, str]]`
  - `TargetProvider.delete_source(self, notebook_id: str, remote_source_id: str) -> bool`

- [ ] **Step 1: Write failing BDD scenario for gateway/provider inventory discovery**

Create `tests/step_defs/processing_targets/test_live_notebooklm_sync_and_merge.py` binding `../../features/processing_targets/live_notebooklm_sync_and_merge.feature` with the `@scenario` `"Refreshing and listing all existing NotebookLM notebooks in the GUI"`, asserting `isinstance(provider, TargetProvider)` holds for `NotebookLMTargetProvider`, `AnythingLLMProvider`, `LocalRAGProvider`, and `ObsidianTargetProvider`, and that `list_notebooks()` / `list_sources(notebook_id)` / `delete_source(notebook_id, remote_source_id)` return expected `dict[str, str]` schemas (`{"id", "title", "source_count"}` and `{"id", "title", "kind", "extractable", "content"}`).

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/processing_targets/test_live_notebooklm_sync_and_merge.py -v --no-cov`
Expected: FAIL (`AttributeError` / protocol mismatch).

- [ ] **Step 3: Extend protocols and all `TargetProvider` & `PlaywrightNotebookLMGateway` adapters**

1. Add `list_notebooks()` and `list_sources(notebook_id: str)` to `NotebookLMGateway` in [protocols.py](../../../src/notebookbridge/domain/protocols.py).
2. Add `list_sources(notebook_id: str) -> list[dict[str, str]]` and `delete_source(notebook_id: str, remote_source_id: str) -> bool` to `TargetProvider` in [target.py](../../../src/notebookbridge/domain/target.py).
3. Add `"list_notebooks"` and `"list_sources"` tuples to `SELECTOR_FALLBACKS` and implement `list_notebooks()` / `list_sources(notebook_id)` in [playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py), raising `InterfaceDriftError` when no fallback selector matches an authenticated page and `ValidationError(_UNAUTHENTICATED_SESSION_MSG)` when unauthenticated.
4. Implement `list_sources` and `delete_source` across `NotebookLMTargetProvider`, `AnythingLLMProvider`, `LocalRAGProvider` ([target_provider.py](../../../src/notebookbridge/adapters/target_provider.py)), and `ObsidianTargetProvider` ([targets.py](../../../src/notebookbridge/gui/targets.py)).

- [ ] **Step 4: Run test and quality gates to verify pass**

Run:
- `uv run pytest tests/step_defs/processing_targets/test_live_notebooklm_sync_and_merge.py -q --tb=short --no-cov`
- `uv run pytest -p randomly --count=5 tests/step_defs/processing_targets/test_live_notebooklm_sync_and_merge.py --no-cov`
- `uv run ty check src && uv run ruff check . && uv run ruff format --check .`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/domain/protocols.py src/notebookbridge/domain/target.py src/notebookbridge/adapters/playwright_gateway.py src/notebookbridge/adapters/target_provider.py src/notebookbridge/gui/targets.py tests/step_defs/processing_targets/test_live_notebooklm_sync_and_merge.py
git commit -m "feat(protocols,targets): add list_notebooks, list_sources, and delete_source across TargetProviders"
```

---

### Task 8 (Story 31.1.2): Live GUI Inventory, Single-Target Compaction, Unextractable Preservation & Merge Guard

**Files:**
- Modify: [src/notebookbridge/services/notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py) (`SingleNotebookCompactionEngine.compact_live_notebook`)
- Modify: [src/notebookbridge/services/notebook_consolidation.py](../../../src/notebookbridge/services/notebook_consolidation.py) (`validate_merge_destination_name`)
- Modify: [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py) (`handle_consolidate` metrics output)
- Modify: [src/notebookbridge/gui/workspaces/process_targets.py](../../../src/notebookbridge/gui/workspaces/process_targets.py) (`ProcessTargetsWorkspace`)
- Modify: `tests/step_defs/processing_targets/test_live_notebooklm_sync_and_merge.py`

**Interfaces:**
- Consumes: `TargetProvider.list_notebooks`, `TargetProvider.list_sources`, `TargetProvider.delete_source`, `SingleNotebookCompactionEngine.apply_source_mutations`, `CompactionResult.format_metrics_summary`, `SourceCapacityMetric` (Task 3), `MultiNotebookConsolidationEngine`
- Produces:
  - `SingleNotebookCompactionEngine.compact_live_notebook(self, notebook_id: str, notebook_name: str, target_provider: TargetProvider, new_sources: Sequence[SourceDocument] = (), max_words: int | None = None, archive_dir: Path | str | None = None, dry_run: bool = False) -> CompactionResult`
  - `validate_merge_destination_name(dest_name: str, selected_source_titles: Sequence[str], existing_titles: Sequence[str], *, allow_overwrite: bool = False) -> tuple[bool, str]`
  - `ProcessTargetsWorkspace.refresh_live_notebooks()`, `sync_or_compact_selected_notebook()`, `merge_selected_notebooks()`, plus unified CLI & GUI metrics formatting (`format_metrics_summary()`)

- [ ] **Step 1: Add the remaining 3 failing `@scenario` tests to `test_live_notebooklm_sync_and_merge.py`**

Bind the remaining 3 scenarios from [live_notebooklm_sync_and_merge.feature](../../../tests/features/processing_targets/live_notebooklm_sync_and_merge.feature):
1. `"Targeting a single existing notebook for source additions and compaction with metrics feedback"` — assert clicking Refresh Notebooks populates live inventory, selecting one notebook targets it, `compact_live_notebook` fetches extractable remote sources + new sources and compacts them into that notebook, and both CLI (`notebookbridge consolidate --compact`) and GUI (`_compaction_status` / metrics panel) output before/after word & bundle counts, add/update/delete counts, and per-source size + capacity usage (`word_count`, `byte_size`, `capacity_used_pct`, `remaining_capacity_words`).
2. `"Merging multiple selected notebooks with compaction into a unique new notebook"` — assert selecting 2 live notebooks and merging into `"Merged Study"` runs `MultiNotebookConsolidationEngine` without mutating the 2 source notebooks, and attempting to merge into an existing notebook title returns `(False, "<Name> (Merged YYYY-MM-DD)")` unless `allow_overwrite=True`.
3. `"Preserving unextractable remote sources untouched during live compaction"` — assert a remote source with `extractable="false"` (e.g., PDF/YouTube/audio) is NOT passed to `delete_source`, remains untouched remotely, and is recorded in `result.skipped_unextractable` and `result.mutation_metrics.unextractable_preserved_count`. Also assert `InterfaceDriftError` on refresh sets manual-entry fallback status cleanly (Review Focus #3).

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/processing_targets/test_live_notebooklm_sync_and_merge.py -v --no-cov`
Expected: FAIL (`AttributeError` / missing `compact_live_notebook` and `validate_merge_destination_name`).

- [ ] **Step 3: Implement live compaction, merge collision guard, CLI/GUI metrics & GUI inventory controls**

1. In [notebook_compaction.py](../../../src/notebookbridge/services/notebook_compaction.py): implement `compact_live_notebook(...)` fetching `target_provider.list_sources(notebook_id)`, partitioning `extractable.lower() == "false"` into `skipped_unextractable` (setting `mutation_metrics.unextractable_preserved_count`), building `SourceDocument`s from extractable items + `new_sources`, delegating to `apply_source_mutations(..., obsolete_remote_ids=[item["id"] for item in extractable_items])`, and attaching `skipped_unextractable`.
2. In [notebook_consolidation.py](../../../src/notebookbridge/services/notebook_consolidation.py): add `validate_merge_destination_name(...)` checking case-insensitive collisions against `selected_source_titles` and `existing_titles` (`FR-05`), returning `(True, dest_name)` when unique or `allow_overwrite=True`, else `(False, f"{dest_name} (Merged {datetime.now(UTC).strftime('%Y-%m-%d')})")`.
3. In [cli/__init__.py](../../../src/notebookbridge/cli/__init__.py): update `handle_consolidate` (both `--compact` and standard consolidation) to print before/after word counts, `% saved`, bundle counts, per-source `SourceCapacityMetric` size & capacity lines (`word_count`, `byte_size`, `capacity_used_pct` of `max_words`), and mutation counts (`added`, `updated`, `deleted`).
4. In [process_targets.py](../../../src/notebookbridge/gui/workspaces/process_targets.py): add **Refresh Notebooks** button, live notebook inventory selection list/checkboxes, `InterfaceDriftError` -> manual notebook name fallback banner, single-target update/compaction trigger rendering `result.format_metrics_summary()` (including per-source size & capacity breakdown), and merge collision confirmation guard.

- [ ] **Step 4: Run test and quality gates to verify pass**

Run:
- `uv run pytest tests/step_defs/processing_targets/test_live_notebooklm_sync_and_merge.py -q --tb=short --no-cov`
- `uv run pytest -p randomly --count=5 tests/step_defs/processing_targets/test_live_notebooklm_sync_and_merge.py --no-cov`
- `uv run ty check src && uv run ruff check . && uv run ruff format --check .`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/services/notebook_compaction.py src/notebookbridge/services/notebook_consolidation.py src/notebookbridge/gui/workspaces/process_targets.py tests/step_defs/processing_targets/test_live_notebooklm_sync_and_merge.py
git commit -m "feat(gui,compaction): add live notebook inventory, safe unextractable compaction, and merge guard"
```

---

### Task 9 (Story 31.2.1): CLI-to-GUI Parity Controls (JSON Source-File, Watchlist CRUD, State Upsert & Auth Options)

**Files:**
- Modify: [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py) (`GuiWorkspaceState.remove_watchlist_entry`, `upsert_state_entry`, `auth_timeout_seconds`, `auth_headless`, `auth_profile_dir`)
- Modify: [src/notebookbridge/gui/workspaces/process_targets.py](../../../src/notebookbridge/gui/workspaces/process_targets.py) (`load_source_json_payload` + **Load Source JSON** button)
- Modify: [src/notebookbridge/gui/workspaces/monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py) (per-entry Watchlist CRUD form)
- Modify: [src/notebookbridge/gui/workspaces/state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py) (**Upsert State Entry** form + `auth` options)
- Create: `tests/step_defs/setup_presets/test_gui_cli_parity_and_quick_ingest.py`
- Feature: [gui_cli_parity_and_quick_ingest.feature](../../../tests/features/setup_presets/gui_cli_parity_and_quick_ingest.feature)

**Interfaces:**
- Consumes: `AtomicJsonStateRepository`, `AtomicWatchlistRepository`, `WatchlistEntry`, `StateEntry`, `PlaywrightNotebookLMGateway`
- Produces:
  - `GuiWorkspaceState.remove_watchlist_entry(self, entry_id: str) -> bool`
  - `GuiWorkspaceState.upsert_state_entry(self, source_id: str, content_hash: str, notebooklm_id: str, url: str = "") -> StateEntry`
  - `ProcessTargetsWorkspace.load_source_json_payload(self, payload_or_path: str | Path) -> list[SourceDocument]`
  - `StateDiagnosticsWorkspace` auth config parameters (`auth_timeout_seconds`, `auth_headless`, `auth_profile_dir`)

- [ ] **Step 1: Write the first 2 failing `@scenario` tests in `tests/step_defs/setup_presets/test_gui_cli_parity_and_quick_ingest.py`**

Bind from [gui_cli_parity_and_quick_ingest.feature](../../../tests/features/setup_presets/gui_cli_parity_and_quick_ingest.feature):
1. `"Importing JSON source-file payloads and upserting state entries directly in the GUI"` — assert `load_source_json_payload(json_path)` stages `SourceDocument`s into `workspace_state.extracted_documents`, and `upsert_state_entry(...)` persists `source_id`, `content_hash`, `notebooklm_id`, and `url` into `state.json`.
2. `"Managing individual watchlist entries and auth timeout settings in the GUI"` — assert adding a watchlist entry with custom `interval_seconds`, `notebook_name`, `webhook_url`, `webhook_secret` updates `watchlist.json`, removing it deletes only that entry, and `_run_authenticate_action` forwards `timeout` and `headless` settings to the gateway.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/setup_presets/test_gui_cli_parity_and_quick_ingest.py -v --no-cov`
Expected: FAIL (`AttributeError` / missing methods).

- [ ] **Step 3: Implement CLI-to-GUI parity methods and workspace controls**

1. In [state.py](../../../src/notebookbridge/gui/state.py): add `auth_timeout_seconds: int = 300`, `auth_headless: bool = False`, `auth_profile_dir: str = ""`, `remove_watchlist_entry(entry_id)`, and `upsert_state_entry(source_id, content_hash, notebooklm_id, url="")` (persisting via `AtomicJsonStateRepository`).
2. In [process_targets.py](../../../src/notebookbridge/gui/workspaces/process_targets.py): add `load_source_json_payload(payload_or_path)` accepting JSON list/dict matching CLI `--source-file` schema and staging `SourceDocument`s + **Load Source JSON** button.
3. In [monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py): add per-entry Watchlist CRUD controls (URI, kind, interval, notebook, webhook URL/secret, Add/Remove buttons).
4. In [state_diagnostics.py](../../../src/notebookbridge/gui/workspaces/state_diagnostics.py): add **Upsert State Entry** form in State Inspector tab and auth timeout/headless/profile fields passed into `_run_authenticate_action`.

- [ ] **Step 4: Run test and quality gates to verify pass**

Run:
- `uv run pytest tests/step_defs/setup_presets/test_gui_cli_parity_and_quick_ingest.py -q --tb=short --no-cov`
- `uv run pytest -p randomly --count=5 tests/step_defs/setup_presets/test_gui_cli_parity_and_quick_ingest.py --no-cov`
- `uv run ty check src && uv run ruff check . && uv run ruff format --check .`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/gui/state.py src/notebookbridge/gui/workspaces/process_targets.py src/notebookbridge/gui/workspaces/monitor_extract.py src/notebookbridge/gui/workspaces/state_diagnostics.py tests/step_defs/setup_presets/test_gui_cli_parity_and_quick_ingest.py
git commit -m "feat(gui): add CLI parity controls for JSON source import, watchlist CRUD, state upsert, and auth options"
```

---

### Task 10 (Story 31.2.2): Shared `active_notebook`, Quick Ingest Drawer, Diff Preview & 1-Click Re-Auth

**Files:**
- Modify: [src/notebookbridge/gui/state.py](../../../src/notebookbridge/gui/state.py) (`active_notebook`, `live_notebooks`, `auth_required`, `preview_diff`)
- Modify: [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) (`NotebookBridgeUniversalApp` context bar, Quick Ingest drawer, 1-click re-auth banner)
- Modify: [src/notebookbridge/gui/pipeline.py](../../../src/notebookbridge/gui/pipeline.py) (`PipelineCoordinator` re-auth flag handling)
- Modify: `tests/step_defs/setup_presets/test_gui_cli_parity_and_quick_ingest.py`

**Interfaces:**
- Consumes: `DeduplicationService.classify_change_detailed` (Task 2), `GuiWorkspaceState`, `NotebookBridgeUniversalApp`
- Produces:
  - `GuiWorkspaceState.active_notebook: str`
  - `GuiWorkspaceState.auth_required: bool`
  - `GuiWorkspaceState.preview_diff(self, docs: Sequence[SourceDocument]) -> dict[str, int]`
  - `NotebookBridgeUniversalApp.set_active_notebook(self, notebook_name: str) -> None`
  - `NotebookBridgeUniversalApp.run_quick_ingest_preview(self, docs: Sequence[SourceDocument]) -> dict[str, int]`

- [ ] **Step 1: Add the 3rd failing `@scenario` test to `test_gui_cli_parity_and_quick_ingest.py`**

Bind `"Running Quick Ingest with shared active-notebook context and dry-run diff preview"` from [gui_cli_parity_and_quick_ingest.feature](../../../tests/features/setup_presets/gui_cli_parity_and_quick_ingest.feature), asserting:
- Selecting an `active_notebook` updates `workspace_state.active_notebook` across workspaces.
- `run_quick_ingest_preview(docs)` returns accurate counts for `UNCHANGED`, `VERSION_UPGRADE`, `NEW`, `MODIFIED`, and `SUPERSEDED_OLDER` before any upload executes.
- When `PlaywrightNotebookLMGateway` raises unauthenticated `ValidationError` (Review Focus #3), `workspace_state.auth_required` becomes `True` and exposes the 1-Click Re-Auth action without crashing.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/setup_presets/test_gui_cli_parity_and_quick_ingest.py -v --no-cov`
Expected: FAIL (`AttributeError` / missing `active_notebook` and `preview_diff`).

- [ ] **Step 3: Implement shared `active_notebook` bar, Quick Ingest drawer, Diff Preview & 1-Click Re-Auth**

1. In [state.py](../../../src/notebookbridge/gui/state.py): add `active_notebook: str = "NotebookBridge Sync"`, `live_notebooks: list[dict[str, str]] = field(default_factory=list)`, `auth_required: bool = False`, and `preview_diff(docs: Sequence[SourceDocument]) -> dict[str, int]` using `DeduplicationService.classify_change_detailed`.
2. In [universal_app.py](../../../src/notebookbridge/gui/universal_app.py) & [pipeline.py](../../../src/notebookbridge/gui/pipeline.py):
   - Add persistent top context bar showing `active_notebook` dropdown/field + **Quick Ingest** expandable drawer (`source path/URL -> active notebook -> Preview Diff -> Run Sync`).
   - Detect `_UNAUTHENTICATED_SESSION_MSG` / unauthenticated `ValidationError` in `_report_error` / coordinator error callbacks to set `workspace_state.auth_required = True` and show the **1-Click Re-Auth** banner wired to `target_gateway.authenticate()`.

- [ ] **Step 4: Run test and quality gates to verify pass**

Run:
- `uv run pytest tests/step_defs/setup_presets/test_gui_cli_parity_and_quick_ingest.py -q --tb=short --no-cov`
- `uv run pytest -p randomly --count=5 tests/step_defs/setup_presets/test_gui_cli_parity_and_quick_ingest.py --no-cov`
- `uv run ty check src && uv run ruff check . && uv run ruff format --check .`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/gui/state.py src/notebookbridge/gui/universal_app.py src/notebookbridge/gui/pipeline.py tests/step_defs/setup_presets/test_gui_cli_parity_and_quick_ingest.py
git commit -m "feat(gui): add shared active_notebook bar, Quick Ingest diff preview, and 1-click re-auth banner"
```

---

### Task 11 (Story 31.4.1): Cross-Platform OS Background Scheduling (`crontab`, `launchd`, `schtasks`) & GUI Schedule Controls

**Files:**
- Create: `src/notebookbridge/adapters/os_scheduler.py` (`OSSchedulerAdapter`, `ScheduleFrequency`, `ScheduleStatus`)
- Modify: [src/notebookbridge/cli/__init__.py](../../../src/notebookbridge/cli/__init__.py) (`_add_watch_subparser`, `handle_watch`)
- Modify: [src/notebookbridge/gui/workspaces/monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py) (non-technical Background OS Schedule card)
- Create: `tests/step_defs/monitoring_diagnostics/test_os_scheduled_background_sync.py`
- Feature: [os_scheduled_background_sync.feature](../../../tests/features/monitoring_diagnostics/os_scheduled_background_sync.feature)

**Interfaces:**
- Consumes: `SubprocessGuard`, `WatchlistMonitorService`, `MonitorExtractWorkspace`
- Produces:
  - `ScheduleFrequency` (`HOURLY`, `DAILY`, `WEEKLY`)
  - `ScheduleStatus(installed: bool, backend: str, frequency: str, command: str, warning: str = "")`
  - `OSSchedulerAdapter.install_schedule(self, frequency: ScheduleFrequency | str, command: str | None = None, *, notebook: str = "default") -> ScheduleStatus`
  - `OSSchedulerAdapter.uninstall_schedule(self) -> ScheduleStatus`
  - `OSSchedulerAdapter.get_status(self) -> ScheduleStatus`

- [ ] **Step 1: Write the failing BDD tests in `tests/step_defs/monitoring_diagnostics/test_os_scheduled_background_sync.py`**

Bind all 3 scenarios from [os_scheduled_background_sync.feature](../../../tests/features/monitoring_diagnostics/os_scheduled_background_sync.feature):
1. `"Installing and uninstalling a non-destructive Linux crontab schedule via CLI"` — mock `crontab -l` returning existing `"0 2 * * * /usr/local/bin/backup.sh"`, run CLI `watch --install-schedule --schedule-frequency daily`, assert `# BEGIN NOTEBOOKBRIDGE SCHEDULE` ... `# END NOTEBOOKBRIDGE SCHEDULE` block is appended without modifying the existing backup job, and `--uninstall-schedule` removes only the marker block.
2. `"Scheduling background sync from the GUI without manual crontab syntax"` — select `"Daily"` and target notebook in `MonitorExtractWorkspace`, trigger the Background OS Schedule toggle, and assert `OSSchedulerAdapter.install_schedule` runs and displays human-readable status without exposing cron syntax.
3. `"Generating OS-native schedules on Windows schtasks, macOS launchd, and WSL"` — test `platform_name="win32"` invokes `schtasks /Create /F /SC DAILY /TN NotebookBridgeWatch ...` (and `/Delete /F`), `platform_name="darwin"` writes/loads `~/Library/LaunchAgents/com.notebookbridge.watch.plist`, and WSL (`WSL_DISTRO_NAME` set) warns cleanly when `cron` service is inactive (Review Focus #5).

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/monitoring_diagnostics/test_os_scheduled_background_sync.py -v --no-cov`
Expected: FAIL (`ModuleNotFoundError: No module named 'notebookbridge.adapters.os_scheduler'`).

- [ ] **Step 3: Implement `OSSchedulerAdapter`, CLI `watch` schedule flags & GUI schedule card**

1. Create `src/notebookbridge/adapters/os_scheduler.py` (`SubprocessGuard`-backed):
   - Map `hourly` -> `0 * * * *` / `3600`s / `HOURLY`, `daily` -> `0 9 * * *` / `86400`s / `DAILY`, `weekly` -> `0 9 * * 1` / `604800`s / `WEEKLY`.
   - Implement marker-scoped `crontab` merge/strip (`# BEGIN NOTEBOOKBRIDGE SCHEDULE` / `# END NOTEBOOKBRIDGE SCHEDULE`) on Linux/WSL + WSL `cron` daemon check; plist generation + `launchctl` on macOS; `schtasks` on Windows.
2. Update `_add_watch_subparser` and `handle_watch` in [cli/__init__.py](../../../src/notebookbridge/cli/__init__.py) with `--install-schedule`, `--uninstall-schedule`, `--schedule-status`, and `--schedule-frequency {hourly,daily,weekly}` (ASCII-only output).
3. Update [monitor_extract.py](../../../src/notebookbridge/gui/workspaces/monitor_extract.py) with a **Background OS Schedule** card (frequency dropdown `Hourly`/`Daily`/`Weekly`, target notebook selector, Enable/Disable toggle button, and human-readable status/WSL warning text).

- [ ] **Step 4: Run test and quality gates to verify pass**

Run:
- `uv run pytest tests/step_defs/monitoring_diagnostics/test_os_scheduled_background_sync.py -q --tb=short --no-cov`
- `uv run pytest -p randomly --count=5 tests/step_defs/monitoring_diagnostics/test_os_scheduled_background_sync.py --no-cov`
- `uv run ty check src && uv run ruff check . && uv run ruff format --check .`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/adapters/os_scheduler.py src/notebookbridge/cli/__init__.py src/notebookbridge/gui/workspaces/monitor_extract.py tests/step_defs/monitoring_diagnostics/test_os_scheduled_background_sync.py
git commit -m "feat(scheduler): add cross-platform OS background scheduling (crontab, launchd, schtasks) and GUI controls"
```

---

### Task 12 (Story 31.3.1): Zero-Dependency `measure_lloc.py` & Validation Gate Integration

**Files:**
- Create: `scripts/measure_lloc.py` (`chmod +x` for `EXE001`)
- Modify: [scripts/validate_all.sh](../../../scripts/validate_all.sh) (informational LLOC step)
- Modify: [scripts/README.md](../../../scripts/README.md) (index `measure_lloc.py`)
- Create: `tests/step_defs/packaging_ci/test_quickstart_docs_and_lloc_telemetry.py`
- Feature: [quickstart_docs_and_lloc_telemetry.feature](../../../tests/features/packaging_ci/quickstart_docs_and_lloc_telemetry.feature)

**Interfaces:**
- Consumes: Python stdlib `tokenize`, `ast`, `argparse`, `json`, `pathlib`
- Produces:
  - `scripts/measure_lloc.py`: `count_file_lloc(path: Path) -> int`, `measure_repo_lloc(root_dir: Path) -> dict[str, int]`, CLI flags `--json`, `--update-docs`, `--check-docs`

- [ ] **Step 1: Write the failing LLOC BDD test in `tests/step_defs/packaging_ci/test_quickstart_docs_and_lloc_telemetry.py`**

Bind `"Measuring Python LLOC separately for source, tests, and scripts ignoring whitespace and docstrings"` from [quickstart_docs_and_lloc_telemetry.feature](../../../tests/features/packaging_ci/quickstart_docs_and_lloc_telemetry.feature), asserting:
- Sample Python modules with module/class/function docstrings, `#` comments, blank lines, and multi-line parenthesized expressions return exact logical statement counts excluding docstrings, comments, `NL`, and blank lines (Review Focus #5).
- `measure_repo_lloc(tmp_root)` returns separate `"src"`, `"tests"`, and `"scripts"` integer totals.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/packaging_ci/test_quickstart_docs_and_lloc_telemetry.py -v --no-cov`
Expected: FAIL (`ModuleNotFoundError: No module named 'scripts.measure_lloc'`).

- [ ] **Step 3: Implement `scripts/measure_lloc.py`, `chmod +x`, and hook into `validate_all.sh`**

1. Create `scripts/measure_lloc.py` with `#!/usr/bin/env python3` (`chmod +x` for `EXE001` and ASCII-only stdout for `cp1252`).
2. Use `ast.parse` to collect docstring line spans (`Module`, `ClassDef`, `FunctionDef`, `AsyncFunctionDef` leading `ast.Expr` string constants) and `tokenize.generate_tokens` to count `tokenize.NEWLINE` tokens whose start line is not a docstring line.
3. Implement `--json`, `--update-docs` (updates the LLOC table in [6_Development_View.md](../../../docs/architecture/6_Development_View.md) replacing `[Planned]` with live formatted integer counts), and `--check-docs` (exits non-zero if `6_Development_View.md` table drifts from measured counts).
4. Add an informational LLOC print step (`uv run python scripts/measure_lloc.py`) to [scripts/validate_all.sh](../../../scripts/validate_all.sh) and index `[measure_lloc.py](measure_lloc.py)` in [scripts/README.md](../../../scripts/README.md).

- [ ] **Step 4: Run test and quality gates to verify pass**

Run:
- `uv run pytest tests/step_defs/packaging_ci/test_quickstart_docs_and_lloc_telemetry.py -q --tb=short --no-cov`
- `uv run pytest -p randomly --count=5 tests/step_defs/packaging_ci/test_quickstart_docs_and_lloc_telemetry.py --no-cov`
- `uv run ruff check . && uv run ruff format --check .`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add scripts/measure_lloc.py scripts/validate_all.sh scripts/README.md tests/step_defs/packaging_ci/test_quickstart_docs_and_lloc_telemetry.py
git commit -m "feat(telemetry): add stdlib tokenize-based measure_lloc.py script and validation hook"
```

---

### Task 13 (Story 31.3.2): User-First `README.md`, GUI/CLI Quick Starts & LLOC Metrics Sync

**Files:**
- Modify: [README.md](../../../README.md) (user-first problem statement, use cases, capability overview, emphasized GUI Quick Start link, CLI Quick Start link, preserved badges/title/version)
- Create: `docs/QUICKSTART_GUI.md` (Windows `.exe`, macOS `.dmg`, Linux `.deb`/`.rpm`/binary, WSL `--web` fallback, first-run GUI walkthrough)
- Create: `docs/QUICKSTART_CLI.md` (`uv` install, subcommands, headless examples)
- Modify: [docs/README.md](../../../docs/README.md) (index `QUICKSTART_GUI.md` and `QUICKSTART_CLI.md`)
- Modify: [docs/architecture/6_Development_View.md](../../../docs/architecture/6_Development_View.md) (live LLOC metrics via `--update-docs`, remove `[Planned]` from Section 6)
- Modify: `tests/step_defs/packaging_ci/test_quickstart_docs_and_lloc_telemetry.py`

**Interfaces:**
- Consumes: `scripts/measure_lloc.py` (Task 11), `scripts/verify_docs_integrity.py`
- Produces: ADR 0015-compliant user onboarding docs and live LLOC metrics table in [6_Development_View.md](../../../docs/architecture/6_Development_View.md)

- [ ] **Step 1: Add the 2nd failing `@scenario` test to `test_quickstart_docs_and_lloc_telemetry.py`**

Bind `"Verifying user-first README, GUI Quick Start, CLI Quick Start, and LLOC metrics integrity"` from [quickstart_docs_and_lloc_telemetry.feature](../../../tests/features/packaging_ci/quickstart_docs_and_lloc_telemetry.feature), asserting:
- [README.md](../../../README.md) links prominently to `docs/QUICKSTART_GUI.md` and `docs/QUICKSTART_CLI.md`.
- `docs/QUICKSTART_GUI.md` covers Windows `.exe`, macOS `.dmg`, Linux `.deb`/`.rpm`/binary, and WSL `--web`.
- `docs/QUICKSTART_CLI.md` covers `uv` setup and CLI commands (`notebookbridge` subcommands verified against [sync_version.py](../../../scripts/sync_version.py) phantom-command check).
- `verify_docs_integrity.py` passes with 0 errors and `measure_lloc.py --check-docs` exits `0`.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/packaging_ci/test_quickstart_docs_and_lloc_telemetry.py -v --no-cov`
Expected: FAIL (`QUICKSTART_GUI.md` / `QUICKSTART_CLI.md` missing).

- [ ] **Step 3: Author user-first `README.md`, `QUICKSTART_GUI.md`, `QUICKSTART_CLI.md` & run `--update-docs`**

1. Rewrite [README.md](../../../README.md) keeping the canonical `# NotebookBridge: Universal Knowledge Ingestion Software Factory` heading, badges (`markmaxey/notebookbridge`), and SemVer references, while opening with a compelling problem statement, real-world use cases, capability summary, prominent **GUI Quick Start** callout, and navigation links.
2. Create `docs/QUICKSTART_GUI.md` and `docs/QUICKSTART_CLI.md` with `## Table of Contents`, document-relative links, and first-mention third-party homepage links.
3. Index both in [docs/README.md](../../../docs/README.md).
4. Run `uv run python scripts/measure_lloc.py --update-docs` and remove `[Planned]` from Section 6 of [6_Development_View.md](../../../docs/architecture/6_Development_View.md).

- [ ] **Step 4: Run test and docs/quality gates to verify pass**

Run:
- `uv run python scripts/verify_docs_integrity.py`
- `uv run python scripts/measure_lloc.py --check-docs`
- `uv run pytest tests/step_defs/packaging_ci/test_quickstart_docs_and_lloc_telemetry.py -q --tb=short --no-cov`
- `uv run pytest -p randomly --count=5 tests/step_defs/packaging_ci/test_quickstart_docs_and_lloc_telemetry.py --no-cov`
- `validate-mermaid README.md docs/architecture/*.md docs/adr/*.md`
Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add README.md docs/QUICKSTART_GUI.md docs/QUICKSTART_CLI.md docs/README.md docs/architecture/6_Development_View.md tests/step_defs/packaging_ci/test_quickstart_docs_and_lloc_telemetry.py
git commit -m "docs(onboarding,telemetry): add user-first README, GUI/CLI Quick Starts, and live LLOC metrics"
```

---

### Task 14 (Milestone 31.M): Capability 31 `v3.7.0` Release Gate, Archiving & ADR Sync

**Files:**
- Modify: [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../../docs/adr/0009-wsjf-feature-prioritization-matrix.md) & [docs/archive/wsjf/completed-capabilities.md](../../../docs/archive/wsjf/completed-capabilities.md) (archive completed Capabilities 30 & 31, keeping `0009` < 100 lines)
- Move completed spec & plan to `docs/archive/specs/` and `docs/archive/plans/` (updating respective `README.md` indexes)
- Modify: [docs/architecture/8_Scenarios_View.md](../../../docs/architecture/8_Scenarios_View.md) & [docs/architecture/4_Logical_View.md](../../../docs/architecture/4_Logical_View.md) (`smart-docs` final sync removing `[Planned]` tags)
- Modify: [pyproject.toml](../../../pyproject.toml), [src/notebookbridge/__init__.py](../../../src/notebookbridge/__init__.py), [uv.lock](../../../uv.lock), [CHANGELOG.md](../../../CHANGELOG.md), and all workspace `3.6.0` -> `3.7.0` references found via `grep`

- [ ] **Step 1: Final `smart-docs` sync, version bump `3.7.0`, and Cap 30–31 archive cleanup**

1. Sync `3.6.0` -> `3.7.0` globally (including [README.md](../../../README.md), [CHANGELOG.md](../../../CHANGELOG.md), packaging specs, and [test_packaging_ci_version_bdd.py](../../../tests/step_defs/packaging_ci/test_packaging_ci_version_bdd.py)) and execute `uv sync --all-groups`.
2. Run `uv run python scripts/measure_lloc.py --update-docs`.
3. Update `smart-docs` views removing `[Planned]` markers for Capabilities 30 & 31.
4. Archive Capabilities 30 & 31 into [completed-capabilities.md](../../../docs/archive/wsjf/completed-capabilities.md) and move completed spec & plan into `docs/archive/specs/` and `docs/archive/plans/`.

- [ ] **Step 2: Run full validation gate, push, watch CI, and cut `v3.7.0` release**

Run:
- `./scripts/validate_all.sh`
- `uv run pytest tests/step_defs/packaging_ci/test_bdd_compliance_cross_platform_gui_e2e.py -v --no-cov`
- Rebase onto `origin/master`, re-run `./scripts/validate_all.sh`, push, watch [GitHub Actions](https://github.com/features/actions) (`gh run watch --exit-status`), and cut annotated tag `v3.7.0` (`git push origin HEAD --follow-tags`) + watch `release.yml`.

---

## Self-Review Checklist

- **Spec coverage:** Every requirement in [2026-12-14-cap30-31-design-spec.md](../specs/2026-12-14-cap30-31-design-spec.md) (`30.1`–`30.4`, `31.1`–`31.4`, `TD-001`–`TD-003`, `TD-021`, `TD-022`, `FR-01`–`FR-10`) maps 1:1 to Tasks 1–14 and all 28 Gherkin scenarios across the 8 `.feature` files.
- **Type consistency:** `ContentHash.from_logical_payload`, `SourceCapacityMetric`, `MutationMetrics`, `normalize_source_id_key`, `is_periodic_report`, `DocumentVersionInfo`, `parse_document_version`, `DeduplicationResult`, `SingleNotebookCompactionEngine.apply_source_mutations`, `compact_live_notebook`, `validate_merge_destination_name`, `resolve_default_playwright_profile_dir`, `should_fallback_to_web_gui`, `resolve_windows_tesseract_cmd`, `OSSchedulerAdapter`, and `measure_repo_lloc` match across producer and consumer tasks.
- **Review Focus:** All 5 edge-case failure modes are explicitly pinned to owning tasks (Task 2, Task 3, Task 4, Task 8, Task 10, Task 11, Task 12).

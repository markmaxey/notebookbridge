# Feature 25.6: Unmocked Flet Control-Tree & Real-Backend BDD Test Matrix Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Implement the Tier 1 unmocked Flet control-tree & real-backend end-to-end BDD verification matrix in [tests/features/79_gui_control_tree_e2e_matrix.feature](../../../tests/features/79_gui_control_tree_e2e_matrix.feature) and [tests/step_defs/test_79_gui_control_tree_e2e_matrix.py](../../../tests/step_defs/test_79_gui_control_tree_e2e_matrix.py), traversing real Flet `Session` / `InMemoryConnection` / `Page` widget trees across all 6 workspaces (`Setup & Presets`, `Sources & Discovery`, `Process & Targets`, `Audio Studio`, `Monitor & Extract`, `State, Settings & Diagnostics`) and invoking real widget callbacks wired to real `notebookbridge` services and deterministic local I/O boundary doubles.

**Architecture:** Build reusable, mock-free Flet `1.1.4` control-tree helpers (`mount_real_page`, `find_control_by_label`, `find_button`, `find_textfield`, `find_dropdown`, `find_checkbox`, `find_tabs`, `invoke_control_callback`, `navigate_via_drawer_or_nav`) inside [tests/step_defs/test_79_gui_control_tree_e2e_matrix.py](../../../tests/step_defs/test_79_gui_control_tree_e2e_matrix.py) with zero `MagicMock` `Page` objects. Exercise all 3 Cap 25 Spec Section 3.6 scenarios end-to-end against [src/notebookbridge/gui/universal_app.py](../../../src/notebookbridge/gui/universal_app.py) and [src/notebookbridge/gui/workspaces/](../../../src/notebookbridge/gui/workspaces/), using only local `ThreadingHTTPServer` endpoints, temporary filesystem directories, and explicit audio/STT boundary doubles.

**Tech Stack:** Python 3.11+, `uv`, `flet>=1.1.4`, `http.server.ThreadingHTTPServer`, `pytest-bdd>=9.0.1`, `ruff`, `ty`.

**Spec & ADR:** [docs/superpowers/specs/2026-12-12-cap25-universal-gui-parity-e2e-spec.md](../specs/2026-12-12-cap25-universal-gui-parity-e2e-spec.md) (Feature 25.6, Section 3.6) and [docs/adr/0014-unified-flet-gui-and-e2e-verification-architecture.md](../../adr/0014-unified-flet-gui-and-e2e-verification-architecture.md) (Decision 4 Tier 1).

## Global Constraints

- **Toolchain:** Use `uv` exclusively (`uv run pytest`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check`, `./scripts/validate_all.sh`). Python 3.11+ idioms (`pathlib`, built-in generics, `X | Y`).
- **BDD Mandate:** All tests MUST use executable Gherkin scenarios ([tests/features/79_gui_control_tree_e2e_matrix.feature](../../../tests/features/79_gui_control_tree_e2e_matrix.feature)) and `pytest-bdd` step definitions ([tests/step_defs/test_79_gui_control_tree_e2e_matrix.py](../../../tests/step_defs/test_79_gui_control_tree_e2e_matrix.py)).
- **Zero `MagicMock` Page Objects:** Mount [NotebookBridgeUniversalApp](../../../src/notebookbridge/gui/universal_app.py) onto a real Flet `Session` backed by a real `InMemoryConnection(Connection)` and `sess.page`.
- **Strict Scope:** Only create/modify this plan, [tests/features/79_gui_control_tree_e2e_matrix.feature](../../../tests/features/79_gui_control_tree_e2e_matrix.feature), and [tests/step_defs/test_79_gui_control_tree_e2e_matrix.py](../../../tests/step_defs/test_79_gui_control_tree_e2e_matrix.py).

## User Story & Scenario Mapping

- **Story 25.6.1** (*Scenario 1 — Setup -> Sources -> Process -> LocalRAG/Obsidian Control-Tree Flow*): Implement real Flet control-tree traversal/interaction helpers and drive **Setup & Presets** (custom `state_dir`/`downloads_dir` + `1-Click Zero-PII Config`), drawer navigation to **Sources & Discovery** (scan real `tmp_path` documents), and drawer navigation to **Process & Targets** (consolidate + sync to local `ThreadingHTTPServer` `LocalRAG` endpoint and `Obsidian` vault directory), verifying `ConsolidatedSource` bundles, Obsidian Markdown notes, and updated `state.json` on disk.
- **Story 25.6.2** (*Scenario 2 — Media/STT, Pruning Guardrail, Compaction & Audio Studio Control-Tree Flow*): Drive real Flet widgets for media RSS/playlist + STT fallback (**Sources & Discovery** -> **Media & Recommender**), pruning guardrail without `force_prune` (`ContentLossBlockedError` guidance) and with `force_prune=True` (**Process & Targets** -> **Clean, Prune & Cluster**), dry-run compaction (**Process & Targets** -> **Compact & Merge**), and Audio Studio + citation lineage (**Audio Studio** with mock `AudioGateway`/`AudioDownloadGateway` boundary), verifying extracted transcripts, compacted bundle metrics, and `SourceLineageGraph` citation edges in the control tree.
- **Story 25.6.3** (*Scenario 3 — Checkpoint Recovery, State Retry & Diagnostics Control-Tree Flow*): Drive real Flet widgets for `SessionRecoveryEngine` checkpoint resume (**Monitor & Extract**), `SourceInspectorDashboard` failed entry retry + `state.json` persistence (**State, Settings & Diagnostics**), PII-scrubbed config JSON export/import, `DiagnosticExporter` (`diagnostics.zip` PII-free verification), and `HelpLinker` modal (`page.show_dialog` / `page.pop_dialog`).

---

### Task 1: Docs Checkpoint & Failing Gherkin Feature ([tests/features/79_gui_control_tree_e2e_matrix.feature](../../../tests/features/79_gui_control_tree_e2e_matrix.feature))

**Files:**
- Create: [tests/features/79_gui_control_tree_e2e_matrix.feature](../../../tests/features/79_gui_control_tree_e2e_matrix.feature)

- [ ] **Step 1: Commit this Stage D plan as a docs checkpoint before authoring tests.**

Run:
```bash
git add docs/superpowers/plans/2026-12-13-cap25-6-control-tree-e2e.md
git commit -m "docs: checkpoint Cap 25.6 control-tree E2E plan"
```

- [ ] **Step 2: Author [tests/features/79_gui_control_tree_e2e_matrix.feature](../../../tests/features/79_gui_control_tree_e2e_matrix.feature) verbatim from Cap 25 Spec Section 3.6.**
- [ ] **Step 3: Run `pytest` on a stubbed or missing step file to verify TDD red state.**

---

### Task 2: Real Flet Control-Tree Harness & Scenario 1 (Story 25.6.1)

**Files:**
- Create: [tests/step_defs/test_79_gui_control_tree_e2e_matrix.py](../../../tests/step_defs/test_79_gui_control_tree_e2e_matrix.py)

- [ ] **Step 1: Implement real Flet control-tree traversal and interaction helpers without `MagicMock` `Page` objects:**
  - `InMemoryConnection(Connection)` + `mount_real_page(app)` returning `(Session, ft.Page, InMemoryConnection)`.
  - `walk_controls(root)`, `find_control_by_label(...)`, `find_button(...)`, `find_textfield(...)`, `find_dropdown(...)`, `find_checkbox(...)`, `find_tabs(...)`, `select_tab(...)`.
  - `invoke_control_callback(control, event_name, data=...)` firing real `ft.Event` objects against `on_click`, `on_change`, or `on_select`.
  - `navigate_via_drawer_or_nav(page, workspace_name)` driving `page.drawer` (`NavigationDrawer.on_change`) or `page.navigation_bar` (`NavigationBar.on_change`) directly.

- [ ] **Step 2: Implement Scenario 1 (`Setup -> Sources -> Process -> LocalRAG/Obsidian`):**
  - Configure custom `state_dir` / `downloads_dir` text fields and click `1-Click Zero-PII Config` in **Setup & Presets**.
  - Navigate via drawer to **Sources & Discovery**, select `Local & Cloud` tab, scan real `tmp_path` documents (`.txt`, `.html`, `.md`).
  - Navigate via drawer to **Process & Targets**, consolidate bundles (`Consolidate Bundles`), sync to a local `ThreadingHTTPServer` `LocalRAG` endpoint, then sync to an `Obsidian` vault directory (`Execute Sync Pipeline`).
  - Assert `ConsolidatedSource` bundles, Obsidian Markdown notes, `LocalRAG` HTTP requests, and updated `state.json` exist on disk.

- [ ] **Step 3: Run Scenario 1 to verify green.**

Run:
```bash
uv run pytest tests/step_defs/test_79_gui_control_tree_e2e_matrix.py -k "LocalRAG" --no-cov -v
```

---

### Task 3: Scenario 2 — Media/STT, Pruning Guardrail, Dry-Run Compaction & Audio Studio (Story 25.6.2)

**Files:**
- Modify: [tests/step_defs/test_79_gui_control_tree_e2e_matrix.py](../../../tests/step_defs/test_79_gui_control_tree_e2e_matrix.py)

- [ ] **Step 1: Implement Scenario 2 step definitions:**
  - Start local `ThreadingHTTPServer` serving RSS XML + MP3 audio bytes and inject deterministic `_stt_engine` boundary double.
  - Drive **Sources & Discovery** -> **Media & Recommender** widgets (`Media / Playlist URL`, `Media Source Type`, `Enable Local Audio STT Fallback`, `Expand & Extract Media`) and verify extracted transcripts.
  - Navigate via drawer to **Process & Targets** -> **Clean, Prune & Cluster**; trigger pruning without `Force Prune (override ContentLossGuardrail)` to verify `ContentLossBlockedError` guidance in `last_error` and control tree, then enable `Force Prune` and re-run pruning.
  - Select **Compact & Merge** tab, keep `Dry-Run Preview Only` checked, click `Preview Compaction`, and verify projected `savings=` and `bundle_reduction=` with `dry_run=True` and `remote_synced=False`.
  - Navigate via drawer to **Audio Studio** (with injected `_MockAudioGateway` / `_MockAudioDownloadGateway`), generate Audio Overview, switch to **Citation Lineage** tab, click `Verify Citation Lineage`, and assert verified `SourceLineageGraph` citation edges render in the control tree.

- [ ] **Step 2: Run Scenario 2 to verify green.**

Run:
```bash
uv run pytest tests/step_defs/test_79_gui_control_tree_e2e_matrix.py -k "Audio Studio" --no-cov -v
```

---

### Task 4: Scenario 3 — Checkpoint Recovery, State Retry, Config Portability, Diagnostics & Help Modal (Story 25.6.3)

**Files:**
- Modify: [tests/step_defs/test_79_gui_control_tree_e2e_matrix.py](../../../tests/step_defs/test_79_gui_control_tree_e2e_matrix.py)

- [ ] **Step 1: Implement Scenario 3 step definitions:**
  - Seed an interrupted `SessionRecoveryEngine` checkpoint (`session_checkpoint.json`), `state.json` with a failed entry (`notebooklm_id == ""`) and a synced entry, and `errors.log` containing raw PII strings (`email` and file path).
  - Navigate via drawer to **Monitor & Extract**, click `Inspect Checkpoint` then `Resume Session`, and verify checkpoint purges on completion.
  - Navigate via drawer to **State, Settings & Diagnostics** (`State Inspector`), filter by `FAILED`, click `Retry Failed Entries` (wired to real `ObsidianTargetProvider`), verify `state.json` records the newly synced entry, and export sync history JSON.
  - Select `Settings & Overrides` tab, set overrides (`Maximum Words Cap (max_words)`, `Log Level`), click `Export Config JSON`, verify zero raw PII in exported JSON, click `Reset to Defaults`, then click `Import Config JSON` and verify overrides restore cleanly.
  - Select `Preflight & Diagnostics` tab, click `Run Preflight Check` and `Export Diagnostics Bundle` (verifying `diagnostics.zip` passes PII scrubbing), select a `Help Topic`, click `View Help`, and verify the `HelpLinker` `AlertDialog` opens via `page.show_dialog` and closes cleanly via `page.pop_dialog()`.

- [ ] **Step 2: Run full quality gates and complete validation suite.**

Run:
```bash
uv run ruff check .
uv run ruff format --check .
uv run ty check
uv run pytest tests/step_defs/test_79_gui_control_tree_e2e_matrix.py --no-cov -v
./scripts/validate_all.sh
```

- [ ] **Step 3: Commit Feature 25.6 cleanly on `feat/cap25-6-control-tree-e2e`.**

Run:
```bash
git add tests/features/79_gui_control_tree_e2e_matrix.feature tests/step_defs/test_79_gui_control_tree_e2e_matrix.py
git commit -m "test(gui): add Cap 25.6 unmocked Flet control-tree & real-backend E2E matrix"
```

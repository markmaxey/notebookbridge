# Handoff: Stage D Wave 2 & Wave 3 Execution (`Capabilities 33, 34 & 35`)

* **Created:** 2026-12-16
* **Source Session:** `ses_d802263abffe4DmQjduZrtUikC`
* **Primary Worktree:** `/home/markm/.local/share/opencode/worktree/7903cf/feat/cap33-35-impl` (branch `feat/cap33-35-impl`, HEAD `92d75b7`)
* **Main Repo Root:** `/home/markm/projects/NotebookLM` (`master` at `22a96b3`, PR #10 merged)
* **Execution Mode:** **Overnight / Unattended** (User pre-authorized PRs/merges on Green CI for Capabilities `33`, `34`, and `35`, parallel execution, and New Top-Level Session transitions at natural phase breaks)
* **Context-Transition Strategy:** New Top-Level Session (`246.7k` tokens >= `150k` threshold after Stage C merge + Wave 1 completion)

---

## Immediate Startup Step (Mandatory)

1. If your current working directory is not `/home/markm/.local/share/opencode/worktree/7903cf/feat/cap33-35-impl`, call `tools.opencode.session.move({ directory: "/home/markm/.local/share/opencode/worktree/7903cf/feat/cap33-35-impl" })` via `execute` before running any worktree commands.
2. Load `subagent-driven-development` and read:
   - `.superpowers/sdd/2026-12-16-cap33-35-implementation-plan/progress.md` (your live SDD ledger — Wave 1 Tasks `1.1`–`1.5` are complete, with deferred minor findings already recorded for the final whole-branch review)
   - `docs/superpowers/plans/2026-12-16-cap33-35-implementation-plan.md` (starting at Wave 2: Task `2.1`)
   - `docs/superpowers/specs/2026-12-16-cap33-35-source-library-ux-and-m3-design.md` (binding authority for conflicts/rulings)

---

## Current Repository State (Wave 1 Complete)

- **Stage C Docs-Only PR #10 (`docs/cap33-35-review`):** Merged to `master` (`22a96b3`) after all CI checks passed Green.
- **Wave 1 (`feat/cap33-35-impl`, HEAD `92d75b7`):** All 5 Wave 1 Tasks (`1.1`, `1.5`, `1.2`, `1.3`, `1.4`) implemented via TDD, verified with `pytest -p randomly --count=5`, `ty check src`, `ruff`, `verify_docs_integrity.py`, and approved by task-scoped reviewers:
  - `1.1` (`1591b18`, `1589f99`): `platformdirs>=4.3.0`, `atomic_replace_with_retry` (`threading.Event().wait`), `AppConfig` schema v2 (`theme_mode`, `~/.notebookbridge/` fallback, `are_configured_paths_writable()`, temporary Wave 1–2 `setup_completed` / `default_export_target` compatibility attributes).
  - `1.5` (`a0b158c`, merged `0c18f6d`): `tests/fixtures/corpus/builders.py` + `tests/conftest.py` `synthetic_corpus` fixture.
  - `1.2` (`637426a`): `src/notebookbridge/services/sync_ledger.py` (`SyncLedgerService`, `SyncMappingLedger`, `"::"` URL-encoded keys, `ledger_audit.jsonl`, one-way `state.json` migration).
  - `1.3` (`b74d2d9`, fix `ac0d23d`): `src/notebookbridge/services/source_library.py` (`SourceLibraryService`, PyYAML frontmatter, body-only hashing, `.library/blobs/<sha256>` + `.meta.json`, workspace-safe `tombstone_and_vacuum`).
  - `1.4` (`92d75b7`): `NotebookCapacityExceededError`, slot-aware `SingleNotebookCompactionEngine` (`45` slots / `450k` word split / PyYAML frontmatter), `NotebookSyncCoordinator` (multi-target export, two-phase selective remote removal, `reconcile_pending_deletes()`, safe local deletion).
- **Pre-generated Task Briefs Already on Disk:** `.superpowers/sdd/2026-12-16-cap33-35-implementation-plan/task-2.1-brief.md`, `task-2.2-brief.md`, `task-2.3-brief.md`.

### Unimplemented WSJF Capabilities in Scope (`docs/adr/0009-wsjf-feature-prioritization-matrix.md`)
All three active Capabilities (`33`, `34`, `35` — `Planned`) are pre-confirmed in scope (`0`–`32` are `Done`).

---

## Remaining Execution Plan (Waves 2 & 3)

Follow `subagent-driven-development` + `AGENTS.md` overrides (`general` subagents using default `agents.general.model`, zero standalone `def test_*` functions without `@scenario`, fresh scoped subagent for fix rounds, check `context/usage` after Wave 2 and transition again if `>= 150k` before Wave 3!):

1. **Wave 2 — Legacy Cleanup, Diagnostics, Help Linker & CLI/Adapter Validation (`feat/cap33-35-impl`):**
   - **Task 2.1 (Sequential Gate):** Atomically remove `encrypted_vault.py`, `virality.py`, `--default-target`, decouple `gui/workspaces/setup_presets.py`, and remove/update retired tests + folder `README.md`s. Review Task 2.1 before 2.2/2.3.
   - **Task 2.2 & Task 2.3 (Parallel within worktree, disjoint files, Coordinator-serialized commits):**
     - **2.2:** `PreflightValidator.run_health_check()` (6 synchronous probes), `DiagnosticExporter` (`"package": "notebookbridge"`, `2 MB` / `5,000`-line cap, extended `sanitize_pii()`), `GitHubBugReporter.MAX_ISSUE_URL_CHARS = 1800`, `HelpLinker` (`file://` / GitHub fallback + local HTML anchor viewer).
     - **2.3:** CLI subcommands (`library list|prune|delete|reconcile`, `health`, `bug-report`) + `validate_destination_name` / `validate_writable_destination_dir` across target adapters.
   - Check `context/usage` at end of Wave 2 and spawn a fresh top-level session for Wave 3 if `>= 150k`.

2. **Wave 3 — Material 3 Theme, 5-Destination Shell Cutover, Ergonomic Views & Thread Safety:**
   - Remember: All Wave 3 implementers & reviewers MUST load `.opencode/skills/flet-desktop-ui/SKILL.md` (`flet-desktop-ui`), `ux-heuristics`, `refactoring-ui`, and `ux-writing`.
   - **Task 3.1 (Sequential Anchor):** `gui/theme.py`, 5-destination `UseCaseDestination`, delete `gui/workspaces/`, drop `AppConfig` compatibility shims, sync Cap 32 shell/import tests & docs.
   - **Task 3.2 & Task 3.3 (Parallel within worktree, disjoint view files, Coordinator-serialized commits):** `SourceLibraryView` + `ImportExportView` (`3.2`) and `CompactNotebookView` + `MergeNotebooksView` + Coordinator extraction (`3.3`).
   - **Task 3.4 (Sequential):** `SettingsToolsView`, 2-step Bug Report modal, Playwright E2E sync (`uv run pytest -m gui_e2e`).

3. **Final Whole-Branch Review, Validation, PR & Release Readiness:**
   - Run final whole-branch review (triaging deferred minor findings in `progress.md`), update `docs/adr/0009-wsjf-feature-prioritization-matrix.md`, `docs/backlog/tech-debt-register.md`, and `smart-docs`, run `./scripts/validate_all.sh`, `uv run pytest -m gui_e2e`, and `uv run pyinstaller packaging/notebookbridge.spec --noconfirm --clean`.
   - Push `feat/cap33-35-impl`, open PR targeting `master`, watch CI (`ubuntu-latest` + `windows-latest`), and auto-merge on Green CI (since pre-authorized for Cap 33–35 in Overnight mode). Then ask the user whether to bump the version and cut a new `vX.Y.Z` release!

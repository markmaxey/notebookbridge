# SDLC Preventions, Gate Hardening & `v3.16.1` Release Plan

> **For agentic workers:** Execute via a fresh top-level OpenCode session (`chore/sdlc-preventions-v3161`) after [PR #79](https://github.com/markmaxey/notebookbridge/pull/79) merges. Use `uv` exclusively and 100% Gherkin BDD (`.feature` + `@scenario`) for every test. All process, skill, and gate changes MUST be committed to the repo so they are repeatable.

**Goal:** Harden the automated SDLC gates so every failure class from the `#64`–`#77` batch is caught *before* push/release, merge [PR #79](https://github.com/markmaxey/notebookbridge/pull/79), commit repeatable process/checklist updates, and ship everything in patch release **`v3.16.1`**.

**Tech Stack:** Python 3.11+ (`uv` exclusively), AST static gates (`scripts/audit_ux_patterns.py`), [Flet](https://flet.dev) `1.1.4`, [Playwright](https://playwright.dev), [pytest-bdd](https://pytest-bdd.readthedocs.io) / [pytest](https://docs.pytest.org), [Ruff](https://docs.astral.sh/ruff/), `ty`, [GitHub Actions](https://github.com/features/actions).

## Table of Contents

- [Session Plan](#session-plan)
- [Global Constraints](#global-constraints)
- [Wave A: Merge PR #79 & Cleanup](#wave-a-merge-pr-79--cleanup)
- [Wave B: Automated Gates & Shared Safeguards (`chore/sdlc-preventions-v3161`)](#wave-b-automated-gates--shared-safeguards-choresdlc-preventions-v3161)
- [Wave C: Committed Process, Checklist & Docs Updates](#wave-c-committed-process-checklist--docs-updates)
- [Wave D: Release `v3.16.1`](#wave-d-release-v3161)

## Session Plan

| Session | Role | Scope | Lifecycle |
| :--- | :--- | :--- | :--- |
| **Session 1 (Current Orchestrator)** | `ses_d42ded4ddffejKXWWvWWSu96Ku` | Plan approval, merge [PR #79](https://github.com/markmaxey/notebookbridge/pull/79) once CI (`sh_2be1f857a001sfaxIJfNfIwbmM`) finishes, prune worktree, spawn Session 2 | Active until PR #79 merges & handoff completes |
| **Session 2 (New Top-Level Session)** | *To be created at kickoff* | Execute **Wave B** (AST gates, sibling audit, `error_classification.py`, default-constructor smoke, pytest marks/warnings, LLOC CI adjustment) + **Wave C** (commit checklist & repo skill/process updates) → PR → watch CI → merge to `master` | Fresh context (`~0k` start) |
| **Session 3 (New Top-Level Session)** | *To be created after Wave B/C PR merges* | Execute **Wave D** (`notebookbridge-release`: bump `3.16.0` → `3.16.1`, sync `packaging/`, release PR → merge → annotated `v3.16.1` tag → watch `release.yml` → confirm `Latest`) | Fresh context (`~0k` start) |

## Global Constraints

- Use `uv` exclusively (`uv run pytest`, `uv run ruff check .`, `uv run ty check src`).
- 100% Gherkin BDD: `.feature` paired 1:1 with `@scenario` step definitions (zero standalone `def test_*`).
- Run `uv run pytest --no-cov -p randomly --count=5 <touched_tests>` and `uv run python scripts/verify_docs_integrity.py`.
- Emit ASCII-only stdout in `src/` and `scripts/`.
- All repo skill/checklist/CI changes are **committed** to git (never left only in chat memory).
- **Subagent reliability guardrail:** Do **not** spawn long multi-turn `general` subagents (which occasionally fail with transient `Requests ending with a model turn are not supported.` API errors). Execute each Wave B/C task directly in short, focused edit->test->commit cycles inside the fresh top-level session.

---

## Wave A: Merge PR #79 & Cleanup

- [ ] **Task 1:** Wait for background CI watcher `sh_2be1f857a001sfaxIJfNfIwbmM` on [PR #79](https://github.com/markmaxey/notebookbridge/pull/79) (`dc85d51`). Once `ubuntu-latest` + `windows-latest` + `Strict GUI Visual Snapshot Gate` are green, run `gh pr merge 79 --merge --delete-branch`, pull `master`, and remove `~/.local/share/opencode/worktree/7903cf/fix/16-doc-skip-reason-retry-button`.

---

## Wave B: Automated Gates & Shared Safeguards (`chore/sdlc-preventions-v3161`)

- [ ] **Task 2: Transitive UI-thread blocking AST gate (`scripts/audit_ux_patterns.py`)**
  - Extend `scripts/audit_ux_patterns.py` to build a lightweight intra-file/module call check flagging `_on_*` / button handlers that reach `sync_playwright().start()`, `execute_target_pipeline()`, or `*_worker()` without crossing `run_background_task(...)`.
  - Add Red → Green BDD scenarios in `tests/features/packaging_ci/static_flet_ux_ast_gate.feature` & `tests/step_defs/packaging_ci/test_static_flet_ux_ast_gate.py`.

- [ ] **Task 3: Audit & guard the 3 sibling `sync_playwright().start()` sites**
  - Inspect all GUI callers of `dynamic_scraper.py:117`, `cloud_storage.py:773`, and `auth_sessions.py:515` using `graphify callers` / `rg`.
  - Wrap any UI-thread caller in `coordinator.run_background_task(...)` with a BDD regression test; mark CLI-only/background-only callers explicitly.

- [ ] **Task 4: Write-only control-binding AST gate (`scripts/audit_ux_patterns.py`)**
  - Flag any `ft.Dropdown`, `ft.Checkbox`, or `ft.Switch` backing attribute (`self.<attr>`) assigned in `__init__` / `_on_*_changed` but never read outside UI setup (prevents `#75`-style no-op controls).
  - Add Red → Green BDD scenario + verify zero false positives across `src/notebookbridge/gui/`.

- [ ] **Task 5: Nested-scroll clearance & axis-aware geometry gate**
  - Extend `scripts/audit_ux_patterns.py` to flag any `ft.ListView(scroll=...)` nested inside a scrollable `ft.Column` lacking explicit right-side clearance margin (`>= 16px`, prevents `#69`/`#72`).
  - Keep axis-aware `expand=True` check in `tests/step_defs/e2e/test_gui_inputs_and_layout_parity.py` (allows horizontal `expand=True` on direct children of non-wrapping `ft.Row`).
  - Add Red → Green BDD scenario.

- [ ] **Task 6: E2E raw `page.keyboard.type(` AST ban**
  - Extend `scripts/audit_ux_patterns.py` (or a dedicated lightweight check in `tests/step_defs/packaging_ci/test_static_flet_ux_ast_gate.py`) to forbid bare `page.keyboard.type(` outside `tests/e2e/gui/flet_helpers.py` (prevents `#65` permanently).
  - Add Red → Green BDD scenario.

- [ ] **Task 7: Shared recoverable error classifier (`src/notebookbridge/gui/error_classification.py`)**
  - Extract a single small module classifying expected/recoverable user conditions (`OCREngineUnavailableError`, incomplete auth redirect/cancel/timeout `ValidationError`, legacy `.doc` skip, cloud placeholder) for reuse by `universal_app.py` and `add_sync_wizard.py` instead of ad-hoc denylists (prevents `#64`/`#66`/`#79` drift).
  - Add BDD test proving all recoverable conditions suppress global bug-report escalation while unexpected exceptions still escalate.

- [ ] **Task 8: Default-constructor / missing-binary smoke test**
  - Add one fast BDD test exercising the **real default constructors** (`PlaywrightNotebookLMGateway()` with mocked redirect, `OCREngineAdapter` with `is_available() == False`) without bypassing them via mock gateways.

- [ ] **Task 9: Register missing pytest marks & scoped deprecation guard (`pyproject.toml`)**
  - Register `@cap46`, `@regression`, `@feature_46_1`, `@feature_46_2`, `@feature_46_3` in `[tool.pytest.ini_options].markers`.
  - Add narrow `filterwarnings = ["error::DeprecationWarning:notebookbridge"]` scoped strictly to our package (zero third-party noise).

- [ ] **Task 10: Move LLOC enforcement off PR merge conflicts (`.github/workflows/ci.yml` & `release.yml`)**
  - Run `measure_lloc.py --check-docs` as advisory (`continue-on-error: true` or warning) on PR CI, and keep it hard-failing on `master` pushes and `vX.Y.Z` release builds (`release.yml`), eliminating parallel-PR conflicts on `docs/architecture/6_Development_View.md`.
  - Update `tests/step_defs/packaging_ci/test_quickstart_docs_and_lloc_telemetry.py` accordingly if needed.

- [ ] **Task 10a: Pre-commit fast subset for `audit_ux_patterns.py` + `verify_docs_integrity.py`**
  - Add fast (~1s) local pre-commit hooks in `.pre-commit-config.yaml` running `uv run python scripts/audit_ux_patterns.py` and `uv run python scripts/verify_docs_integrity.py` on commit (catches AST/doc drift before pushing to CI).

- [ ] **Task 10b: Release-tag version consistency preflight in `.github/workflows/release.yml`**
  - Add a fast pre-build step asserting `pyproject.toml`, `src/notebookbridge/__init__.py`, `packaging/notebookbridge-rpm.spec`, and the pushed `vX.Y.Z` tag all match before launching matrix installer builds.

- [ ] **Task 10c: Hostile-FS seam smoke test (`MixedFilesystemBrowserDialog.confirm()` → `_on_mixed_browser_confirmed()`)**
  - Add one Gherkin BDD scenario running the hostile-FS fixture corpus (`__MACOSX/`, `._*`, OneDrive placeholder, unreadable image without [Tesseract](https://github.com/tesseract-ocr/tesseract), subfolder) through the real dialog-to-wizard callback seam so future scan/browser changes preserve staging resilience.

---

## Wave C: Committed Process, Checklist & Docs Updates

- [ ] **Task 11: Commit repeatable checklists into repo skills & docs**
  - **`docs/ACCEPTANCE_TESTING.md`:** Add the 6-line **Pre-Release Windows `--onedir` Smoke Checklist** *(unauthenticated 1-click sign-in, mixed folder + subfolder + image without Tesseract, build bundles & inspect Step 2 + Step 3, sync to NotebookLM, clean error recovery)*.
  - **`.opencode/skills/pre-mortem/SKILL.md` (if repo-tracked):** Add 3-line check: *(default constructor when unconfigured, missing Windows binaries, sibling `file:line` callers)*.
  - **`.opencode/skills/ux-grill/SKILL.md`:** Add **Empty-State Gating** (`disabled_when`) and **Dialog Callback Parity** (every dialog flag verified against receiver signature) checks.
  - **`docs/quality/defect-retrospectives.md`:** Record the prevention outcomes for PR `#78` / `#79` / `#80` and link each automated gate.
- [ ] **Task 12: Validate Wave B + C, open PR, watch CI & merge to `master`**
  - Run `uv run ruff check . && uv run ruff format --check . && uv run ty check src && uv run python scripts/verify_docs_integrity.py` + `uv run pytest --no-cov -p randomly --count=5 <touched_tests>`.
  - Open PR, watch `ubuntu-latest` + `windows-latest` CI to green, and merge to `master`.

---

## Wave D: Release `v3.16.1`

- [ ] **Task 13:** In **Session 3**, load `notebookbridge-release`, bump `3.16.0` → `3.16.1`, sync `packaging/`, refresh `docs/architecture/6_Development_View.md` LLOC table, update `CHANGELOG.md`, run validation + [PyInstaller](https://pyinstaller.org) smoke checks, open & merge release PR, push annotated `v3.16.1` tag, watch `.github/workflows/release.yml` to green, and confirm **`v3.16.1`** is published as `Latest`.

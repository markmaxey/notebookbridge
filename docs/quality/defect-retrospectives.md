# Defect Escape Retrospectives

Tracks why bugs escaped earlier SDLC phases (`analysis`, `design`, `implementation`, `testing`, `ci-parity`) across batched bugfix PRs (`github-pr-issue-loop` Path C).

When any `Failure Class` reaches **>= 2 bugs in a single batch** or **>= 3 bugs total**, a background `research` subagent runs automatically to propose concrete tooling, testing, process-gate, or skill-guardrail preventions (tracked as separate `enhancement` issues or ranked proposals — never silently applied inside a bugfix PR).

## Table of Contents

- [Escape Ledger](#escape-ledger)
- [Recurring Themes & Prevention Proposals](#recurring-themes--prevention-proposals)

## Escape Ledger

| Date | PR | Issue | Escape Phase | Failure Class | Why It Escaped |
| --- | --- | --- | --- | --- | --- |
| 2026-12-27 | #54 | #49 | ci-parity | incomplete_installer_payload_and_missing_post_install_smoke_check | `generate_wix_msi_spec()` emitted an empty `_internal` `<CreateFolder />`; `release.yml` ran silent `msiexec /i`/`/x` without verifying payload or launching the binary. |
| 2026-12-27 | #54 | #50 | implementation / testing | flet_layout_wrapper_and_windows_fs_edge_cases | `with_semantics()` stripped `expand=True` inside `ft.Row`; `ListView.scroll=None` hid scrollbars; fixtures lacked `__MACOSX`/`._*`, OneDrive, and Windows reparse-point paths. |
| 2026-12-27 | #54 | #51 | implementation / testing | dropped_state_and_ui_thread_blocking | Tests exercised dialog and scan helpers in isolation without a callback-seam BDD test asserting `_on_mixed_browser_confirmed` merges candidates and dispatches asynchronously. |

## Recurring Themes & Prevention Proposals

1. **[Applied in `chore/sdlc-preventions-batch-54`]** Auto-forward `expand` in `with_semantics()` (`src/notebookbridge/gui/theme.py`) and unwrap `ft.Semantics` / `with_semantics` in `scripts/audit_ux_patterns.py`.
2. **[Applied in `chore/sdlc-preventions-batch-54`]** Require explicit `scroll=ft.ScrollMode.ALWAYS` or `AUTO` on every `ft.ListView(...)` in `scripts/audit_ux_patterns.py` (fixed sibling `src/notebookbridge/gui/views/settings_tools.py:553`).
3. **[Applied in `chore/sdlc-preventions-batch-54`]** Remove `|| true` from `dpkg-deb --build` and `hdiutil create` in `.github/workflows/release.yml`.
4. **[Applied globally]** Codified **Automatic Sibling/Variant Sweep** in `~/.config/opencode/AGENTS.md` and `~/.config/opencode/skills/github-pr-issue-loop/SKILL.md`, plus updated `ux-grill`, `pre-mortem`, and `lifecycle-pipeline` checklists.
5. **[Follow-up enhancement]** Extend post-install/extract launch smoke checks to Windows `.zip`, Linux `.tar.gz`/`.deb`, and macOS `.tar.gz`/`.dmg` in `.github/workflows/release.yml`.
6. **[Follow-up enhancement]** Add a shared hostile-FS BDD fixture corpus (`__MACOSX/`, `._*`, OneDrive placeholders, reparse points, >260-char/non-ASCII paths) under `tests/fixtures/`.
7. **[Follow-up enhancement]** Extend `scripts/audit_ux_patterns.py` sync-I/O check to flag `_on_*` UI handlers calling `*_worker` / `scan_*` / `discover_*` synchronously.

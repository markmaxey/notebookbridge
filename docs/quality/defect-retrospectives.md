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
| 2026-12-28 | #78 | #64 | implementation / testing | error_handling_and_catalog_mro | `_handle_local_parse_error` only suppressed `.doc` errors, and `FriendlyErrorTranslator` checked exact class names instead of MRO bases. |
| 2026-12-28 | #78 | #65 | ci-parity / testing | ui_timing_race | `_type_compact_name_field` bypassed the shared resilient typing helper with unpaced single-shot `page.keyboard.type(value)`, racing Flutter Web on `macos-15-intel`. |
| 2026-12-28 | #78 | #66 | implementation / testing | default_mode_mismatch_and_overbroad_error | Tests exercised mocked gateways instead of the default `headless=True` `PlaywrightNotebookLMGateway` during 1-Click Re-Auth and did not suppress expected auth `ValidationError`s. |
| 2026-12-28 | #78 | #68 | implementation / testing | dropped_callback_state | `_on_mixed_browser_confirmed` dropped `dialog.state.include_subfolders` when calling `_scan_files_worker` / `load_candidate_sources_from_path`. |
| 2026-12-28 | #78 | #69 | testing / layout | nested_scrollable_scrollbar_overlap | Unit tests only checked `ListView.scroll == ScrollMode.ALWAYS` without verifying horizontal clearance between the nested `ListView` container and outer `Column` scrollbar. |
| 2026-12-28 | #78 | #70 | implementation / testing | async_event_loop_blocking | `sync_to_targets()` ran `execute_target_pipeline()` synchronously on [Flet](https://flet.dev)'s asyncio event-loop thread, triggering `sync_playwright().start()` inside the loop. Sibling sites: `dynamic_scraper.py:117`, `cloud_storage.py:773`, `auth_sessions.py:515`. |
| 2026-12-28 | #78 | #71 | implementation / testing | missing_control_disabled_guard | Step 2 `_inspect_bundles_btn` had no `disabled=` guard tied to bundle existence. |
| 2026-12-28 | #78 | #72 | implementation / testing | nested_scroll_and_metadata_wiring | Embedded `BundleInspector` used nested `AUTO` scroll and read `content_hash.value` instead of `composite_hash.hash_value`. |
| 2026-12-30 | #95 | #84 | implementation / manual QA | ux_contract_drift_and_flet_dialog_layout | Existing test asserted `"Paste" in url` placeholder instead of decoded pre-filled Markdown, and headless tests did not check `AlertDialog(scrollable=True)`. |
| 2026-12-30 | #95 | #94 | implementation / integration | dropped_context_empty_diagnostic_artifact | Diagnostic ZIP tests checked ZIP existence and standalone scrubbing, never that bug-report flows populated `errors.log` / `error_context.json`. |
| 2026-12-30 | #95 | #85 | implementation / integration | exception_classification_gap | `UnsupportedFormatError` fell through to `_report_error()`; no BDD scenario loaded a folder containing `.m4a` via `load_candidate_sources_from_path`. |
| 2026-12-30 | #95 | #86 | integration / live DOM & GUI rendering | upstream_dom_selector_drift_and_duplicate_ui | Tests relied on legacy `[data-notebook-id]` fake DOM fixtures and `_format_defer_reason` mirrored raw `str(InterfaceDriftError)` to alert card, feedback text, and status bar. |
| 2026-12-30 | #95 | #87 | implementation / testing | internal_id_leak_and_text_metric_formatting | Inspector rendered internal `source_id` / flat metric text instead of original filenames and visual metric rows. |
| 2026-12-30 | #95 | #88 | design / testing | noisy_per_page_warnings_and_default_mode | Scanned PDFs emitted per-page warning rows instead of a collapsed summary, and NotebookLM did not default to raw passthrough. |
| 2026-12-30 | #95 | #89 | design / UX | redundant_step3_diagnostic_chrome | Step 3 exposed a visible `"Pre-Update Metadata Audit"` `ExpansionTile` even when auto-fix succeeded cleanly with zero blocking issues. |
| 2026-12-30 | #95 | #90 | implementation / testing | bundle_framing_leak_in_inspector | `BundleInspector` displayed concatenated bundle framing content instead of original `SourceDocument` basenames and stripped compact body; `test_step3_bundle_inspector_embedded_layout` also reused one `SourceDocument` across two bundles. |
| 2026-12-30 | #95 | #92 | UX / testing | indeterminate_long_running_progress | Long-running compaction lacked determinate file/page progress, elapsed seconds, scanned-PDF hint, and clean reset on completion. |

## Recurring Themes & Prevention Proposals

1. **[Applied in `chore/sdlc-preventions-batch-54`]** Auto-forward `expand` in `with_semantics()` (`src/notebookbridge/gui/theme.py`) and unwrap `ft.Semantics` / `with_semantics` in `scripts/audit_ux_patterns.py`.
2. **[Applied in `chore/sdlc-preventions-batch-54`]** Require explicit `scroll=ft.ScrollMode.ALWAYS` or `AUTO` on every `ft.ListView(...)` in `scripts/audit_ux_patterns.py` (fixed sibling `src/notebookbridge/gui/views/settings_tools.py:553`).
3. **[Applied in `chore/sdlc-preventions-batch-54`]** Remove `|| true` from `dpkg-deb --build` and `hdiutil create` in `.github/workflows/release.yml`.
4. **[Applied globally]** Codified **Automatic Sibling/Variant Sweep** in `~/.config/opencode/AGENTS.md` and `~/.config/opencode/skills/github-pr-issue-loop/SKILL.md`, plus updated `ux-grill`, `pre-mortem`, and `lifecycle-pipeline` checklists.
5. **[Follow-up enhancement]** Extend post-install/extract launch smoke checks to Windows `.zip`, Linux `.tar.gz`/`.deb`, and macOS `.tar.gz`/`.dmg` in `.github/workflows/release.yml`.
6. **[Follow-up enhancement]** Add a shared hostile-FS BDD fixture corpus (`__MACOSX/`, `._*`, OneDrive placeholders, reparse points, >260-char/non-ASCII paths) under `tests/fixtures/`.
7. **[Applied in `chore/sdlc-preventions-v3161`]** Extended [scripts/audit_ux_patterns.py](../../scripts/audit_ux_patterns.py) with:
   - Transitive UI-thread blocking call check (`_on_*` → `sync_playwright()`, `execute_target_pipeline()`, `*_worker()` without `run_background_task(...)`) — caught & fixed `_on_execute_export_clicked` and `_on_notebooklm_jit_signin_success` in [src/notebookbridge/gui/views/add_sync_wizard.py](../../src/notebookbridge/gui/views/add_sync_wizard.py) (`#70`).
   - Write-only control-binding check (`ft.Dropdown`/`ft.Checkbox`/`ft.Switch` backing attrs assigned from `e.control.value` but never read outside UI setup) (`#75`).
   - Nested-scroll right-clearance check (`ft.ListView(scroll=...)` inside scrollable `ft.Column` requires `>= 16px` right clearance) (`#69`/`#72`).
   - Bare `page.keyboard.type(` ban outside [tests/e2e/gui/flet_helpers.py](../../tests/e2e/gui/flet_helpers.py) (`#65`).
8. **[Applied in `chore/sdlc-preventions-v3161`]** Audited sibling `sync_playwright().start()` sites ([dynamic_scraper.py](../../src/notebookbridge/adapters/dynamic_scraper.py), [cloud_storage.py](../../src/notebookbridge/adapters/cloud_storage.py), [auth_sessions.py](../../src/notebookbridge/services/auth_sessions.py)); wrapped `_load_folder` in [add_sync_wizard.py](../../src/notebookbridge/gui/views/add_sync_wizard.py) in `coordinator.run_background_task(...)` and annotated background-only sites.
9. **[Applied in `chore/sdlc-preventions-v3161`]** Extracted shared recoverable error classifier [src/notebookbridge/gui/error_classification.py](../../src/notebookbridge/gui/error_classification.py) reused by [universal_app.py](../../src/notebookbridge/gui/universal_app.py) and [add_sync_wizard.py](../../src/notebookbridge/gui/views/add_sync_wizard.py) (`#64`/`#66`/`#79`), plus default-constructor smoke test ([test_default_constructor_smoke.py](../../tests/step_defs/security_resilience/test_default_constructor_smoke.py)) and hostile-FS browser-to-wizard seam smoke test ([test_hostile_fs_browser_seam.py](../../tests/step_defs/sources_discovery/test_hostile_fs_browser_seam.py)) — caught & fixed missing `__MACOSX`/`._*` filtering in `_collect_local_files`.
10. **[Applied in `chore/sdlc-preventions-v3161`]** Added fast local pre-commit hooks in [.pre-commit-config.yaml](../../.pre-commit-config.yaml), made LLOC drift advisory on PRs while enforced on `master` and releases ([.github/workflows/ci.yml](../../.github/workflows/ci.yml), [.github/workflows/release.yml](../../.github/workflows/release.yml)), added release-tag version consistency preflight, registered `@cap46`/`@regression`/`@feature_46_*` [pytest](https://docs.pytest.org) marks with scoped `DeprecationWarning:notebookbridge` guard in [pyproject.toml](../../pyproject.toml), and documented the pre-release Windows `--onedir` smoke checklist in [docs/ACCEPTANCE_TESTING.md](../ACCEPTANCE_TESTING.md).
11. **[Applied in `chore/sdlc-attachment-and-gui-contract`, `#93`]** Codified the mandatory **Attachment-First Rule** (always download and inspect attached PNG images and ZIP archives before classifying or planning any GitHub issue), the **Batch PR Traceability Table** (`Issue -> Commit SHA -> Repro Test -> Action`), and **cross-platform non-flaky test hygiene** (semantic/structural blocking assertions, screenshots as PR artifacts, live external DOM isolated from PR CI) in `~/.config/opencode/skills/github-pr-issue-loop/SKILL.md`.

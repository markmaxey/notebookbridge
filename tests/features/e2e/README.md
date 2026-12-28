# Gherkin Features: `e2e`

End-to-end verification specs organized into **Tier 1: Primary Use-Case E2E Suites** (`uc_*.feature`) and **Tier 2: Supporting Infrastructure, Performance, Cross-OS & Smoke Gates**.

## Table of Contents

- [Traceability Diagram](#traceability-diagram)
- [Tier 1: Primary Use-Case E2E Suites](#tier-1-primary-use-case-e2e-suites)
- [Tier 2: Supporting Infrastructure, Performance, Cross-OS & Smoke Gates](#tier-2-supporting-infrastructure-performance-cross-os--smoke-gates)

## Traceability Diagram

```mermaid
flowchart LR
    Dom["e2e"] --> T1["Tier 1: Primary Use-Case E2E (uc_*.feature)"]
    Dom --> T2["Tier 2: Supporting Infra, Perf & Smoke E2E"]
    T1 --> UC1["uc_import_process_export_e2e.feature"]
    T1 --> UC2["uc_compact_notebook_e2e.feature"]
    T1 --> UC3["uc_merge_notebooks_e2e.feature"]
    T1 --> ST["uc_settings_tools_e2e.feature"]
    T2 --> GNS["gui_navigation_scroll_and_help_e2e.feature"]
    T2 --> WNS["wizard_navigation_and_scroll.feature"]
    T2 --> GIL["gui_inputs_and_layout_parity.feature"]
    T2 --> GNP["gui_notebooklm_preview_and_issues.feature"]
    T2 --> GST["gui_staged_tree_and_all_view_polish.feature"]
    T2 --> GBP["gui_behavioral_parity_and_visual_qa.feature"]
    T2 --> C40["cap40_gui_hardening_and_e2e_parity.feature"]
    T2 --> C41A["cap41_tier1_gui_journeys_and_regressions.feature"]
    T2 --> C41B["cap41_tier2_fuzzing_and_issue_context.feature"]
    T2 --> C46["cap46_two_column_bundle_inspector.feature"]
    T2 --> OCR64["ocr_unavailable_live_e2e.feature"]
```

## Tier 1: Primary Use-Case E2E Suites

One canonical feature per Primary Use Case (`UC-1`–`UC-3`) plus `Settings & Tools` (`ST-1`–`ST-3`), testing every variation start-to-finish end-to-end without duplicating per-variation CLI paths (thin CLI argument parity lives in `cli_use_case_parity.feature`).

| Feature File | Feature Title | Scenarios | Capability / Feature | Bound Test Module(s) |
| :--- | :--- | :---: | :--- | :--- |
| [uc_compact_notebook_e2e.feature](uc_compact_notebook_e2e.feature) | UC-2 End-to-End Compact a Notebook Workflows | 4 | Capability 32 (32.6) | [test_uc_compact_notebook_e2e.py](../../step_defs/e2e/test_uc_compact_notebook_e2e.py) |
| [uc_import_process_export_e2e.feature](uc_import_process_export_e2e.feature) | UC-1 End-to-End Import, Process, and Export Workflows | 9 | Capability 32 (32.6) | [test_uc_import_process_export_e2e.py](../../step_defs/e2e/test_uc_import_process_export_e2e.py) |
| [uc_merge_notebooks_e2e.feature](uc_merge_notebooks_e2e.feature) | UC-3 End-to-End Merge Notebooks Workflows | 3 | Capability 32 (32.6) | [test_uc_merge_notebooks_e2e.py](../../step_defs/e2e/test_uc_merge_notebooks_e2e.py) |
| [uc_settings_tools_e2e.feature](uc_settings_tools_e2e.feature) | Settings and Tools End-to-End Lifecycle and Desktop Launch | 6 | Capability 32 (32.6) | [test_uc_settings_tools_e2e.py](../../step_defs/e2e/test_uc_settings_tools_e2e.py), [test_uc_gui_playwright_e2e.py](../../../tests/e2e/gui/test_uc_gui_playwright_e2e.py) |

## Tier 2: Supporting Infrastructure, Performance, Cross-OS & Smoke Gates

Non-functional quality, harness readiness, session determinism, scale/performance budgets, and rendered-UI / live external smoke probes supporting the primary use cases.

| Feature File | Feature Title | Scenarios | Capability / Feature | Bound Test Module(s) |
| :--- | :--- | :---: | :--- | :--- |
| [cross_platform_linux_parity.feature](cross_platform_linux_parity.feature) | 28.3 Cross-Platform Linux Parity Suite and Multi-Viewport Sweeps | 4 | Capability 28 (28.3) | [test_cross_platform_linux_parity.py](../../step_defs/e2e/test_cross_platform_linux_parity.py), [test_gui_viewport_sweep_e2e.py](../../../tests/e2e/gui/test_gui_viewport_sweep_e2e.py) |
| [flet_textfield_typing_resilience.feature](flet_textfield_typing_resilience.feature) | Flutter Web [Flet](https://flet.dev) TextField Typing Race Resilience | 1 | Issue #65 Regression Guard | [test_flet_textfield_typing_resilience.py](../../step_defs/e2e/test_flet_textfield_typing_resilience.py) |
| [e2e_benchmarks.feature](e2e_benchmarks.feature) | NotebookLM End-to-End Performance Benchmarks and Audit Metrics | 3 | Capability 5 (5.3) | [test_e2e_benchmarks.py](../../../tests/e2e/test_e2e_benchmarks.py) |
| [e2e_system_flow.feature](e2e_system_flow.feature) | NotebookLM End-to-End Integration System Flow | 4 | Core | [test_system_flow.py](../../../tests/e2e/test_system_flow.py) |
| [gui_control_tree_e2e_matrix.feature](gui_control_tree_e2e_matrix.feature) | 25.6 Unmocked [Flet](https://flet.dev) Control-Tree & Real-Backend BDD Test Matrix | 3 | Capability 25 (25.6) *(Superseded by Tier 1 `uc_*.feature` in Cap 32)* | [test_gui_control_tree_e2e_matrix.py](../../step_defs/e2e/test_gui_control_tree_e2e_matrix.py) |
| [gui_e2e_harness_preflight.feature](gui_e2e_harness_preflight.feature) | 25.7a GUI E2E Harness Preflight Policy and Ephemeral Subprocess Lifecycle | 6 | Capability 25 (25.7a) | [test_gui_e2e_harness_preflight.py](../../step_defs/e2e/test_gui_e2e_harness_preflight.py) |
| [gui_playwright_browser_e2e.feature](gui_playwright_browser_e2e.feature) | 25.7 [Playwright](https://playwright.dev) Rendered-UI E2E Verification Suite | 3 | Capability 25 (25.7) | [test_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_gui_playwright_browser_e2e.py) |
| [gui_production_parity_ux.feature](gui_production_parity_ux.feature) | 26.1 Production GUI Gateway Wiring, Auth Flow, Remote Dispatch & UX Parity | 6 | Capability 26 (26.1) | [test_gui_production_parity_ux.py](../../step_defs/e2e/test_gui_production_parity_ux.py) |
| [gui_session_determinism.feature](gui_session_determinism.feature) | 28.2 Deterministic Flet Web Session Isolation and Wait Hardening | 2 | Capability 28 (28.2) | [test_gui_session_determinism.py](../../step_defs/e2e/test_gui_session_determinism.py) |
| [hybrid_smoke_suite.feature](hybrid_smoke_suite.feature) | 17.1 Hybrid Dual-Mode E2E Smoke Test Suite | 4 | Capability 17 (17.1), Capability 19 (19.4) | [test_cli_offline_smoke.py](../../../tests/e2e/smoke/test_cli_offline_smoke.py), [test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py) |
| [live_acceptance.feature](live_acceptance.feature) | Live Acceptance Test Suite | 1 | Capability 11 (11.2) | [test_live_acceptance.py](../../step_defs/e2e/test_live_acceptance.py) |
| [smoke_fixtures_and_package_probes.feature](smoke_fixtures_and_package_probes.feature) | 26.2b Smoke Fixtures and Published Package Probe Verification | 3 | Capability 26 (26.2) | [test_fixtures.py](../../../tests/e2e/smoke/test_fixtures.py), [test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py) |
| [synthetic_batch_scale.feature](synthetic_batch_scale.feature) | Synthetic Multi-Format Offline Batch Scale Test Suite | 2 | Capability 19 (19.1) | [test_batch_scale.py](../../../tests/e2e/test_batch_scale.py) |
| [gui_navigation_scroll_and_help_e2e.feature](gui_navigation_scroll_and_help_e2e.feature) | GUI Help Link, Vertical Scrollbar, and Switch Notebook Fix | 1 | Capability 34 (34.4) — Completed | [test_gui_navigation_scroll_and_help_e2e.py](../../step_defs/e2e/test_gui_navigation_scroll_and_help_e2e.py) |
| [wizard_navigation_and_scroll.feature](wizard_navigation_and_scroll.feature) | 38.1 3-Screen Add and Sync Sources Wizard and Removal of Active Notebook Default | 1 | Capability 38 (38.1) — Implemented | [test_wizard_navigation_and_scroll.py](../../step_defs/e2e/test_wizard_navigation_and_scroll.py) |
| [gui_inputs_and_layout_parity.feature](gui_inputs_and_layout_parity.feature) | 38.2 Wrapped Multi-Select, Non-Collapsed Inputs, Scrollbars, and Centralized FilePicker | 1 | Capability 38 (38.2) — Implemented | [test_gui_inputs_and_layout_parity.py](../../step_defs/e2e/test_gui_inputs_and_layout_parity.py) |
| [gui_notebooklm_preview_and_issues.feature](gui_notebooklm_preview_and_issues.feature) | 38.3 Live NotebookLM Browser, Preview & Confirm, Merge Cleanup, and 1-Click GitHub Issue | 1 | Capability 38 (38.3) — Implemented | [test_gui_notebooklm_preview_and_issues.py](../../step_defs/e2e/test_gui_notebooklm_preview_and_issues.py) |
| [gui_staged_tree_and_all_view_polish.feature](gui_staged_tree_and_all_view_polish.feature) | Origin-Tree Preview, Unified Modal/State Polish, Step 2/All-View UX & Help | 2 | Capability 39 (39.4) — Implemented | [test_gui_staged_tree_and_all_view_polish.py](../../step_defs/e2e/test_gui_staged_tree_and_all_view_polish.py) |
| [gui_behavioral_parity_and_visual_qa.feature](gui_behavioral_parity_and_visual_qa.feature) | Click-Every-Action GUI/CLI Parity, Frozen-Binary Probe & AI Visual QA Gate | 1 | Capability 39 (39.5) — Implemented | [test_gui_cold_start_and_faults_e2e.py](../../../tests/e2e/gui/test_gui_cold_start_and_faults_e2e.py) |
| [gui_state_machine_invariants.feature](gui_state_machine_invariants.feature) | Stateful GUI Invariant Fuzzing | 1 | Hypothesis UI Invariant Gate | [test_gui_state_machine_invariants.py](../../step_defs/e2e/test_gui_state_machine_invariants.py) |
| [cap40_gui_hardening_and_e2e_parity.feature](cap40_gui_hardening_and_e2e_parity.feature) | All-View GUI Hardening, Dark Mode Contrast, Resets, and Live E2E Parity | 4 | Capability 40 (40.5) — Planned | *Planned (Stage D)* |
| [cap41_tier1_gui_journeys_and_regressions.feature](cap41_tier1_gui_journeys_and_regressions.feature) | Tier 1 GUI User Journeys and Issue Regression Backfill | 4 | Capability 41 (41.3) — Planned | *Planned (Stage D)* |
| [cap41_tier2_fuzzing_and_issue_context.feature](cap41_tier2_fuzzing_and_issue_context.feature) | Tier 2 Adapter Matrix, Stateful Fuzzing, and Journey-Aware Bug Reporting | 2 | Capability 41 (41.4) — Planned | *Planned (Stage D)* |
| [cap46_two_column_bundle_inspector.feature](cap46_two_column_bundle_inspector.feature) | Two-Column Master-Detail Bundle Inspector | 6 | Capability 46 (46.3) — Implemented | *Implemented* |
| [step2_graphical_bundle_inspector.feature](step2_graphical_bundle_inspector.feature) | Step 2 Graphical Two-Column BundleInspector Reuse | 1 | Enhancement (#73) — Implemented | [test_step2_graphical_bundle_inspector.py](../../step_defs/e2e/test_step2_graphical_bundle_inspector.py) |
| [bug_report_modal_gh_submit.feature](bug_report_modal_gh_submit.feature) | Direct gh Issue Submit & Reveal Diagnostic ZIP | 2 | Enhancement (#74) — Implemented | [test_bug_report_modal_gh_submit.py](../../step_defs/e2e/test_bug_report_modal_gh_submit.py) |
| [step3_ingestion_modes.feature](step3_ingestion_modes.feature) | Step 3 Ingestion Mode Dispatch & Tooltips | 4 | Enhancement (#75) — Implemented | [test_step3_ingestion_modes.py](../../step_defs/e2e/test_step3_ingestion_modes.py) |
| [step3_collapsible_audit_card.feature](step3_collapsible_audit_card.feature) | Collapsible Step 3 Pre-Update Metadata Audit Card | 2 | Enhancement (#76) — Implemented | [test_step3_collapsible_audit_card.py](../../step_defs/e2e/test_step3_collapsible_audit_card.py) |
| [ocr_unavailable_live_e2e.feature](ocr_unavailable_live_e2e.feature) | Live [Playwright](https://playwright.dev) Graceful Skip When OCR Engine Is Unavailable | 1 | Bugfix (#64) — Implemented | [test_ocr_unavailable_live_e2e.py](../../../tests/e2e/gui/test_ocr_unavailable_live_e2e.py) |
| [wizard_sync_and_inspector_fixes.feature](wizard_sync_and_inspector_fixes.feature) | Add & Sync Wizard Sync Threading, Inspect Button Gating & Step 3 Bundle Inspector | 4 | Bugfixes (#70, #71, #72) — Implemented | [test_wizard_sync_and_inspector_fixes.py](../../step_defs/e2e/test_wizard_sync_and_inspector_fixes.py) |

# Gherkin Features: `e2e`

End-to-end system integration, batch scale, benchmarks, [Playwright](https://playwright.dev) browser E2E, control-tree matrix, hybrid smoke, and live acceptance.

## Table of Contents

- [Traceability Diagram](#traceability-diagram)
- [Feature & Step Binding Matrix](#feature--step-binding-matrix)

## Traceability Diagram

```mermaid
flowchart LR
    Dom["e2e"]
    Dom --> F0["cross_platform_linux_parity.feature"]
    Dom --> F1["e2e_benchmarks.feature"]
    Dom --> F2["e2e_system_flow.feature"]
    Dom --> F3["gui_control_tree_e2e_matrix.feature"]
    Dom --> F4["gui_e2e_harness_preflight.feature"]
    Dom --> F5["gui_playwright_browser_e2e.feature"]
    Dom --> F6["gui_production_parity_ux.feature"]
    Dom --> F7["gui_session_determinism.feature"]
    Dom --> F8["hybrid_smoke_suite.feature"]
    Dom --> F9["live_acceptance.feature"]
    Dom --> F10["smoke_fixtures_and_package_probes.feature"]
    Dom --> F11["synthetic_batch_scale.feature"]
```

## Feature & Step Binding Matrix

| Feature File | Feature Title | Scenarios | Capability / Feature | Bound Test Module(s) |
| :--- | :--- | :---: | :--- | :--- |
| [cross_platform_linux_parity.feature](cross_platform_linux_parity.feature) | 28.3 Cross-Platform Linux Parity Suite and Multi-Viewport Sweeps | 4 | Capability 28 (28.3) | [test_cross_platform_linux_parity.py](../../step_defs/e2e/test_cross_platform_linux_parity.py), [test_gui_viewport_sweep_e2e.py](../../../tests/e2e/gui/test_gui_viewport_sweep_e2e.py) |
| [e2e_benchmarks.feature](e2e_benchmarks.feature) | NotebookLM End-to-End Performance Benchmarks and Audit Metrics | 3 | Capability 5 (5.3), Capability 5 (5.3) | [test_e2e_benchmarks.py](../../../tests/e2e/test_e2e_benchmarks.py) |
| [e2e_system_flow.feature](e2e_system_flow.feature) | NotebookLM End-to-End Integration System Flow | 4 | Core | [test_system_flow.py](../../../tests/e2e/test_system_flow.py) |
| [gui_control_tree_e2e_matrix.feature](gui_control_tree_e2e_matrix.feature) | 25.6 Unmocked [Flet](https://flet.dev) Control-Tree & Real-Backend BDD Test Matrix | 3 | Capability 25 (25.6), Capability 25 (25.6) | [test_gui_control_tree_e2e_matrix.py](../../step_defs/e2e/test_gui_control_tree_e2e_matrix.py) |
| [gui_e2e_harness_preflight.feature](gui_e2e_harness_preflight.feature) | 25.7a GUI E2E Harness Preflight Policy and Ephemeral Subprocess Lifecycle | 6 | Capability 25 (25.7a) | [test_gui_e2e_harness_preflight.py](../../step_defs/e2e/test_gui_e2e_harness_preflight.py) |
| [gui_playwright_browser_e2e.feature](gui_playwright_browser_e2e.feature) | 25.7 Playwright Rendered-UI E2E Verification Suite | 3 | Capability 25 (25.7), Capability 25 (25.7) | [test_gui_playwright_browser_e2e.py](../../../tests/e2e/gui/test_gui_playwright_browser_e2e.py) |
| [gui_production_parity_ux.feature](gui_production_parity_ux.feature) | 26.1 Production GUI Gateway Wiring, Auth Flow, Remote Dispatch & UX Parity | 6 | Capability 26 (26.1), Capability 26 (26.1) | [test_gui_production_parity_ux.py](../../step_defs/e2e/test_gui_production_parity_ux.py) |
| [gui_session_determinism.feature](gui_session_determinism.feature) | 28.2 Deterministic Flet Web Session Isolation and Wait Hardening | 2 | Capability 28 (28.2) | [test_gui_session_determinism.py](../../step_defs/e2e/test_gui_session_determinism.py) |
| [hybrid_smoke_suite.feature](hybrid_smoke_suite.feature) | 17.1 Hybrid Dual-Mode E2E Smoke Test Suite | 4 | Capability 17 (17.1), Capability 17 (17.1), Capability 19 (19.4), Capability 19 (19.4) | [test_cli_offline_smoke.py](../../../tests/e2e/smoke/test_cli_offline_smoke.py), [test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py) |
| [live_acceptance.feature](live_acceptance.feature) | Live Acceptance Test Suite | 1 | Capability 11 (11.2), Capability 11 (11.2) | [test_live_acceptance.py](../../step_defs/e2e/test_live_acceptance.py) |
| [smoke_fixtures_and_package_probes.feature](smoke_fixtures_and_package_probes.feature) | 26.2b Smoke Fixtures and Published Package Probe Verification | 3 | Capability 26 (26.2), Capability 26 (26.2) | [test_fixtures.py](../../../tests/e2e/smoke/test_fixtures.py), [test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py) |
| [synthetic_batch_scale.feature](synthetic_batch_scale.feature) | Synthetic Multi-Format Offline Batch Scale Test Suite | 2 | Capability 19 (19.1), Capability 19 (19.1) | [test_batch_scale.py](../../../tests/e2e/test_batch_scale.py) |

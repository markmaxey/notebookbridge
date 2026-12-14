# End-to-End Integration, Browser GUI & Smoke Runners (`tests/e2e/`)

Executes full-pipeline integration, synthetic scale benchmarks, [Playwright](https://playwright.dev) rendered Chromium UI tests, and dual-mode offline/live smoke probes bound to [features/e2e/](../features/e2e/README.md).

```mermaid
flowchart LR
    E2E["tests/e2e/README.md"] --> GUI["gui/README.md (@pytest.mark.gui_e2e)"]
    E2E --> Smoke["smoke/README.md (Offline & Live Probes)"]
    E2E --> Sys["test_system_flow.py, test_batch_scale.py, test_e2e_benchmarks.py"]
```

## Subdirectories

| Subdirectory | Description |
| :--- | :--- |
| [gui/README.md](gui/README.md) | Tier 2 [Playwright](https://playwright.dev) Chromium E2E tests driving rendered [Flet](https://flet.dev) & `WebDashboard` UI |
| [smoke/README.md](smoke/README.md) | Hybrid dual-mode offline CLI smoke tests and opt-in live/package probes |

## Files

| File | Bound Feature |
| :--- | :--- |
| [__init__.py](__init__.py) | Package marker |
| [test_batch_scale.py](test_batch_scale.py) | [synthetic_batch_scale.feature](../features/e2e/synthetic_batch_scale.feature) |
| [test_e2e_benchmarks.py](test_e2e_benchmarks.py) | [e2e_benchmarks.feature](../features/e2e/e2e_benchmarks.feature) |
| [test_system_flow.py](test_system_flow.py) | [e2e_system_flow.feature](../features/e2e/e2e_system_flow.feature) |

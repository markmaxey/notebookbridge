# Browser GUI E2E Runners (`tests/e2e/gui/`)

Tier 2 [Playwright](https://playwright.dev) Chromium E2E runners verifying the rendered [Flet](https://flet.dev) 6-workspace web shell and `WebDashboard` across desktop and mobile viewports.

## Files

| File | Description |
| :--- | :--- |
| [__init__.py](__init__.py) | Package marker |
| [conftest.py](conftest.py) | Ephemeral server lifecycle, Playwright page fixtures, and viewport setup |
| [flet_helpers.py](flet_helpers.py) | Shared Flutter Web semantics navigation and WebSocket-synced text input helpers |
| [test_gui_cold_start_and_faults_e2e.py](test_gui_cold_start_and_faults_e2e.py) | Cold-start, 8-boundary fault matrix, CLI parity, 1,000-item scale & 1280x720 Light/Dark QA bound to [gui_behavioral_parity_and_visual_qa.feature](../../features/e2e/gui_behavioral_parity_and_visual_qa.feature) |
| [test_gui_full_matrix_e2e.py](test_gui_full_matrix_e2e.py) | Full 5-view E2E matrix bound to [bdd_compliance_cross_platform_gui_e2e.feature](../../features/packaging_ci/bdd_compliance_cross_platform_gui_e2e.feature) |
| [test_gui_playwright_browser_e2e.py](test_gui_playwright_browser_e2e.py) | Browser E2E suite bound to [gui_playwright_browser_e2e.feature](../../features/e2e/gui_playwright_browser_e2e.feature) |
| [test_gui_viewport_sweep_e2e.py](test_gui_viewport_sweep_e2e.py) | Multi-viewport desktop/mobile sweep bound to [cross_platform_linux_parity.feature](../../features/e2e/cross_platform_linux_parity.feature) |
| [test_uc_gui_playwright_e2e.py](test_uc_gui_playwright_e2e.py) | Use-case desktop/mobile rendered E2E suite bound to [uc_settings_tools_e2e.feature](../../features/e2e/uc_settings_tools_e2e.feature) |
| [test_ocr_unavailable_live_e2e.py](test_ocr_unavailable_live_e2e.py) | Live Chromium regression for Issue #64 graceful OCR-unavailable skip bound to [ocr_unavailable_live_e2e.feature](../../features/e2e/ocr_unavailable_live_e2e.feature) |

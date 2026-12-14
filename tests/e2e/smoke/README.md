# Hybrid Dual-Mode Smoke Suite (`tests/e2e/smoke/`)

Combines offline CLI subprocess smoke runners with opt-in live [Google NotebookLM](https://notebooklm.google.com) canary and published GitHub release asset probes.

## Subdirectories

| Subdirectory | Description |
| :--- | :--- |
| [fixtures/README.md](fixtures/README.md) | Deterministic canary, bookmark, and malformed-PDF smoke fixtures |

## Files

| File | Description |
| :--- | :--- |
| [__init__.py](__init__.py) | Package marker |
| [conftest.py](conftest.py) | Isolated temp workspace and CLI runner fixtures |
| [probe_helpers.py](probe_helpers.py) | Shared offline/live probe helpers without cross-file `test_*` imports |
| [test_cli_offline_smoke.py](test_cli_offline_smoke.py) | Offline CLI smoke scenarios bound to [hybrid_smoke_suite.feature](../../features/e2e/hybrid_smoke_suite.feature) |
| [test_fixtures.py](test_fixtures.py) | Smoke fixture checks bound to [smoke_fixtures_and_package_probes.feature](../../features/e2e/smoke_fixtures_and_package_probes.feature) |
| [test_notebooklm_live_probe.py](test_notebooklm_live_probe.py) | Opt-in live canary probe bound to [hybrid_smoke_suite.feature](../../features/e2e/hybrid_smoke_suite.feature) |
| [test_published_packages_probe.py](test_published_packages_probe.py) | Release asset probe bound to [smoke_fixtures_and_package_probes.feature](../../features/e2e/smoke_fixtures_and_package_probes.feature) |

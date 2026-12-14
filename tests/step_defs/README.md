# `pytest-bdd` Step Definitions (`tests/step_defs/`)

Domain-organized [pytest-bdd](https://pytest-bdd.readthedocs.io) step-definition modules maintaining strict 1:1 parity (`test_<topic>.py` ↔ `<topic>.feature`) with [tests/features/](../features/README.md).

```mermaid
flowchart LR
    Steps["tests/step_defs/README.md"] --> Core["core_domain/README.md"]
    Steps --> Setup["setup_presets/README.md"]
    Steps --> Src["sources_discovery/README.md"]
    Steps --> Proc["processing_targets/README.md"]
    Steps --> Audio["audio_studio/README.md"]
    Steps --> Mon["monitoring_diagnostics/README.md"]
    Steps --> Sec["security_resilience/README.md"]
    Steps --> E2E["e2e/README.md"]
    Steps --> Pkg["packaging_ci/README.md"]
```

## Subdirectories

| Domain Folder | Description |
| :--- | :--- |
| [audio_studio/README.md](audio_studio/README.md) | Audio overview studio, STT fallback, passthrough, and citation lineage step defs |
| [core_domain/README.md](core_domain/README.md) | Core domain models, state, policy, CLI dispatcher, and validation step defs |
| [e2e/README.md](e2e/README.md) | Control-tree E2E matrix, harness preflight, parity UX, and live acceptance step defs |
| [monitoring_diagnostics/README.md](monitoring_diagnostics/README.md) | WebDashboard, WebSockets, metrics, tray scheduler, diagnostics, and webhook step defs |
| [packaging_ci/README.md](packaging_ci/README.md) | CI, [PyInstaller](https://pyinstaller.org), SBOM, semver, doc-governance, and PR-review-gate step defs |
| [processing_targets/README.md](processing_targets/README.md) | Parsers-to-targets, [Playwright](https://playwright.dev) gateway, pruning, compaction, and clustering step defs |
| [security_resilience/README.md](security_resilience/README.md) | Retries, checkpoints, session recovery, CVE/AST gates, and RBAC vault step defs |
| [setup_presets/README.md](setup_presets/README.md) | Wizard, HelpLinker, storage config, presets, bookmarks, and GUI shell step defs |
| [sources_discovery/README.md](sources_discovery/README.md) | Document parsers, OCR, IMAP, cloud scrapers, media playlists, and web discovery step defs |

## Files

| File | Description |
| :--- | :--- |
| [__init__.py](__init__.py) | Step-definitions package marker |

# `notebookbridge` Package

Top-level Python package for NotebookBridge with strict unidirectional dependencies from presentation/adapters down to the pure core domain.

```mermaid
flowchart TD
    CLI["cli/README.md"] --> Services["services/README.md"]
    GUI["gui/README.md"] --> Services
    GUI --> Adapters["adapters/README.md"]
    Services --> Domain["domain/README.md"]
    Adapters --> Domain
    Extractors["extractors/README.md"] --> Domain
    Presets["presets/README.md"] --> Domain
    Pkg["packaging/README.md"] --> Domain
    Utils["utils/README.md"] --> Domain
```

## Subdirectories

| Subpackage | Description |
| :--- | :--- |
| [adapters/README.md](adapters/README.md) | External I/O gateways ([Playwright](https://playwright.dev), [Tesseract](https://github.com/tesseract-ocr/tesseract), IMAP, cloud storage, atomic state, webhooks, web routers) |
| [cli/README.md](cli/README.md) | CLI entrypoint dispatcher (`notebookbridge`) and bug-report generator |
| [domain/README.md](domain/README.md) | Pure domain models, state aggregates, protocols, and exceptions (zero 3rd-party imports) |
| [extractors/README.md](extractors/README.md) | Multi-format document parsers, HTML cleaners, media transcripts, table extractors, and [Obsidian](https://obsidian.md) exporter |
| [gui/README.md](gui/README.md) | Cross-platform [Flet](https://flet.dev) 6-workspace GUI, [FastAPI](https://fastapi.tiangolo.com) `WebDashboard`, and `PipelineCoordinator` |
| [packaging/README.md](packaging/README.md) | Distribution matrix builders and transitive [SPDX](https://spdx.dev) 2.3 SBOM generator |
| [presets/README.md](presets/README.md) | Preset library, virality sharing, and RBAC encrypted team vault |
| [services/README.md](services/README.md) | Core business logic: consolidation, pruning, compaction, security gates, audio studio, and resilience |
| [utils/README.md](utils/README.md) | Diagnostics export, metadata enrichment, and packaging helpers |

## Package Files

| File | Description |
| :--- | :--- |
| [__init__.py](__init__.py) | Exposes `__version__` and CLI entrypoint `main` |
| [py.typed](py.typed) | PEP 561 typed package marker |

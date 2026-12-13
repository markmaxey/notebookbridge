# 6. Development View

The Development View documents the codebase organization, module architecture, package layout, layer isolation rules, build system configuration, and testing boundaries for the `notebooklm` package.

## 1. Package Organization & Module Dependency Graph

The package follows the `src/` layout pattern (`src/notebooklm/`) with strict unidirectional dependency flow from upper layers down to the core domain.

```mermaid
flowchart TD
    subgraph CLI ["Entrypoint Application Layer"]
        CLI_PY["notebooklm.cli<br/>(Entrypoint Dispatcher)"]
    end

    subgraph Services ["Core Services Layer (services/)"]
        CONSOLIDATION["services.consolidation<br/>(ConsolidationService)"]
        VALIDATION["services.validation<br/>(PreflightValidator)"]
        POLICY["services.policy<br/>(EthicalCrawlingPolicy)"]
        CHECKPOINT["services.checkpoint<br/>[Planned] (CheckpointService)"]
    end

    subgraph Adapters ["Infrastructure Adapters Layer (adapters/)"]
        JSON_STATE["adapters.json_state<br/>(JsonStateRepository)"]
        PLAYWRIGHT_GW["adapters.playwright_gateway<br/>[Planned] (PlaywrightGateway)"]
        SCRAPER["adapters.dynamic_scraper<br/>[Planned] (DynamicWebScraper)"]
        IMAP_GW["adapters.imap_adapter<br/>[Planned] (UniversalIMAPAdapter)"]
        OCR_ENG["adapters.ocr_engine<br/>[Planned] (OCREngine)"]
        TRAY_SCHED["adapters.tray_scheduler<br/>[Planned] (TrayScheduler)"]
        CLOUD_SYNC["adapters.cloud_sync<br/>(CloudSyncGateway)"]
    end

    subgraph Extractors ["Universal Extractors Layer [Planned] (extractors/)"]
        PARSERS["extractors.parsers<br/>[Planned] (PDF/DOCX/HTML Parsers)"]
        OBSIDIAN["extractors.obsidian<br/>[Planned] (Obsidian Vault Exporter)"]
        MEDIA["extractors.media<br/>(YouTube & Podcast Transcripts)"]
        TABLES["extractors.tables<br/>(Markdown Table Extractor)"]
    end

    subgraph GUI ["Universal Cross-Platform GUI Layer (gui/)"]
        UAPP["gui.universal_app<br/>(Flet 1.1.4 6-Workspace Shell)"]
        GSTATE["gui.state [Planned]<br/>(GuiWorkspaceState, FriendlyErrorTranslator)"]
        PCOORD["gui.pipeline [Planned]<br/>(PipelineCoordinator, Factories)"]
        WORKSPACES["gui.workspaces [Planned]<br/>(6 Workspace Builders)"]
        WEBDASH["gui.web_dashboard<br/>(FastAPI + uvicorn Live UI)"]
        WIZARD["gui.wizard & bookmark_wizard<br/>(Setup Wizard & Bookmarks)"]
        DASHBOARD["gui.dashboard<br/>(Source Inspector & Sync History)"]
        HELP_LINKER["gui.help_linker<br/>(Help Linker)"]
    end

    subgraph Utils ["Support Utilities Layer (utils/)"]
        DIAGNOSTICS["utils.diagnostics<br/>(Diagnostic Exporter)"]
        PACKAGING["utils.packaging<br/>(PyInstaller Spec Generator - No desktop_app)"]
    end

    subgraph Domain ["Pure Core Domain Layer (domain/) -- ZERO Third-Party Dependencies"]
        DOM_MODELS["domain.models<br/>(ContentHash, SourceDocument, ConsolidatedSource, Notebook)"]
        DOM_STATE["domain.state<br/>(IngestionState, StateEntry, StateRepository Protocol)"]
        DOM_EXC["domain.exceptions<br/>(DomainError, ValidationError, ConsolidationError, StateError)"]
    end

    CLI_PY --> Services
    CLI_PY --> Adapters
    CLI_PY --> Domain

    Services --> Domain
    Adapters --> Domain
    Extractors --> Domain
    GUI --> Services
    GUI --> Adapters
    Utils --> Domain

    %% Layer isolation styling
    classDef domainStyle fill:#1b4332,stroke:#2d6a4f,color:#fff,stroke-width:2px
    classDef serviceStyle fill:#1d3557,stroke:#457b9d,color:#fff,stroke-width:1px
    classDef adapterStyle fill:#3d5a80,stroke:#98c1d9,color:#fff,stroke-width:1px
    classDef plannedStyle fill:#333333,stroke:#666666,color:#aaa,stroke-dasharray: 5 5

    class DOM_MODELS,DOM_STATE,DOM_EXC domainStyle
    class CONSOLIDATION,VALIDATION,POLICY serviceStyle
    class JSON_STATE,PLAYWRIGHT_GW,SCRAPER,IMAP_GW,OCR_ENG,TRAY_SCHED,CLOUD_SYNC,PARSERS,OBSIDIAN,MEDIA,TABLES,WIZARD,DASHBOARD,HELP_LINKER,DIAGNOSTICS adapterStyle
```

---

## 2. Layer Isolation & Dependency Rules

To maintain long-term maintainability, testability, and architecture hygiene, `notebooklm` enforces strict layer dependency boundaries:

```
[Layer 3: CLI / GUI / Utils]
       │
       ▼
[Layer 2: Extractors & Adapters]
       │
       ▼
[Layer 1: Domain Services]
       │
       ▼
[Layer 0: Pure Domain Models & Protocols]
```

1. **Pure Domain Boundary (`src/notebooklm/domain/`):**
   - **Rule:** Absolute zero external third-party runtime imports (`Playwright`, `Tenacity`, `Pillow`, `Tesseract`, `CustomTkinter`, etc.) and zero imports from `services`, `adapters`, or `cli`.
   - **Allowed Imports:** Python standard library (`hashlib`, `re`, `dataclasses`, `datetime`, `typing`, `pathlib`).
   - **Purpose:** Ensures core entities, value objects, domain aggregates, and exception hierarchies remain 100% portable and isolated from framework changes.

2. **Domain Services Boundary (`src/notebooklm/services/`):**
   - **Rule:** May import from `notebooklm.domain.*`. Must not import from infrastructure adapters or desktop GUI modules.
   - **Purpose:** Pure business logic execution (consolidation word capping, preflight environment validation, ethical crawl rate limiting).

3. **Infrastructure Adapters Boundary (`src/notebooklm/adapters/`):**
   - **Rule:** Implements protocols defined in `notebooklm.domain` (e.g. `JsonStateRepository` implements `StateRepository`). Adapters isolated behind domain protocols allow easy swapping (e.g. replacing JSON file persistence with SQLite or PostgreSQL without touching domain logic).

---

## 3. Toolchain & Quality Verification Gate (`modern-python`)

The project uses modern Python tooling exclusively (`uv`, `ty`, `ruff`, `pytest-bdd`, `prek`) orchestrated via `./scripts/validate_all.sh`.

```mermaid
flowchart LR
    subgraph DeveloperWorkspace ["Developer Local Environment"]
        CODE_EDIT["Source Code Edits<br/>(src/notebookbridge/)"]
        FEATURE_EDIT["Gherkin Feature Edits<br/>(tests/features/)"]
    end

    subgraph VerificationGate ["Unified Local Validation Gate (./scripts/validate_all.sh)"]
        SYNC_DEPS["1. uv sync --all-groups"]
        RUFF_LINT["2. uv run ruff check ."]
        RUFF_FMT["3. uv run ruff format --check ."]
        TY_CHECK["4. uv run ty check"]
        PYTEST["5. uv run pytest (BDD & 80%+ cov)"]
        SECURITY_GATE["6. CISecurityGate evaluation"]
        MERMAID_VAL["7. validate-mermaid docs/architecture/*.md"]
        RELEASE_PROBE["8. Release Assets Probe (--mock)"]
        LIVE_PROBE["9. Opt-In Live Probes (if --live)"]
    end

    subgraph PreCommitHooks ["Pre-commit Security & Guardrails (prek)"]
        SECRETS["detect-secrets"]
        AUDIT["pip-audit"]
        ACTIONLINT["actionlint"]
        ZIZMOR["zizmor"]
        SHELLCHECK["shellcheck"]
    end

    DeveloperWorkspace --> VerificationGate
    VerificationGate --> PreCommitHooks
    PreCommitHooks -->|All Checks Pass| GIT_COMMIT["Git Commit & Push"]
```

---

## 4. PEP 735 Dependency Group Layout ([pyproject.toml](../../pyproject.toml))

Dependencies are segregated into PEP 735 dependency groups to ensure lightweight production builds:

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "notebooklm"
version = "1.0.0"
description = "NotebookLM Ingestion Software Factory"
readme = "README.md"
requires-python = ">=3.11"
dependencies = []  # Zero mandatory runtime external dependencies for Layer 0 core

[dependency-groups]
dev = [
    "pytest>=8.0.0",
    "pytest-bdd>=7.0.0",
    "pytest-cov>=5.0.0",
    "ruff>=0.4.0",
    "ty>=0.0.1",
]
lint = [
    "ruff>=0.4.0",
    "ty>=0.0.1",
]
test = [
    "pytest>=8.0.0",
    "pytest-bdd>=7.0.0",
    "pytest-cov>=5.0.0",
]
audit = [
    "pip-audit>=2.7.0",
    "detect-secrets>=1.5.0",
]
```

---

## 5. Global BDD & Gherkin Testing Architecture

All features across all layers follow **Behavior-Driven Development (BDD)** using Gherkin `.feature` specifications and `pytest-bdd` step implementations.

```
tests/
├── features/
│   ├── domain_models.feature        # BDD specs for ContentHash, SourceDocument, ConsolidatedSource
│   ├── consolidation.feature        # BDD specs for ConsolidationService word-capping & bundling
│   ├── preflight_validation.feature # BDD specs for PreflightValidator health & PII checks
│   ├── policy.feature               # BDD specs for EthicalCrawlingPolicy delays & user-agent
│   ├── json_state.feature           # BDD specs for JsonStateRepository atomic save & load
│   └── cli.feature                  # BDD specs for CLI subcommands dispatching
└── step_defs/
    ├── test_domain_models.py        # pytest-bdd step definitions mapping feature steps
    ├── test_consolidation.py
    ├── test_preflight_validation.py
    ├── test_policy.py
    ├── test_json_state.py
    └── test_cli.py
```

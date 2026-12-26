# 6. Development View

The Development View documents the codebase organization, module architecture, package layout, layer isolation rules, build system configuration, and testing boundaries for the [src/notebookbridge/](../../src/notebookbridge/) package.

## Table of Contents

- [1. Package Organization & Module Dependency Graph](#1-package-organization--module-dependency-graph)
- [2. Layer Isolation & Dependency Rules](#2-layer-isolation--dependency-rules)
- [3. Toolchain & Quality Verification Gate (`modern-python`)](#3-toolchain--quality-verification-gate-modern-python)
- [4. PEP 735 Dependency Groups & Optional Extras ([pyproject.toml](../../pyproject.toml))](#4-pep-735-dependency-groups--optional-extras-pyprojecttomlpyprojecttoml)
- [5. 100% Gherkin BDD Testing Architecture](#5-100-gherkin-bdd-testing-architecture)
- [6. Codebase Logical Lines of Code (LLOC) Telemetry (Cap 31.3)](#6-codebase-logical-lines-of-code-lloc-telemetry-cap-313)

## 1. Package Organization & Module Dependency Graph

The package follows the `src/` layout pattern ([src/notebookbridge/](../../src/notebookbridge/)) with strict unidirectional dependency flow from upper layers down to the core domain.

```mermaid
flowchart TD
    subgraph CLI ["Entrypoint Application Layer"]
        CLI_PY["notebookbridge.cli<br/>(13 Subcommands)"]
    end

    subgraph Services ["Core Services Layer (services/)"]
        CONSOLIDATION["services.consolidation & bundling"]
        SOURCE_LIB["services.source_library<br/>(SourceLibraryService & CAS Blobs)"]
        SYNC_LEDGER["services.sync_ledger<br/>(SyncLedgerService & Bipartite Ledger)"]
        SYNC_COORD["services.notebook_sync_coordinator<br/>(NotebookSyncCoordinator)"]
        META_AUDIT["services.metadata_audit<br/>(MetadataAuditService)"]
        AUTH_PULL["services.auth_sessions & target_pull<br/>(AuthSessionManager & TargetPullService)"]
        VALIDATION["services.validation & policy (6-Probe Health)"]
        RESILIENCE["services.resilience, checkpoint & session_recovery"]
        SECURITY["services.ci_security_gate, cve_audit & ast_security"]
        AUDIO["services.audio_studio & audio_downloader (faster-whisper & passthrough)"]
        CAP39_SVC["[Planned - Cap 39] browser_runtime, media_discovery & transcription_waterfall"]
        WATCHLIST_SVC["services.watchlist_monitor & diff_analyzer"]
    end

    subgraph Adapters ["Infrastructure Adapters Layer (adapters/)"]
        JSON_STATE["adapters.atomic_json_state, json_state & watchlist_store"]
        PLAYWRIGHT_GW["adapters.playwright_gateway (Auth, Audio, Media & summarize_changes)"]
        SCRAPER["adapters.dynamic_scraper, cloud_storage & imap_adapter"]
        OCR_ENG["adapters.ocr_engine (Tesseract + Pillow)"]
        TRAY_SCHED["adapters.tray_scheduler, os_scheduler, cloud_sync & webhook_relay"]
    end

    subgraph Extractors ["Universal Extractors Layer (extractors/)"]
        PARSERS["extractors.parsers, tables & html_cleaner"]
        OBSIDIAN["extractors.obsidian & boilerplate_filter"]
        MEDIA["extractors.media & recursive_url_crawler"]
    end

    subgraph GUI ["Universal Cross-Platform GUI Layer (gui/)"]
        UAPP["gui.universal_app (5-Destination NavRail/NavBar)"]
        THEME_MOD["gui.theme<br/>(Material 3 SemanticPalette & Themes)"]
        GCFG["gui.config (AppConfigStore config.json v2 & platformdirs)"]
        GVIEWS["gui.views (Add & Sync Wizard, Compact, Merge, Settings & Tools)"]
        SOURCE_LIB_VIEW["gui.views.source_library<br/>(SourceLibraryView)"]
        GSTATE["gui.state (GuiWorkspaceState, 5 Destinations & Session State)"]
        TARGETS["gui.targets (ObsidianTargetProvider, build_target_provider)"]
        PCOORD["gui.pipeline (PipelineCoordinator Thread-Safe DTO Marshaling)"]
        WEBDASH["gui.web_dashboard (POST /api/v1/jobs/ingest)"]
        HELP_LINKER["gui.help_linker (Multi-Doc Help Linker & Local HTML Viewer)"]
        CAP46_GUI["[Planned - Cap 46] MixedBrowserDialog, Library Mode Switcher & Shared BundleInspector"]
    end

    subgraph PackagingPresets ["Packaging & Presets (packaging/ & presets/)"]
        SBOM["packaging.sbom (uv.lock Transitive SPDXSBOMGenerator)"]
        DIST["packaging.distribution & utils.packaging"]
        PRESETS["presets.library<br/>(encrypted_vault & virality retired in Cap 34)"]
    end

    subgraph Testing ["Deterministic Test Corpus (tests/)"]
        CORPUS_BUILDERS["tests.fixtures.corpus.builders<br/>(Synthetic PDF, OCR, DOCX, XLSX, WAV)"]
    end

    subgraph Domain ["Pure Core Domain Layer (domain/) -- ZERO Third-Party Dependencies"]
        DOM_MODELS["domain.models, audio_studio & citation_lineage"]
        DOM_STATE["domain.state & target"]
        DOM_PROTO["domain.protocols (NotebookLMGateway, AudioDownloadGatewayProtocol, SummarizationGatewayProtocol)"]
        DOM_EXC["domain.exceptions"]
    end

    CLI_PY --> Services
    CLI_PY --> Adapters
    CLI_PY --> GUI
    Services --> Domain
    Adapters --> Domain
    Extractors --> Domain
    GUI --> THEME_MOD
    GUI --> Services
    GUI --> Adapters
    GUI --> TARGETS
    TARGETS --> Domain
    PackagingPresets --> Domain
    Testing -.-> Services
```

---

## 2. Layer Isolation & Dependency Rules

To maintain long-term maintainability, testability, and architecture hygiene, [src/notebookbridge/](../../src/notebookbridge/) enforces strict layer dependency boundaries:

1. **Pure Domain Boundary ([src/notebookbridge/domain/](../../src/notebookbridge/domain/)):**
   - **Rule:** Absolute zero external third-party runtime imports (`Playwright`, `Tenacity`, `Pillow`, `Tesseract`, `Flet`, `FastAPI`, etc.) and zero imports from `services`, `adapters`, `gui`, or `cli`.
   - **Allowed Imports:** Python standard library (`hashlib`, `re`, `dataclasses`, `datetime`, `typing`, `pathlib`).
2. **Domain Services Boundary ([src/notebookbridge/services/](../../src/notebookbridge/services/)):**
   - **Rule:** May import from `notebookbridge.domain.*`. Must not import from desktop GUI modules.
3. **Infrastructure Adapters & GUI Target Boundary ([src/notebookbridge/adapters/](../../src/notebookbridge/adapters/), [src/notebookbridge/gui/targets.py](../../src/notebookbridge/gui/targets.py)):**
   - **Rule:** Implements protocols defined in `notebookbridge.domain` (e.g. `AtomicJsonStateRepository` implements `StateRepository`; `PlaywrightNotebookLMGateway` implements `NotebookLMGateway` and `AudioDownloadGatewayProtocol`; `ObsidianTargetProvider` implements `TargetProvider`). Decoupling [src/notebookbridge/gui/targets.py](../../src/notebookbridge/gui/targets.py) keeps [web_dashboard.py](../../src/notebookbridge/gui/web_dashboard.py) free of circular imports with [pipeline.py](../../src/notebookbridge/gui/pipeline.py).

---

## 3. Toolchain & Quality Verification Gate (`modern-python`)

The project uses modern Python tooling exclusively (`uv`, `ty`, `ruff`, `pytest-bdd`, `bandit`, `pip-audit`, `prek`) orchestrated via [scripts/validate_all.sh](../../scripts/validate_all.sh), [.github/workflows/ci.yml](../../.github/workflows/ci.yml) (`required ubuntu-latest + windows-latest`, on-demand `macos-latest`), [.github/workflows/ci_macos_nightly.yml](../../.github/workflows/ci_macos_nightly.yml) (`07:00 UTC` Apple Silicon `macos-latest` + Intel `macos-15-intel` without `continue-on-error`), and [.github/workflows/release.yml](../../.github/workflows/release.yml) (`arm64` + `x86_64` macOS binaries).

```mermaid
flowchart LR
    subgraph DeveloperWorkspace ["Developer Local Environment"]
        CODE_EDIT["Source Code Edits<br/>(src/notebookbridge/)"]
        FEATURE_EDIT["Gherkin Feature Edits<br/>(tests/features/<domain>/*.feature)"]
    end

    subgraph VerificationGate ["Unified Local Validation Gate (scripts/validate_all.sh)"]
        SYNC_DEPS["1. uv sync --all-groups & sync_version.py (SemVer 2.0.0)"]
        DOCS_INT["1.6. verify_docs_integrity.py<br/>(READMEs, TOCs, 3rd-Party, Traceability, Mermaid)"]
        RUFF_LINT["2. uv run ruff check . & ruff format --check ."]
        TY_CHECK["3. uv run ty check"]
        PYTEST["4. uv run pytest (Gherkin BDD + >=80% cov)"]
        UX_AST["[Planned - Cap 39] audit_ux_patterns.py<br/>(AST UX, Modal & Lazy-Import Gate)"]
        SECURITY_GATE["5. CISecurityGate.run_project_security_scan"]
        MERMAID_VAL["6. validate-mermaid docs/architecture/*.md"]
        RELEASE_PROBE["7. Release Assets Probe (--mock / --live)"]
    end

    subgraph CIMatrix ["GitHub Actions Multi-OS CI & Nightly MacBook Pro Matrix"]
        OS_MATRIX["Required: ubuntu-latest / windows-latest<br/>On-Demand: macos-latest"]
        MAC_NIGHTLY["Nightly 07:00 UTC (ci_macos_nightly.yml)<br/>macos-latest arm64 + macos-15-intel x86_64"]
        PYINST_SMOKE["PyInstaller binary --help startup smoke"]
    end

    DeveloperWorkspace --> VerificationGate
    VerificationGate --> CIMatrix
```

---

## 4. PEP 735 Dependency Groups & Optional Extras ([pyproject.toml](../../pyproject.toml))

Dependencies are managed exclusively via `uv` (`uv add`, `uv sync --all-groups`, [uv.lock](../../uv.lock)):

- **`[build-system]`:** `uv_build`
- **`[project].dependencies`:** `beautifulsoup4`, `cryptography`, `fastapi`, `flet`, `flet-desktop` *(Cap 32.1)*, `flet-web`, `httpx`, `openpyxl`, `pdfplumber`, `pillow`, `platformdirs>=4.3.0` *(Cap 34.2)*, `playwright`, `pyinstaller`, `pysocks`, `pytesseract`, `python-docx`, `python-pptx`, `pyyaml`, `tenacity`, `trafilatura`, `uvicorn`, `websockets`
- **`[project.optional-dependencies]`:** `stt = ["faster-whisper>=1.1.0"]` (lazy-imported via `importlib.import_module("faster_whisper")`)
- **`[dependency-groups]`:** `dev` (`lint` + `test` + `audit`), `lint` (`ruff`, `ty`), `test` (`httpx2`, `pytest`, `pytest-bdd`, `pytest-cov`), `audit` (`bandit`, `pip-audit`)

---

## 5. 100% Gherkin BDD Testing Architecture

Per [AGENTS.md](../../AGENTS.md) and [ADR 0015](../adr/0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md), 100% of test suites use Behavior-Driven Development (`tests/features/<domain>/*.feature` + `pytest-bdd` `@scenario` step definitions in [tests/step_defs/](../../tests/step_defs/) and [tests/e2e/](../../tests/e2e/)). Capability 26 Feature 26.2 migrated all remaining 53 plain `def test_*` functions across 23 files and enforces zero non-`@scenario` `test_*` functions via the AST compliance gate in [tests/step_defs/packaging_ci/test_bdd_compliance_cross_platform_gui_e2e.py](../../tests/step_defs/packaging_ci/test_bdd_compliance_cross_platform_gui_e2e.py).

**Capability 29:** All `.feature` files and step-definition modules are organized into 9 canonical domain subfolders (`core_domain`, `setup_presets`, `sources_discovery`, `processing_targets`, `audio_studio`, `monitoring_diagnostics`, `security_resilience`, `e2e`, `packaging_ci`) with strict 1:1 `test_<topic>.py` parity and offline drift verification in `scripts/verify_docs_integrity.py`.

---

## 6. Codebase Logical Lines of Code (LLOC) Telemetry (Cap 31.3)

To monitor codebase size independently of whitespace, comments, docstrings, and formatting style, [scripts/measure_lloc.py](../../scripts/measure_lloc.py) uses Python's standard `tokenize` module (`NEWLINE` statement tokens) to track LLOC separately across production source, test suites, and automation scripts. It integrates into [scripts/validate_all.sh](../../scripts/validate_all.sh) (informational mode) and refreshes the table below at every capability milestone:

| Scope | Path | Logical Lines of Code (LLOC) | Notes |
| :--- | :--- | :---: | :--- |
| **Production Source** | [src/notebookbridge/](../../src/notebookbridge/) | 26,490 | Excludes blank lines, comments, formatting, and docstrings |
| **Test Suites** | [tests/](../../tests/) | 60,532 | BDD step definitions, fixtures, and E2E suites |
| **Automation Scripts** | [scripts/](../../scripts/) | 2,430 | Build, docs integrity, and CI helper utilities |

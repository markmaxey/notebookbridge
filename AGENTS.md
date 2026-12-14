## Agent skills

### Issue tracker

Issues and specs are tracked locally as markdown files under `.scratch/`. See [docs/agents/issue-tracker.md](docs/agents/issue-tracker.md).

### Triage labels

Triage uses the canonical label vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See [docs/agents/triage-labels.md](docs/agents/triage-labels.md).

### Domain docs

Single-context repository layout ([GLOSSARY.md](GLOSSARY.md) and [docs/adr/](docs/adr/)). See [docs/agents/domain.md](docs/agents/domain.md).

## Python Standards & Toolchain (`modern-python`)

Always load and follow the `modern-python` skill ([~/.config/opencode/skills/modern-python/SKILL.md](~/.config/opencode/skills/modern-python/SKILL.md)) for all Python scaffolding, dependency management, code edits, and reviews.

### Mandatory Toolchain Rules
- **Package & Execution:** Use `uv` exclusively (`uv add`, `uv remove`, `uv sync`, `uv run`). Never run bare `python`, `pip`, `pipx`, `poetry`, or `virtualenv`.
- **Project Structure:** Maintain a [src/](src/) package layout, Python 3.11+ syntax (`pathlib`, built-in generics like `list[str]`), and PEP 735 dependency groups in [pyproject.toml](pyproject.toml).
- **Security & CI:** Include `prek` pre-commit hooks (`detect-secrets`, `pip-audit`, `ruff`, `ty`, `actionlint`, `zizmor`, `shellcheck`) on all new repositories and workflows.
- **Pre-Commit Validation Gate:** Run `./scripts/validate_all.sh` prior to committing any change to execute the complete local build, lint, type-check, test, security gate, and documentation verification suite.
- **Global BDD & Gherkin Standard:** ALL test suites across all stages, phases, layers, and tasks MUST be written using Behavior-Driven Development (BDD) with executable Gherkin `.feature` files ([tests/features/*.feature](tests/features/*.feature)) and `pytest-bdd` step definitions ([tests/step_defs/test_*.py](tests/step_defs/test_*.py)). Standard unstructured tests without Gherkin features are strictly prohibited.

### Workflow Integration (EGM + Superpowers)
1. **EGM Design & Goldfish Review:** Architectural plans must define [pyproject.toml](pyproject.toml) dependency groups and [src/](src/) module boundaries. Zero-context Goldfish reviewers must reject plans proposing `requirements.txt`, `setup.py`, or untyped interfaces.
2. **Superpowers Implementation Subagents:** Every TDD task (`writing-plans` / `subagent-driven-development`) must pass this verification gate before completion:
   - `uv run pytest`
   - `uv run ty check`
   - `uv run ruff check . && uv run ruff format --check .`
3. **Superpowers Code Quality Reviewer:** Load `modern-python` during the Stage 2 quality review to reject legacy Python idioms or unpinned dependencies.

## Architecture Documentation (`smart-docs`)

Always load and follow the `smart-docs` skill ([~/.config/opencode/skills/smart-docs/SKILL.md](~/.config/opencode/skills/smart-docs/SKILL.md)) for architectural documentation and C4 model diagrams.

### Workflow Integration (EGM + Superpowers)
1. **Post-EGM Handoff:** Once an EGM technical design spec passes Zero-Context Goldfish review, invoke `smart-docs` to generate structured architecture docs and C4 Mermaid diagrams under [docs/architecture/](docs/architecture/) before starting Superpowers `writing-plans`.
2. **Post-Milestone Sync:** Whenever a Superpowers milestone modifies [src/notebookbridge/](src/notebookbridge/) module boundaries, public interfaces, or data pipelines, run `smart-docs` to refresh [docs/architecture/](docs/architecture/) before closing the milestone.

## WSJF ADR & Gherkin Verification Standard

All WSJF feature prioritization ADRs ([docs/adr/](docs/adr/)) must follow the **Two-Tier WSJF & Gherkin Verification Schema**:
- **Compact WSJF Table**: Columns `| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |`
- **Gherkin Traceability Matrix**: A dedicated subsection (`#### Gherkin Traceability Matrix`) directly following each Capability table, listing every feature's `Feature:` title, file path(s), and bulleted list of `Scenario:` titles.
- **Lean Active WSJF ADR**: Keep `docs/adr/0009-wsjf-feature-prioritization-matrix.md` under 100 lines by archiving completed Capabilities into `docs/archive/wsjf/completed-capabilities.md` whenever a Capability finishes.
- **Forbidden Archive Scans**: Subagents are strictly forbidden from loading files in `docs/archive/` unless explicitly instructed to perform historical audits.
- **Post-Completion Archiving**: Upon feature completion, completed specs (`docs/superpowers/specs/`) and plans (`docs/superpowers/plans/`) are moved to `docs/archive/specs/` and `docs/archive/plans/`.

## Repository Identity, Versioning & Documentation Link Integrity Standard

- **Document-Relative GitHub File Hyperlink Rule**: EVERY reference to ANY REAL existing file or directory within a repository across ALL Markdown documentation ([README.md](README.md), [AGENTS.md](AGENTS.md), [GLOSSARY.md](GLOSSARY.md), ADRs, architecture diagrams, Superpowers plans, specs, guides) MUST be formatted as a valid Markdown hyperlink `[label](relative/path/to/file)` pointing directly to the exact target path relative to the host document's directory location (e.g., from [docs/adr/0009-wsjf-feature-prioritization-matrix.md](docs/adr/0009-wsjf-feature-prioritization-matrix.md), link to `tests/features/03_consolidation.feature` as `[tests/features/03_consolidation.feature](../../tests/features/03_consolidation.feature)`).
- **Prohibition on Runtime & Build Artifact Hyperlinks**: References to runtime state files, ephemeral config outputs, build artifacts, or non-existent/virtual files (such as `state.json`, `config.json`, `robots.txt`, `diagnostics.zip`, executables, installers, or `requirements.txt`) MUST NOT be hyperlinked and MUST be formatted as plain back-ticked code spans (e.g., `state.json`).
- **Version Synchronization & Automatic Release Gate**: Whenever a Capability or major Feature milestone completes and package version is updated in [pyproject.toml](pyproject.toml) and `__version__` in [src/notebookbridge/__init__.py](src/notebookbridge/__init__.py):
  - Perform a global search (`grep`) across all workspace files to comprehensively update all version references across [README.md](README.md) (badges, headings, download links, code snippets), [docs/ACCEPTANCE_TESTING.md](docs/ACCEPTANCE_TESTING.md), packaging specs (`packaging/notebookbridge-rpm.spec`), build and verification scripts ([scripts/build_packages.sh](scripts/build_packages.sh), [scripts/verify_published_packages.py](scripts/verify_published_packages.py)), and test assertions ([tests/step_defs/test_82a_packaging_ci_version_bdd.py](tests/step_defs/test_82a_packaging_ci_version_bdd.py)).
  - Execute `uv sync --all-groups` so that [uv.lock](uv.lock) is updated and staged alongside [pyproject.toml](pyproject.toml).
  - Create an annotated semantic release tag (`git tag -a vX.Y.Z -m "release: vX.Y.Z release"`) and push trunk with tags (`git push origin HEAD --follow-tags`) to ensure GitHub Actions release workflow ([.github/workflows/release.yml](.github/workflows/release.yml)) triggers and publishes release assets (.deb, .rpm, .whl, binaries, SBOM).
- **Brand & Title Alignment**: The title in [README.md](README.md) MUST match the active repository brand (e.g., `# NotebookBridge: Universal Knowledge Ingestion Software Factory`) established by ADRs, explicitly documenting multi-target platform capabilities (Google NotebookLM, AnythingLLM, Local RAG, custom backends).
- **CI Workflow & Badge Link Integrity**: [.github/workflows/ci.yml](.github/workflows/ci.yml) MUST exist and execute mandatory quality gates (`uv sync --all-groups`, `pytest`, `ty check`, `ruff check`). All status badges in [README.md](README.md) MUST resolve to valid workflow paths and current GitHub repository remote slugs (`markmaxey/notebookbridge`).
- **Package Import Namespace**: Primary package code lives under [src/notebookbridge/](src/notebookbridge/) matching [pyproject.toml](pyproject.toml) `name = "notebookbridge"` and CLI entrypoints `notebookbridge` / `notebookbridge-gui`. The legacy `notebooklm` package namespace is retired (`_Avoid_: src/notebooklm/`).

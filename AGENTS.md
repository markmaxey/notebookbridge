## Table of Contents

- [Agent skills](#agent-skills)
  - [Issue tracker](#issue-tracker)
  - [Triage labels](#triage-labels)
  - [Domain docs](#domain-docs)
  - [GUI & UX Skills](#gui--ux-skills)
- [Python Standards & Toolchain (`modern-python`)](#python-standards--toolchain-modern-python)
  - [Mandatory Toolchain Rules](#mandatory-toolchain-rules)
  - [CI Parity, Determinism & Cross-OS Rules (`ci-verify-and-repair`)](#ci-parity-determinism--cross-os-rules-ci-verify-and-repair)
  - [Workflow Integration (EGM + Superpowers)](#workflow-integration-egm--superpowers)
- [Git Hygiene, Context Handoffs & Execution Modes](#git-hygiene-context-handoffs--execution-modes)
- [Architecture Documentation (`smart-docs`)](#architecture-documentation-smart-docs)
  - [Architecture Workflow Integration](#architecture-workflow-integration)
- [WSJF ADR & Gherkin Verification Standard](#wsjf-adr--gherkin-verification-standard)
  - [Canonical Test Domain Taxonomy](#canonical-test-domain-taxonomy)
- [Documentation Navigation & Integrity Standards (ADR 0015)](#documentation-navigation--integrity-standards-adr-0015)
  - [Folder README Hierarchy](#folder-readme-hierarchy)
  - [Table of Contents Standard](#table-of-contents-standard)
  - [Third-Party Product Link Integrity](#third-party-product-link-integrity)
- [Stage C Pre-Implementation Docs-Only GitHub PR Review Gate](#stage-c-pre-implementation-docs-only-github-pr-review-gate)
- [Repository Identity, Versioning & Documentation Link Integrity Standard](#repository-identity-versioning--documentation-link-integrity-standard)

## Agent skills

### Issue tracker

External bugs and feature intake are tracked canonically in GitHub Issues (`markmaxey/notebookbridge`) via `github-pr-issue-loop` (`~/.config/opencode/skills/github-pr-issue-loop/SKILL.md`), with internal agent sub-tickets and handoffs under `.scratch/`. See [docs/agents/issue-tracker.md](docs/agents/issue-tracker.md).

### Triage labels

Triage uses the canonical GitHub label vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `awaiting-verification`, `wontfix`, `bug`, `enhancement`, `duplicate`). See [docs/agents/triage-labels.md](docs/agents/triage-labels.md).

### Domain docs

Single-context repository layout ([GLOSSARY.md](GLOSSARY.md) and [docs/adr/](docs/adr/)). See [docs/agents/domain.md](docs/agents/domain.md).

### GUI & UX Skills

For all desktop/web [Flet](https://flet.dev) GUI design, copy, implementation, testing, and review under [src/notebookbridge/gui/](src/notebookbridge/gui/) and [tests/e2e/gui/](tests/e2e/gui/), load the project-local `flet-desktop-ui` skill ([.opencode/skills/flet-desktop-ui/SKILL.md](.opencode/skills/flet-desktop-ui/SKILL.md)) alongside the global UX/UI and browser-testing skills (`ux-heuristics`, `refactoring-ui`, `ui-ux-pro-max`, `ux-writing`, `imperative-to-declarative-flet`, `playwright-best-practices`, and `webapp-testing` under `~/.agents/skills/`).

## Python Standards & Toolchain (`modern-python`)

Always load and follow the `modern-python` skill (`~/.config/opencode/skills/modern-python/SKILL.md`) for all Python scaffolding, dependency management, code edits, and reviews.

### Mandatory Toolchain Rules
- **Package & Execution:** Use `uv` exclusively (`uv add`, `uv remove`, `uv sync`, `uv run`). Never run bare `python`, `pip`, `pipx`, `poetry`, or `virtualenv`.
- **Project Structure:** Maintain a [src/](src/) package layout, Python 3.11+ syntax (`pathlib`, built-in generics like `list[str]`), and PEP 735 dependency groups in [pyproject.toml](pyproject.toml).
- **Security & CI:** Include `prek` pre-commit hooks (`detect-secrets`, `pip-audit`, `ruff`, `ty`, `actionlint`, `zizmor`, `shellcheck`) on all new repositories and workflows.
- **Pre-Commit Validation Gate:** Run [scripts/validate_all.sh](scripts/validate_all.sh) (`./scripts/validate_all.sh`) prior to committing any change to execute the complete local build, lint, type-check, test, security gate, and documentation verification suite.
- **Global BDD & Gherkin Standard:** ALL test suites across all stages, phases, layers, and tasks MUST be written using Behavior-Driven Development (BDD) with executable Gherkin `.feature` files ([tests/features/<domain>/<topic>.feature](tests/features/)) and `pytest-bdd` step definitions ([tests/step_defs/<domain>/test_<topic>.py](tests/step_defs/)). Standard unstructured tests without Gherkin features are strictly prohibited.

### CI Parity, Determinism & Cross-OS Rules (`ci-verify-and-repair`)
Always load and follow `ci-verify-and-repair` (`~/.config/opencode/skills/ci-verify-and-repair/SKILL.md`) when pushing branches/tags, watching [GitHub Actions](https://github.com/features/actions), or debugging CI failures.
- **Deterministic Test Verification:** Whenever creating or modifying tests under [tests/](tests/), run `uv run pytest -p randomly --count=5 <touched_tests>` before committing/pushing. Replace fixed `time.sleep(...)` or `wait_for_timeout(...)` calls with condition-based waiting.
- **Local CI-Failure Recreation (Red -> Green):** Before pushing any CI fix on a `fix/<slug>` branch, recreate the exact failing command from [`.github/workflows/ci.yml`](.github/workflows/ci.yml) locally (`uv run pytest -v --tb=short ...`, `-m gui_e2e`, `uv run ty check src`, or `uv run pyinstaller packaging/notebookbridge.spec --noconfirm --clean` + `./dist/notebookbridge --help` for [packaging/notebookbridge.spec](packaging/notebookbridge.spec)), verify it fails Red then passes Green (including 5x repeat), and capture verbose logs under `/tmp/opencode-$USER/*.log` (when `/tmp/opencode` is not writable).
- **Cross-OS & [Playwright](https://playwright.dev) E2E Guardrails (`tests/e2e/gui/`):** Load `playwright-best-practices` and `webapp-testing`. For [tests/e2e/gui/](tests/e2e/gui/) and filesystem/process tests, use `Path.resolve()` with OS-agnostic path regex assertions, viewport-safe real Playwright interactions (`scroll_into_view_if_needed()`, real clicks and keyboard typing with value persistence checks—never `el.evaluate("el => el.click()")` bypasses or canvas-only `scrollWidth` checks), non-zero bounding-box checks, visual screenshot inspection at desktop (`1280x800`) and mobile viewports, and cross-platform temp-file replacement patterns.
- **Local-vs-CI OS Parity Disclosure:** Before pushing changes touching [tests/e2e/gui/](tests/e2e/gui/), filesystem locking/symlinks, subprocess launching, or [packaging/](packaging/), explicitly report what passed locally (Linux) versus what relies on `windows-latest` / `macos-latest` runners. If a failure is strictly locked to an unavailable OS runner, run local simulations first and ask permission via Evidence-or-Escalate before pushing.
- **Required vs. Best-Effort CI Matrix Policy:** In [`.github/workflows/ci.yml`](.github/workflows/ci.yml) and [`.github/workflows/release.yml`](.github/workflows/release.yml), `ubuntu-latest` and `windows-latest` are required blocking gates; `macos-latest` runs in a decoupled, non-blocking/on-demand job (`macos-ci` / `build-macos-executable`) so GitHub macOS `arm64` runner capacity shortages (`steps: 0` cancellations) never block branch validation, `package-smoke`, or releases.

### Workflow Integration (EGM + Superpowers)
1. **Stage A GUI/UX Intake (`use-case-modeling` / `grill-with-docs`):** Pair Cockburn use cases and decision grilling with `ux-heuristics` and `ux-writing` to validate navigation clarity, cognitive load, just-in-time (JIT) prompts, empty/error states, and terminology.
2. **Stage C EGM Design & Goldfish Review (`egm-brainstorm` / `egm-draft` / `egm-review`):** Architectural plans must define [pyproject.toml](pyproject.toml) dependency groups and [src/](src/) module boundaries. Zero-context Goldfish reviewers must reject plans proposing `requirements.txt`, `setup.py`, or untyped interfaces. When specifying GUI architecture or views, apply `ui-ux-pro-max` (Material Design / Flutter / accessibility checklists), `refactoring-ui`, `ux-writing`, `imperative-to-declarative-flet` (where component state patterns apply), and `flet-desktop-ui` ([.opencode/skills/flet-desktop-ui/SKILL.md](.opencode/skills/flet-desktop-ui/SKILL.md)).
3. **Post-Approval Transition & Unimplemented Capabilities:** Immediately after EGM review + `smart-docs`, transition into Superpowers (`writing-plans`) without prompting the user to manually start a new session, checking [docs/adr/0009-wsjf-feature-prioritization-matrix.md](docs/adr/0009-wsjf-feature-prioritization-matrix.md) for unimplemented Capabilities to offer/confirm, and including a **Parallel Execution & Isolation Matrix** in the plan.
4. **Stage D Superpowers Implementation Subagents (`writing-plans` / `subagent-driven-development`):** Every TDD task must pass this verification gate before completion (plus strict **100% Gherkin BDD AST compliance** — zero standalone `def test_*` functions without `@scenario` — and ASCII-only CLI/script stdout for Windows `cp1252` parity):
   - `uv run pytest`
   - `uv run ty check`
   - `uv run ruff check . && uv run ruff format --check .`
   GUI User Stories must additionally load `flet-desktop-ui`, `ux-heuristics`, `refactoring-ui`, `ux-writing`, `playwright-best-practices`, and `webapp-testing` to enforce passive view boundaries, async/thread safety, scroll/progress invariants, Playwright semantics, real typing/bounding-box E2E checks, and visual screenshot audits. Subagents run on `agents.general.model` (`Flash`) without `model` overrides (escalate to `google/gemini-pro-latest` only after `>= 2–3` full fix-and-retest cycles fail on the same root cause); coordinators delegate fixes to fresh scoped subagents instead of editing `src/`/`tests/` directly.
5. **Stage D Code Quality Reviewer (`code-review`):** Load `modern-python` during Stage 2 quality reviews to reject legacy Python idioms or unpinned dependencies, and load `flet-desktop-ui`, `ux-heuristics`, `refactoring-ui`, `ux-writing`, `playwright-best-practices`, and `webapp-testing` for any GUI changes.

## Git Hygiene, Context Handoffs & Execution Modes

Follow `~/.config/opencode/docs/git-hygiene-and-release.md`, `~/.config/opencode/docs/session-handoff-and-modes.md`, and `~/.config/opencode/docs/github-pr-issue-workflow.md`:
- **Startup & Pre-Handoff Audit:** Automatically check `git status --short --branch`, `git worktree list`, `master` vs `origin/master`, uncommitted/unpushed branch changes, missing `feat/*` / `vX.Y.Z` tags, and open GitHub PR review threads/comments or `needs-triage` / `awaiting-verification` issues. Fast-forward clean `master` and prune clean already-merged worktrees automatically; ask before touching prior-session dirty state, merging to `master`, or cutting `vX.Y.Z` releases.
- **Post-PR-Merge Release Prompt (Mandatory):** Whenever any PR is merged into `master`, explicitly ask the user whether to bump the package version and cut a new `vX.Y.Z` release before closing out or moving on.
- **PR Comments & GitHub Issues (`github-pr-issue-loop`):** Load `~/.config/opencode/skills/github-pr-issue-loop/SKILL.md` whenever processing PR feedback or GitHub issues. Enforce the two-tier trust gate, `<!-- opencode-agent-reply -->` idempotency marker, BDD reproducing test first (`tests/features/<domain>/<topic>.feature` + `tests/step_defs/<domain>/test_<topic>.py`, or explicit issue **Testability Explanation** if OS-locked), `Refs #N` PR linking + `awaiting-verification` handoff, and in-thread replies resolving only verified fixed PR threads.
- **Commit -> Rebase -> Final Test -> Push:** On working branches (`feat/*`, `fix/*`, `docs/*`), commit completed work, run `git fetch origin && git rebase origin/master` (preserving both branches' functionality and tests), run [scripts/validate_all.sh](scripts/validate_all.sh) *after* rebasing, and push (`--force-with-lease` on rebased working branches only; never force-push `master`).
- **Kickoff Choices & Context Telemetry:** Before executing broken-down work, offer **Interactive** vs. **Overnight / Unattended** mode and **New Top-Level Session (default)** vs. safe post-phase **Self-Compaction**. At natural workflow breaks, query `opencode api get "/api/experimental/session/${OPENCODE_SESSION_ID}/context/usage"` (threshold `~150k` tokens or non-trivial prior phase) and hand off via `.scratch/handoff-<slug>.md` (printing Title, Session ID, Handoff Path, and `opencode -s <id>`).

## Architecture Documentation (`smart-docs`)

Always load and follow the `smart-docs` skill (`~/.config/opencode/skills/smart-docs/SKILL.md`) for architectural documentation and C4 model diagrams.

### Architecture Workflow Integration
1. **Post-EGM Handoff:** Once an EGM technical design spec passes Zero-Context Goldfish review, invoke `smart-docs` to generate structured architecture docs and C4 [Mermaid](https://mermaid.js.org) diagrams under [docs/architecture/](docs/architecture/) before starting Superpowers `writing-plans`.
2. **Post-Milestone Sync:** Whenever a Superpowers milestone modifies [src/notebookbridge/](src/notebookbridge/) module boundaries, public interfaces, or data pipelines, run `smart-docs` to refresh [docs/architecture/](docs/architecture/) before closing the milestone.

## WSJF ADR & Gherkin Verification Standard

All WSJF feature prioritization ADRs ([docs/adr/](docs/adr/)) must follow the **Two-Tier WSJF & Gherkin Verification Schema**:
- **Compact WSJF Table**: Columns `| Rank | Feature | Feature AC | Gherkin Feature File(s) | CoD | Job Size | WSJF | Status |`
- **Gherkin Traceability Matrix**: A dedicated subsection (`#### Gherkin Traceability Matrix`) directly following each Capability table, listing every feature's `Feature:` title, file path(s), and bulleted list of `Scenario:` titles.
- **Lean Active WSJF ADR**: Keep [docs/adr/0009-wsjf-feature-prioritization-matrix.md](docs/adr/0009-wsjf-feature-prioritization-matrix.md) under 100 lines by archiving completed Capabilities into [docs/archive/wsjf/completed-capabilities.md](docs/archive/wsjf/completed-capabilities.md) whenever a Capability finishes.
- **Forbidden Archive Scans**: Subagents are strictly forbidden from loading files in `docs/archive/` unless explicitly instructed to perform historical audits.
- **Post-Completion Archiving**: Upon feature completion, completed specs (`docs/superpowers/specs/`) and plans (`docs/superpowers/plans/`) are moved to `docs/archive/specs/` and `docs/archive/plans/`.

### Canonical Test Domain Taxonomy
All Gherkin feature files ([tests/features/<domain>/<topic>.feature](tests/features/)) and step definitions ([tests/step_defs/<domain>/test_<topic>.py](tests/step_defs/)) are organized strictly across 9 canonical domains matching [docs/adr/0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md](docs/adr/0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md):
1. `core_domain/`: Foundational domain models, state management, policies, and CLI dispatcher.
2. `setup_presets/`: Preset vault, GUI storage configuration, and setup wizards.
3. `sources_discovery/`: Adapters, scrapers, crawlers, OCR, and discovery checklists.
4. `processing_targets/`: Gateways, optimizers, compactors, deduplication, and export targets.
5. `audio_studio/`: Audio downloads, speech-to-text fallback, and audio studio workflows.
6. `monitoring_diagnostics/`: Dashboards, metrics, log streaming, and diagnostic bundles.
7. `security_resilience/`: Rate limiting, secret management, circuit breakers, and fault tolerance.
8. `e2e/`: End-to-end integration workflows and live GUI execution suites.
9. `packaging_ci/`: Packaging specifications, release integrity, container builds, and CI verification gates.

## Documentation Navigation & Integrity Standards (ADR 0015)

Repository documentation adheres to the navigational hierarchy and integrity rules established in [docs/adr/0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md](docs/adr/0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md):

### Folder README Hierarchy
Every tracked functional directory (`docs/`, `src/`, `tests/`, `scripts/`, `packaging/`, `.github/`, and their subdirectories) MUST contain a `README.md` that explains the directory's purpose, indexes its files, and hyperlinks every immediate child folder `README.md`.

### Table of Contents Standard
Every active Markdown document outside `docs/archive/` that has `>= 80` lines or `>= 4` headings MUST provide a `## Table of Contents` consisting of a bulleted list of anchor links (`- [Title](#slug)`).

### Third-Party Product Link Integrity
Every active Markdown document must hyperlink the first prose mention of any registered third-party product ([Google NotebookLM](https://notebooklm.google.com), [AnythingLLM](https://anythingllm.com), [GitHub Actions](https://github.com/features/actions), [Playwright](https://playwright.dev), [Mermaid](https://mermaid.js.org), etc.) to its official homepage as registered in `scripts/verify_docs_integrity.py`. Subsequent mentions or code-wrapped names are exempt.

## Stage C Pre-Implementation Docs-Only GitHub PR Review Gate

To ensure human oversight and architectural alignment before coding commences, the lifecycle mandates a **Pre-Implementation Docs-Only GitHub PR Review Gate** in Stage C:
1. **Docs-Only Artifact Bundle:** After completing `grill-with-docs`, EGM Goldfish review, `smart-docs` diagram updates, planned `.feature` files, and `writing-plans`, push the design artifacts to a dedicated branch named `docs/<slug>-review`.
2. **Docs-Only Review PR Creation:** Open a Docs-Only Review PR targeting `master` via `gh pr create` containing the EGM spec, ADR updates, C4 and 4+1 diagrams, planned `.feature` files, and implementation plans.
3. **Execution Gate:** Stage D implementation (`subagent-driven-development` or inline coding) MUST halt and remain blocked until the Docs-Only Review PR receives human GitHub PR review approval and is merged into `master`.
4. **Bugfix & Chore Exemption:** Small `fix/<slug>` bugfixes and isolated chores that do not modify [docs/architecture/](docs/architecture/) or introduce new Capabilities or Features are explicitly exempt from requiring a separate Docs-Only Review PR.

## Repository Identity, Versioning & Documentation Link Integrity Standard

- **Document-Relative GitHub File Hyperlink Rule**: EVERY reference to ANY REAL existing file or directory within a repository across ALL Markdown documentation ([README.md](README.md), [AGENTS.md](AGENTS.md), [GLOSSARY.md](GLOSSARY.md), ADRs, architecture diagrams, Superpowers plans, specs, guides) MUST be formatted as a valid Markdown hyperlink `[label](relative/path/to/file)` pointing directly to the exact target path relative to the host document's directory location (e.g., from [docs/adr/0009-wsjf-feature-prioritization-matrix.md](docs/adr/0009-wsjf-feature-prioritization-matrix.md), link to `tests/features/core_domain/consolidation.feature` as `[tests/features/core_domain/consolidation.feature](../../tests/features/core_domain/consolidation.feature)`).
- **Prohibition on Runtime & Build Artifact Hyperlinks**: References to runtime state files, ephemeral config outputs, build artifacts, or non-existent/virtual files (such as `state.json`, `config.json`, `robots.txt`, `diagnostics.zip`, executables, installers, or `requirements.txt`) MUST NOT be hyperlinked and MUST be formatted as plain back-ticked code spans (e.g., `state.json`).
- **Version Synchronization & Automatic Release Gate**: Whenever a Capability or major Feature milestone completes and package version is updated in [pyproject.toml](pyproject.toml) and `__version__` in [src/notebookbridge/__init__.py](src/notebookbridge/__init__.py):
  - Perform a global search (`grep`) across all workspace files to comprehensively update all version references across [README.md](README.md) (badges, headings, download links, code snippets), [docs/ACCEPTANCE_TESTING.md](docs/ACCEPTANCE_TESTING.md), packaging specs (`packaging/notebookbridge-rpm.spec`), build and verification scripts ([scripts/build_packages.sh](scripts/build_packages.sh), [scripts/verify_published_packages.py](scripts/verify_published_packages.py)), and test assertions ([tests/step_defs/packaging_ci/test_packaging_ci_version_bdd.py](tests/step_defs/packaging_ci/test_packaging_ci_version_bdd.py)).
  - Execute `uv sync --all-groups` so that [uv.lock](uv.lock) is updated and staged alongside [pyproject.toml](pyproject.toml).
  - Create an annotated semantic release tag (`git tag -a vX.Y.Z -m "release: vX.Y.Z release"`) and push trunk with tags (`git push origin HEAD --follow-tags`) **only after** branch CI passes on [.github/workflows/ci.yml](.github/workflows/ci.yml), then run `gh run watch` to confirm [.github/workflows/release.yml](.github/workflows/release.yml) publishes release assets (.deb, .rpm, .whl, binaries, SBOM).
- **Brand & Title Alignment**: The title in [README.md](README.md) MUST match the active repository brand (e.g., `# NotebookBridge: Universal Knowledge Ingestion Software Factory`) established by ADRs, explicitly documenting multi-target platform capabilities ([Google NotebookLM](https://notebooklm.google.com), [AnythingLLM](https://anythingllm.com), Local RAG, custom backends).
- **CI Workflow & Badge Link Integrity**: [.github/workflows/ci.yml](.github/workflows/ci.yml) MUST exist and execute mandatory quality gates (`uv sync --all-groups`, `pytest`, `ty check`, `ruff check`). All status badges in [README.md](README.md) MUST resolve to valid workflow paths and current GitHub repository remote slugs (`markmaxey/notebookbridge`).
- **Package Import Namespace**: Primary package code lives under [src/notebookbridge/](src/notebookbridge/) matching [pyproject.toml](pyproject.toml) `name = "notebookbridge"` and CLI entrypoints `notebookbridge` / `notebookbridge-gui`. The legacy `notebooklm` package namespace is retired (`_Avoid_: src/notebooklm/`).

# NotebookBridge Repository Instructions

**Brand & Package:** `# NotebookBridge: Universal Knowledge Ingestion Software Factory` (`markmaxey/notebookbridge`, documented in [README.md](README.md)) supporting [Google NotebookLM](https://notebooklm.google.com), [AnythingLLM](https://anythingllm.com), and Local RAG. Package code lives in [src/notebookbridge/](src/notebookbridge/) matching [pyproject.toml](pyproject.toml) (`notebookbridge` / `notebookbridge-gui`; legacy `notebooklm` namespace is retired).

## Toolchain, BDD & CI Gates

- **Python (`uv` exclusively):** Use [uv](https://docs.astral.sh/uv/) (`uv add`, `uv remove`, `uv sync`, `uv run`)—never bare `python`, `pip`, `pipx`, `poetry`, or `virtualenv`. Load `modern-python` before editing Python code or dependencies, and emit ASCII-only stdout in [src/](src/) and [scripts/](scripts/) for Windows `cp1252` parity.
- **100% Gherkin BDD:** ALL tests must use `.feature` files paired 1:1 with [pytest-bdd](https://pytest-bdd.readthedocs.io) `@scenario` step definitions (zero standalone `def test_*` functions). Run `uv run pytest -p randomly --count=5 <touched_tests>` on created/modified tests.
- **Pre-Commit Validation Gate:** Run [scripts/validate_all.sh](scripts/validate_all.sh) (`./scripts/validate_all.sh`) before committing (`uv run pytest`, [ty](https://docs.astral.sh/ty/) `uv run ty check`, [Ruff](https://docs.astral.sh/ruff/) `uv run ruff check . && uv run ruff format --check .`, security gate, and doc integrity).
- **CI & OS Parity (`ci-verify-and-repair`):** Load `ci-verify-and-repair` before pushing or debugging [GitHub Actions](https://github.com/features/actions). Disclose local-vs-CI OS parity before pushing subprocess, filesystem, [packaging/](packaging/), or GUI changes. In [.github/workflows/ci.yml](.github/workflows/ci.yml) and [.github/workflows/release.yml](.github/workflows/release.yml), `ubuntu-latest` and `windows-latest` are blocking gates while `macos-latest` is decoupled/best-effort.

## Workflow & Skill Routing

- **Stage C Docs-Only Review PR Gate:** New Capabilities/Features must push design artifacts (specs, diagrams, plans, planned `.feature` files) to `docs/<slug>-review` via `gh pr create` as a Docs-Only Review PR and halt Stage D coding until GitHub PR approval and merge (small `fix/<slug>` bugfixes and isolated chores exempt).
- **Post-PR-Merge Release Prompt:** Whenever a PR merges to `master`, explicitly ask the user whether to bump the version and cut a `vX.Y.Z` release (`notebookbridge-release`).
- **[Flet](https://flet.dev) GUI & [Playwright](https://playwright.dev) E2E ([src/notebookbridge/gui/](src/notebookbridge/gui/), [tests/e2e/gui/](tests/e2e/gui/)):** Load `flet-desktop-ui` ([.opencode/skills/flet-desktop-ui/SKILL.md](.opencode/skills/flet-desktop-ui/SKILL.md)) as the single primary GUI skill (plus `ux-grill` for Stage A.2 UX contracts and `playwright-best-practices` when editing `tests/e2e/gui/`). Load conditional helpers (`ux-writing`, `refactoring-ui`, `ui-ux-pro-max`, `imperative-to-declarative-flet`, `webapp-testing`) **only** when their trigger in `flet-desktop-ui` applies.
- **ADRs, WSJF & Test Domains:** Load `notebookbridge-bdd-wsjf` before editing [docs/adr/0009-wsjf-feature-prioritization-matrix.md](docs/adr/0009-wsjf-feature-prioritization-matrix.md), specs, plans, or [tests/](tests/) (also keep `docs/archive/` unread by subagents unless auditing history).
- **Docs, Architecture & [Mermaid](https://mermaid.js.org):** Load `notebookbridge-docs-standards` before editing Markdown docs (verify with [scripts/verify_docs_integrity.py](scripts/verify_docs_integrity.py)), and `smart-docs` to sync [docs/architecture/](docs/architecture/) after EGM Goldfish review and module-boundary milestones.
- **Releases & Packaging:** Load `notebookbridge-release` when bumping versions, editing [packaging/](packaging/), or cutting `vX.Y.Z` tags.

## Issues, Triage & Domain Reference

- **GitHub Issues & PR Feedback:** Load `github-pr-issue-loop` and follow [docs/agents/issue-tracker.md](docs/agents/issue-tracker.md) and [docs/agents/triage-labels.md](docs/agents/triage-labels.md) (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `awaiting-verification`, `wontfix`, `bug`, `enhancement`, `duplicate`; use `Refs #N` in fix PRs).
- **Domain Vocabulary:** Follow [docs/agents/domain.md](docs/agents/domain.md), [GLOSSARY.md](GLOSSARY.md), and [docs/adr/](docs/adr/).

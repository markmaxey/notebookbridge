# Design Document: README Rebranding, Version Sync & CI Workflow Fix

- **Date:** 2026-12-11
- **Status:** Approved
- **Topic:** Repository Rebranding (NotebookBridge), Version Bump (`v2.3.0`), GitHub Remote Update, and CI Workflow Setup

---

## 1. Intent and Why

The GitHub repository [README.md](../../../README.md) contained outdated metadata and broken links:
1. **Title Alignment**: The title was hardcoded as "NotebookLM Ingestion Software Factory", despite ADR 13 establishing **NotebookBridge** as a multi-target ingestion software factory supporting Google NotebookLM, AnythingLLM, local RAG vector stores, and custom providers.
2. **Version Out-of-Sync**: The [README.md](../../../README.md), [pyproject.toml](../../../pyproject.toml), and [src/notebooklm/__init__.py](../../../src/notebooklm/__init__.py) reported version `1.0.0`, while Capability 14 completion pushed the software version to **`2.3.0`**.
3. **CI Badge & Workflow Failure**: The [README.md](../../../README.md) build badge pointed to [notebooklm-ingest/ci.yml](../../../.github/workflows/ci.yml) (an old repository slug), and [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) was missing entirely from the project.
4. **Repository Slug & Local Remote**: The remote origin was `git@github.com:markmaxey/notebooklm.git`, which should be updated to `git@github.com:markmaxey/notebookbridge.git` to match the brand.

---

## 2. Goals, Non-Goals & Anti-Goals

### Goals
- Rename/update GitHub remote URL in local git configuration to `git@github.com:markmaxey/notebookbridge.git`.
- Rebrand [README.md](../../../README.md) to `# NotebookBridge: Universal Knowledge Ingestion Software Factory` with explicit multi-target capabilities (Google NotebookLM, AnythingLLM, Local RAG, custom backends).
- Sync version strings across [pyproject.toml](../../../pyproject.toml), [src/notebooklm/__init__.py](../../../src/notebooklm/__init__.py), [README.md](../../../README.md) (badges, text, release links), and docs to **`2.3.0`**.
- Create [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) running mandatory quality gates (`uv sync --all-groups`, `pytest`, `ty check`, `ruff check`).
- Update [README.md](../../../README.md) CI status badge and hyperlinks to point to `https://github.com/markmaxey/notebookbridge/actions`.

### Non-Goals
- Deleting the GitHub repository (renaming preserves all commit history, release artifacts, and issue links).
- Breaking existing package imports (`src/notebooklm` remains the Python package import namespace to ensure backwards compatibility).

### Anti-Goals
- Hardcoding vendor-specific links or leaving broken badge URLs in documentation.

---

## 3. Constraints
- Strict adherence to repository engineering standards: `uv` toolchain, [pyproject.toml](../../../pyproject.toml) version authority, `ty check`, `ruff check`, and `pytest`.
- Zero-PII guarantee in CI workflows and repository configuration files.

---

## 4. Approaches Considered

1. **Option A: Delete GitHub repo and create a new one named `notebookbridge`**
   - *Trade-off*: Destroys git history, tag history, issue tracking, and breaks incoming links.
   - *Result*: Rejected.

2. **Option B: Keep repo slug `notebooklm` on GitHub while updating text to NotebookBridge**
   - *Trade-off*: Disconnect between repository URL slug (`notebooklm`) and project brand name (`NotebookBridge`).
   - *Result*: Rejected in favor of full rename.

3. **Option C: Rename repository to `notebookbridge` on GitHub, update local remote origin, update [README.md](../../../README.md) and [pyproject.toml](../../../pyproject.toml), add [.github/workflows/ci.yml](../../../.github/workflows/ci.yml)**
   - *Trade-off*: Requires updating remote origin URL in local git config, but GitHub automatically handles HTTP/git redirects for the old slug, preserving history and link continuity.
   - *Result*: **Selected Approach**.

---

## 5. Technical Specification of Implementation Steps

1. **Git Remote Origin Update**:
   - Update git remote origin:
     `git remote set-url origin git@github.com:markmaxey/notebookbridge.git`

2. **Version Bump (`2.3.0`)**:
   - [pyproject.toml](../../../pyproject.toml): Update `version = "2.3.0"`.
   - [src/notebooklm/__init__.py](../../../src/notebooklm/__init__.py): Update `__version__ = "2.3.0"`.
   - [README.md](../../../README.md): Update version badges, features list, quick links, and release download links to `2.3.0`.

3. **CI Workflow ([.github/workflows/ci.yml](../../../.github/workflows/ci.yml))**:
   - Create workflow file [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) executing:
     - Checkout & `astral-sh/setup-uv`
     - Dependency installation (`uv sync --all-groups`)
     - Validation gates (`uv run pytest`, `uv run ty check`, `uv run ruff check .`)

4. **README Rebranding & Badge Alignment**:
   - Update header: `# NotebookBridge: Universal Knowledge Ingestion Software Factory`.
   - Update build badge URL to: `https://img.shields.io/github/actions/workflow/status/markmaxey/notebookbridge/ci.yml`.
   - Update actions target link to: `https://github.com/markmaxey/notebookbridge/actions`.
   - Update release download URLs to `https://github.com/markmaxey/notebookbridge/releases`.

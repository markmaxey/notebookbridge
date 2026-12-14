# README Rebranding, Version Sync & CI Workflow Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Update git remote URL, bump project version to `2.3.0`, create [.github/workflows/ci.yml](../../../.github/workflows/ci.yml), and rebrand [README.md](../../../README.md) to NotebookBridge with fixed build badges.

**Architecture:** Aligns repository configuration, package metadata, and documentation badges with ADR 13 (**NotebookBridge** multi-target brand) and ADR 0009 (Capability 14 `v2.3.0` milestone).

**Tech Stack:** Python 3.11+, `uv`, GitHub Actions ([.github/workflows/ci.yml](../../../.github/workflows/ci.yml)), Pytest BDD (`pytest-bdd`).

**Spec:** [docs/superpowers/specs/2026-12-11-readme-rebranding-ci-fix-design.md](../specs/2026-12-11-readme-rebranding-ci-fix-design.md)

## Global Constraints

- **Python package import namespace**: Remains `notebooklm` for backwards compatibility.
- **Version string**: Exactly `2.3.0` across [pyproject.toml](../../../pyproject.toml), [src/notebooklm/__init__.py](../../../src/notebooklm/__init__.py), [README.md](../../../README.md), and BDD tests.
- **GitHub Repository Slug**: `markmaxey/notebookbridge`.
- **Quality Gates**: `uv run pytest`, `uv run ty check`, `uv run ruff check .`.

## Review Focus

1. **Remote Origin Slug**: Ensure `git remote -v` points to `git@github.com:markmaxey/notebookbridge.git`.
2. **Version Synchronization**: Ensure `notebooklm.__version__` and [pyproject.toml](../../../pyproject.toml) version match `2.3.0`.
3. **CI Workflow Correctness**: Ensure [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) is valid YAML and includes `uv sync`, `pytest`, `ty check`, and `ruff check`.
4. **Link Integrity**: Ensure no dead links or `notebooklm-ingest` references remain in [README.md](../../../README.md).
5. **Multi-Target Coverage**: Ensure [README.md](../../../README.md) explicitly describes support for Google NotebookLM, AnythingLLM, and local RAG backends.

---

### Task 1: Remote URL Update & Version Bump to 2.3.0

**Files:**
- Modify: [pyproject.toml](../../../pyproject.toml)
- Modify: [src/notebooklm/__init__.py](../../../src/notebooklm/__init__.py)
- Modify: [tests/step_defs/test_01_domain_models.py](../../../tests/step_defs/test_01_domain_models.py) (or version test)

**Interfaces:**
- Consumes: Package metadata
- Produces: Package `version = "2.3.0"` and `__version__ = "2.3.0"`

- [ ] **Step 1: Write/Update test for version string `2.3.0`**

Write test verifying package version:
```python
def test_package_version():
    import notebooklm

    assert notebooklm.__version__ == "2.3.0"
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest -k "test_package_version"`
Expected: FAIL (assertion error: "1.0.0" != "2.3.0")

- [ ] **Step 3: Update [pyproject.toml](../../../pyproject.toml) and [src/notebooklm/__init__.py](../../../src/notebooklm/__init__.py)**

Set `version = "2.3.0"` in [pyproject.toml](../../../pyproject.toml) line 3.
Set `__version__ = "2.3.0"` in [src/notebooklm/__init__.py](../../../src/notebooklm/__init__.py) line 3.

- [ ] **Step 4: Update git remote origin URL**

Run: `git remote set-url origin git@github.com:markmaxey/notebookbridge.git`

- [ ] **Step 5: Run tests and quality gates to verify pass**

Run: `uv run pytest -k "test_package_version"`
Expected: PASS

- [ ] **Step 6: Commit Task 1**

```bash
git add pyproject.toml src/notebooklm/__init__.py tests/
git commit -m "chore: bump package version to 2.3.0 and update git remote URL"
```

---

### Task 2: Create GitHub Actions Workflow ([.github/workflows/ci.yml](../../../.github/workflows/ci.yml))

**Files:**
- Create: [.github/workflows/ci.yml](../../../.github/workflows/ci.yml)
- Test: [tests/test_ci_workflow.py](../../../tests/test_ci_workflow.py)

**Interfaces:**
- Consumes: GitHub Actions runner specs
- Produces: Automated CI build pipeline on push to `master` and pull requests.

- [ ] **Step 1: Write test verifying CI workflow existence and structure**

```python
from pathlib import Path
import yaml


def test_ci_workflow_structure():
    ci_file = Path(".github/workflows/ci.yml")
    assert ci_file.exists(), "CI workflow file missing"
    content = yaml.safe_load(ci_file.read_text())
    assert "jobs" in content
    assert "test" in content["jobs"]
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_ci_workflow.py`
Expected: FAIL (file missing)

- [ ] **Step 3: Create [.github/workflows/ci.yml](../../../.github/workflows/ci.yml)**

Create [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) containing:
```yaml
name: CI

on:
  push:
    branches: [ master, main ]
  pull_request:
    branches: [ master, main ]

jobs:
  test:
    runs-on: ubuntu-latest

    steps:
      - uses: actions/checkout@v4

      - name: Install uv
        uses: astral-sh/setup-uv@v5

      - name: Set up Python
        uses: actions/setup-python@v5
        with:
          python-version: "3.11"

      - name: Install dependencies
        run: uv sync --all-groups

      - name: Run Pytest Test Suite
        run: uv run pytest

      - name: Run ty Type Checker
        run: uv run ty check

      - name: Run Ruff Linter & Formatter
        run: uv run ruff check . && uv run ruff format --check .
```

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_ci_workflow.py`
Expected: PASS

- [ ] **Step 5: Commit Task 2**

```bash
git add .github/workflows/ci.yml tests/test_ci_workflow.py
git commit -m "ci: add GitHub Actions CI workflow pipeline"
```

---

### Task 3: Rebrand README.md & Fix Badges / Hyperlinks

**Files:**
- Modify: [README.md](../../../README.md)
- Test: [tests/test_readme_rebranding.py](../../../tests/test_readme_rebranding.py)

**Interfaces:**
- Consumes: GitHub repository URL `markmaxey/notebookbridge` and `v2.3.0` metadata
- Produces: Updated documentation with accurate badges and multi-target feature overview.

- [ ] **Step 1: Write test verifying README rebranding and badge integrity**

```python
from pathlib import Path


def test_readme_rebranding_and_badges():
    readme = Path("README.md").read_text()
    assert "# NotebookBridge" in readme
    assert "notebooklm-ingest" not in readme
    assert "markmaxey/notebookbridge" in readme
    assert "2.3.0" in readme
    assert "AnythingLLM" in readme
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_readme_rebranding.py`
Expected: FAIL (README still has old title/badges)

- [ ] **Step 3: Update [README.md](../../../README.md) content**

1. Rebrand Header: `# NotebookBridge: Universal Knowledge Ingestion Software Factory`
2. Update Badges:
   - Version: `[![Release](https://img.shields.io/badge/version-2.3.0-blue.svg)](CHANGELOG.md)`
   - License: `[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)`
   - Build Status: `[![Build Status](https://img.shields.io/github/actions/workflow/status/markmaxey/notebookbridge/ci.yml)](https://github.com/markmaxey/notebookbridge/actions)`
3. Update key features to highlight multi-target support (Google NotebookLM, AnythingLLM, Local RAG vector stores) and version `v2.3.0`.
4. Update installation and release links from `notebooklm-ingest` / `notebooklm` to `markmaxey/notebookbridge`.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_readme_rebranding.py`
Expected: PASS

- [ ] **Step 5: Run full verification suite**

Run:
```bash
uv run pytest
uv run ty check
uv run ruff check .
```
Expected: ALL PASS

- [ ] **Step 6: Commit Task 3**

```bash
git add README.md tests/test_readme_rebranding.py
git commit -m "docs(readme): rebrand to NotebookBridge v2.3.0 and fix CI badges"
```

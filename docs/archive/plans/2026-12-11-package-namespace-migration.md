# Package Namespace Migration Implementation Plan (`notebooklm` -> `notebookbridge`)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Refactor primary Python package namespace from `src/notebooklm` to `src/notebookbridge` while preserving backwards-compatibility via [src/notebooklm/__init__.py](../../../src/notebooklm/__init__.py) alias module and dual CLI entrypoints.

**Architecture:** Aligns the core codebase with the **NotebookBridge** multi-target domain model (ADR 13), providing an explicit `notebookbridge` import path for generic AI knowledge software factory modules while keeping legacy `notebooklm` imports working seamlessly.

**Tech Stack:** Python 3.11+, `uv`, `pytest`, `ty check`, `ruff check`.

**Spec:** [docs/superpowers/specs/2026-12-11-package-namespace-migration-design.md](../specs/2026-12-11-package-namespace-migration-design.md)

## Global Constraints

- **Primary Package Import Namespace**: `notebookbridge`.
- **Backwards Compatibility**: `import notebooklm` must alias `notebookbridge` without breaking legacy callers.
- **Dual CLI Executables**: Both `notebookbridge` and `notebooklm` must point to `notebookbridge.cli:main`.
- **Quality Gates**: `uv run pytest`, `uv run ty check`, `uv run ruff check .`.

## Review Focus

1. **Package Directory Integrity**: Ensure `src/notebookbridge` contains all submodules and [src/notebooklm/__init__.py](../../../src/notebooklm/__init__.py) operates as an alias.
2. **Dual CLI Configuration**: Ensure [pyproject.toml](../../../pyproject.toml) defines both `notebookbridge` and `notebooklm` script entrypoints.
3. **Import Completeness**: Ensure no internal `from notebooklm...` imports remain inside `src/notebookbridge/`.
4. **Test Suite Coverage**: Ensure all 259+ tests pass using `notebookbridge` imports.
5. **Backwards-Compatibility Verification**: Ensure a test explicitly asserts `import notebooklm` resolves to `notebookbridge`.

---

### Task 1: Package Directory Refactoring & Backwards-Compatibility Shim

**Files:**
- Create: `src/notebookbridge/` (move from `src/notebooklm/`)
- Create: [src/notebooklm/__init__.py](../../../src/notebooklm/__init__.py)
- Modify: [pyproject.toml](../../../pyproject.toml)
- Create: [tests/test_package_alias.py](../../../tests/test_package_alias.py)

**Interfaces:**
- Consumes: Package structure
- Produces: `notebookbridge` package and `notebooklm` compatibility alias.

- [ ] **Step 1: Write test for package alias compatibility**

```python
def test_package_alias_imports():
    import notebookbridge
    import notebooklm

    assert notebookbridge.__version__ == "2.3.0"
    assert notebooklm.__version__ == notebookbridge.__version__
    assert notebooklm.main == notebookbridge.main
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_package_alias.py`
Expected: FAIL (notebookbridge not defined / import error)

- [ ] **Step 3: Move `src/notebooklm` to `src/notebookbridge` and create [src/notebooklm/__init__.py](../../../src/notebooklm/__init__.py) shim**

1. Move directory `src/notebooklm` to `src/notebookbridge`.
2. Create [src/notebooklm/__init__.py](../../../src/notebooklm/__init__.py):
```python
"""Backwards compatibility alias for notebookbridge."""

import sys
import notebookbridge as _nb

sys.modules["notebooklm"] = _nb
__version__ = _nb.__version__
main = _nb.main

__all__ = ["__version__", "main"]
```

- [ ] **Step 4: Update [pyproject.toml](../../../pyproject.toml) scripts and settings**

Update [pyproject.toml](../../../pyproject.toml):
```toml
[project]
name = "notebookbridge"
version = "2.3.0"

[project.scripts]
notebookbridge = "notebookbridge.cli:main"
notebooklm = "notebookbridge.cli:main"
```

- [ ] **Step 5: Run test to verify it passes**

Run: `uv run pytest tests/test_package_alias.py`
Expected: PASS

- [ ] **Step 6: Commit Task 1**

```bash
git add pyproject.toml src/ tests/test_package_alias.py
git commit -m "refactor(package): move package to notebookbridge and add notebooklm compatibility shim"
```

---

### Task 2: Internal Source Code Import Migration (`notebooklm` -> `notebookbridge`)

**Files:**
- Modify: `src/notebookbridge/**/*.py`

**Interfaces:**
- Consumes: `notebookbridge` namespace
- Produces: Refactored internal import statements using `notebookbridge.*`.

- [ ] **Step 1: Update internal imports across `src/notebookbridge/`**

Replace all `from notebooklm` with `from notebookbridge` and `import notebooklm` with `import notebookbridge` across `src/notebookbridge/`.

- [ ] **Step 2: Run `ty check` and `ruff check` on `src/`**

Run:
```bash
uv run ty check
uv run ruff check src/
```
Expected: PASS with 0 errors

- [ ] **Step 3: Commit Task 2**

```bash
git add src/
git commit -m "refactor(src): update internal imports from notebooklm to notebookbridge"
```

---

### Task 3: Test Suite Import Migration & Verification

**Files:**
- Modify: `tests/**/*.py`

**Interfaces:**
- Consumes: `notebookbridge` package API
- Produces: Updated test suite referencing `notebookbridge`.

- [ ] **Step 1: Update import statements across `tests/`**

Replace `from notebooklm` and `import notebooklm` with `notebookbridge` across `tests/`.

- [ ] **Step 2: Run full verification suite**

Run:
```bash
uv run pytest
uv run ty check
uv run ruff check .
```
Expected: All 259+ tests PASS, `ty check` PASS, `ruff check` PASS.

- [ ] **Step 3: Commit Task 3**

```bash
git add tests/
git commit -m "refactor(tests): update test imports to notebookbridge and verify quality gates"
```

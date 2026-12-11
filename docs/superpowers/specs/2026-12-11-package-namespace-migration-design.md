# Design Document: Package Namespace Migration (`notebooklm` -> `notebookbridge`)

- **Date:** 2026-12-11
- **Status:** Approved
- **Topic:** Refactoring Python Package Import Namespace to `notebookbridge` with Backwards-Compatibility Alias

---

## 1. Intent and Why

The core python package lived under `src/notebooklm/`. As the software factory evolved into **NotebookBridge** supporting multi-target AI platforms (Google NotebookLM, AnythingLLM, Local RAG, custom providers), importing generic modules via `from notebooklm.extractors import DocumentParser` or `from notebooklm.domain import TargetProvider` is misleading and inconsistent with the domain taxonomy.

Migrating the primary package namespace to `src/notebookbridge` aligns imports with the project identity while retaining a lightweight `notebooklm` alias for backwards compatibility.

---

## 2. Goals, Non-Goals & Anti-Goals

### Goals
- Rename package directory `src/notebooklm` to `src/notebookbridge`.
- Update [pyproject.toml](../../../pyproject.toml) package configuration (`name = "notebookbridge"`, `src = ["src"]`).
- Expose dual CLI entrypoints in [pyproject.toml](../../../pyproject.toml) (`notebookbridge = "notebookbridge.cli:main"`, `notebooklm = "notebookbridge.cli:main"`).
- Provide a lightweight backwards-compatibility shim in [src/notebooklm/__init__.py](../../../src/notebooklm/__init__.py) mapping `import notebooklm` to `notebookbridge`.
- Update all internal package imports across `src/notebookbridge/` and `tests/` to `notebookbridge.*`.
- Ensure all 259+ tests, `ty check`, `ruff check`, and coverage gates pass cleanly.

### Non-Goals
- Breaking existing external code or scripts that import `notebooklm` (handled via compatibility shim).
- Renaming user configuration files like `config.json` or state files like `state.json`.

---

## 3. Approaches Considered

1. **Approach A: Hard rename `src/notebooklm` to `src/notebookbridge` without compatibility shim**
   - *Trade-off*: Cleanest codebase, but breaks existing scripts importing `notebooklm`.
   - *Result*: Rejected.

2. **Approach B: Dual package structure with duplicate code**
   - *Trade-off*: Duplicates codebase maintenance effort.
   - *Result*: Rejected.

3. **Approach C: Primary package `src/notebookbridge` + lightweight `notebooklm` alias module**
   - *Trade-off*: Modernizes primary imports to `notebookbridge`, preserves `notebooklm` compatibility, exposes dual CLI commands (`notebookbridge` & `notebooklm`), zero code duplication.
   - *Result*: **Selected Approach**.

---

## 4. Technical Specification

1. **Directory Structure**:
   ```
   src/
   ├── notebookbridge/           ← Main package implementation
   │   ├── __init__.py
   │   ├── adapters/
   │   ├── cli/
   │   ├── domain/
   │   ├── extractors/
   │   ├── gui/
   │   ├── packaging/
   │   ├── presets/
   │   ├── services/
   │   └── utils/
   └── notebooklm/               ← Backwards-compatibility shim
       └── __init__.py
   ```

2. **Backwards-Compatibility Shim ([src/notebooklm/__init__.py](../../../src/notebooklm/__init__.py))**:
   ```python
   """Backwards compatibility alias for notebookbridge."""

   import sys
   import notebookbridge as _nb

   sys.modules["notebooklm"] = _nb
   __version__ = _nb.__version__
   main = _nb.main

   __all__ = ["__version__", "main"]
   ```

3. **CLI Scripts ([pyproject.toml](../../../pyproject.toml))**:
   ```toml
   [project]
   name = "notebookbridge"
   version = "2.3.0"

   [project.scripts]
   notebookbridge = "notebookbridge.cli:main"
   notebooklm = "notebookbridge.cli:main"
   ```

4. **Internal Code & Test Import Refactoring**:
   - Update all `from notebooklm...` and `import notebooklm...` statements to `notebookbridge...` across `src/notebookbridge/` and `tests/`.

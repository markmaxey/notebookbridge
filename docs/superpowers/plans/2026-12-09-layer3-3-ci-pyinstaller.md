# Epic 3.3 Implementation Plan: PyInstaller & GitHub Actions Workflow

**Goal:** Provide multi-platform PyInstaller packaging configuration and GitHub Actions CI/CD release pipeline.

## Target Branch & Worktree
- Branch: `feat/layer3-3-ci-pyinstaller`
- Worktree Directory: `../NotebookLM-layer3-3-ci-pyinstaller`

## Target Files
- [pyproject.toml](../../../pyproject.toml)
- [src/notebooklm/utils/packaging.py](../../../src/notebookbridge/utils/packaging.py)
- `packaging/notebooklm.spec`
- [.github/workflows/release.yml](../../../.github/workflows/release.yml)
- [tests/features/26_ci_pyinstaller.feature](../../../tests/features/26_ci_pyinstaller.feature)
- [tests/step_defs/test_26_ci_pyinstaller.py](../../../tests/step_defs/test_26_ci_pyinstaller.py)

## Implementation Steps

### Task 1: BDD Specifications
- Write [tests/features/26_ci_pyinstaller.feature](../../../tests/features/26_ci_pyinstaller.feature) covering:
  - Validating PyInstaller spec file content and entrypoint configuration.
  - Generating PyInstaller build arguments programmatically.
  - Validating GitHub Actions CI release workflow file structure.

### Task 2: Packaging Module & PyInstaller Spec
- Update [pyproject.toml](../../../pyproject.toml) with `pyinstaller>=6.0.0` dependency.
- Create [src/notebooklm/utils/packaging.py](../../../src/notebookbridge/utils/packaging.py) with `generate_pyinstaller_spec()` and `get_build_options()`.
- Create `packaging/notebooklm.spec` for PyInstaller binary compilation.

### Task 3: GitHub Actions Release Workflow
- Create [.github/workflows/release.yml](../../../.github/workflows/release.yml) for multi-platform (Linux, Windows, macOS) builds on git tag push (`v*`).

### Task 4: Step Definitions & Verification
- Create [tests/step_defs/test_26_ci_pyinstaller.py](../../../tests/step_defs/test_26_ci_pyinstaller.py).
- Run verification gates: `uv run pytest`, `uv run ty check`, `uv run ruff check .`.

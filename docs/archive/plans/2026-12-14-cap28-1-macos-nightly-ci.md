# Implementation Plan: Feature 28.1 — Nightly MacBook Pro / macOS CI Workflow & Release Arch Alignment

**Branch / Worktree:** `feat/cap28-macos-nightly-ci`
**Parent Spec:** [docs/superpowers/specs/2026-12-14-cap28-macos-nightly-parity-determinism-spec.md](../specs/2026-12-14-cap28-macos-nightly-parity-determinism-spec.md)
**Target Gherkin File:** `tests/features/90_macos_nightly_ci_workflow.feature`

## Owned Files (100% Disjoint)
- `.github/workflows/ci_macos_nightly.yml` (Create)
- [.github/workflows/release.yml](../../../.github/workflows/release.yml) (Modify)
- `tests/features/90_macos_nightly_ci_workflow.feature` (Create)
- `tests/step_defs/test_90_macos_nightly_ci_workflow.py` (Create)

## Stories & Verification Steps

### Story 28.1.1: Nightly macOS CI & Release Matrix Alignment
1. Create `.github/workflows/ci_macos_nightly.yml`:
   - `on: schedule: [{cron: '0 7 * * *'}]` + `workflow_dispatch: {}`
   - `permissions: contents: read`
   - `jobs.macos-nightly`: `strategy.fail-fast: false`, `matrix.os: [macos-latest, macos-15-intel]`, **no** `continue-on-error`
   - Steps: `actions/checkout@v4`, `astral-sh/setup-uv@v5` (`enable-cache: true`), `uv python install`, `uv sync --all-groups`, `uv run playwright install chromium`, `uv run ruff check .`, `uv run ruff format --check .`, `uv run ty check src`, `uv run pytest -v --tb=short 2>&1 | tee pytest.log`, failure artifact upload (`ci-failure-diagnostics-${{ matrix.os }}`), strict `CISecurityGate().run_project_security_scan(offline_cve_warn_only=False)`, `uv run pyinstaller packaging/notebookbridge.spec --noconfirm --clean`, `./dist/notebookbridge --help`.
2. Update [.github/workflows/release.yml](../../../.github/workflows/release.yml) (`build-macos-executable`):
   - Keep `continue-on-error: true` and convert to `strategy.fail-fast: false`, `matrix.include`:
     - `os: macos-latest`, `asset_name: notebookbridge-macos-arm64`
     - `os: macos-15-intel`, `asset_name: notebookbridge-macos-x86_64`
   - Upload artifact with `name: binary-${{ matrix.os }}` so `publish-release` (`pattern: binary-*`) merges both assets cleanly.
   - Preserve [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) untouched (`test_82` compatibility).

### Story 28.1.2: BDD Workflow Validation Tests
1. Create `tests/features/90_macos_nightly_ci_workflow.feature` and `tests/step_defs/test_90_macos_nightly_ci_workflow.py` verifying both scenarios via `yaml.safe_load`.
2. Verify:
   - `uv run pytest -p randomly --count=5 tests/step_defs/test_90_macos_nightly_ci_workflow.py tests/step_defs/test_26_ci_pyinstaller.py -q --tb=short --no-cov`
   - `uv run ty check src && uv run ruff check . && uv run ruff format --check .`
   - `prek` / `actionlint` / `zizmor` checks (if installed) and `./scripts/validate_all.sh`.

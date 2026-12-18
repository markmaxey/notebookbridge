---
name: notebookbridge-release
description: Use when bumping versions, syncing packaging/ scripts, running PyInstaller smoke probes, or cutting vX.Y.Z releases.
---

# NotebookBridge Versioning, Packaging & Release Gate

## Post-PR-Merge Release Prompt (Mandatory)

Whenever any PR is merged into `master`, explicitly ask the user whether to bump the package version and cut a new `vX.Y.Z` release before closing out or moving on.

## Version Synchronization Checklist

When bumping the package version in `pyproject.toml` and `__version__` in `src/notebookbridge/__init__.py`:

1. Grep the entire workspace for the old version and update all occurrences across:
   - `README.md` (badges, headings, download links, snippets)
   - `docs/ACCEPTANCE_TESTING.md`
   - `packaging/notebookbridge-rpm.spec`
   - `scripts/build_packages.sh`
   - `scripts/verify_published_packages.py`
   - `tests/step_defs/packaging_ci/test_packaging_ci_version_bdd.py`
2. Run `uv sync --all-groups` so `uv.lock` updates and is staged alongside `pyproject.toml`.
3. Run `uv run python scripts/sync_version.py` and `uv run python scripts/verify_published_packages.py --mock`.

## PyInstaller Local Packaging Smoke Probe

Before pushing changes to `packaging/`:
```bash
uv run pyinstaller packaging/notebookbridge.spec --noconfirm --clean
./dist/notebookbridge --help
```
Disclose local-vs-CI OS parity (`ubuntu-latest` vs. `windows-latest` / `macos-latest`) before pushing.

## Tagging & Release Verification

1. Push the branch and confirm `.github/workflows/ci.yml` passes (`ubuntu-latest` and `windows-latest` are required blocking gates; `macos-latest` is decoupled/non-blocking).
2. Only after branch CI is green, create the annotated tag and push with tags:
   ```bash
   git tag -a vX.Y.Z -m "release: vX.Y.Z release"
   git push origin HEAD --follow-tags
   ```
3. Watch `.github/workflows/release.yml` via `gh run watch` to confirm `.deb`, `.rpm`, `.whl`, binaries, and SBOM assets publish cleanly.

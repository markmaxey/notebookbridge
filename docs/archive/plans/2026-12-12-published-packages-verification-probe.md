# Published Packages Verification Probe Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create automated published packages verification probe script & test suite, and update acceptance testing documentation.

**Architecture:** Python verification probe querying GitHub Releases API & issuing HTTP HEAD requests to verify asset downloadable status without full payload downloads, integrated into pytest smoke suite and documented in ACCEPTANCE_TESTING.md.

**Tech Stack:** Python 3.11+, `httpx`, `pytest`, GitHub REST API.

**Spec:** [docs/superpowers/specs/2026-12-12-published-packages-verification-probe-design.md](../specs/2026-12-12-published-packages-verification-probe-design.md)

## Global Constraints
- Python 3.11+ compatibility.
- Non-destructive HTTP HEAD requests (no heavy binary downloads).
- All file hyperlinks document-relative GitHub Markdown links.

## Review Focus
- Release asset URL resolution.
- Opt-in environment variable flag (`NOTEBOOKLM_CHECK_PUBLISHED=true`).
- Execution instructions accuracy in `docs/ACCEPTANCE_TESTING.md`.

---

### Task 1: Create Verification Script & Pytest Probe Suite

**Files:**
- Create: `scripts/verify_published_packages.py`
- Create: `tests/e2e/smoke/test_published_packages_probe.py`
- Create: `tests/test_verify_packages_unit.py`

**Interfaces:**
- Consumes: Release tag string (e.g. `v2.9.0`), GitHub repository slug `markmaxey/notebookbridge`
- Produces: `verify_published_assets(repo: str, tag: str) -> dict[str, bool]`

- [ ] **Step 1: Write failing test verifying probe helper structure**

```python
from scripts.verify_published_packages import verify_published_assets


def test_verify_published_assets_returns_dict():
    result = verify_published_assets(repo="markmaxey/notebookbridge", tag="v2.9.0", mock_mode=True)
    assert isinstance(result, dict)
    assert "status" in result
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_verify_packages_unit.py -v --no-cov`
Expected: FAIL with "No module named 'scripts.verify_published_packages'"

- [ ] **Step 3: Implement `scripts/verify_published_packages.py` and `tests/e2e/smoke/test_published_packages_probe.py`**

Implement `verify_published_assets` with HTTP HEAD checks for GitHub release assets and GHCR containers.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_verify_packages_unit.py -v --no-cov`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add scripts/verify_published_packages.py tests/e2e/smoke/test_published_packages_probe.py tests/test_verify_packages_unit.py
git commit -m "feat(testing): add published packages verification probe script and pytest suite"
```

---

### Task 2: Update Acceptance Testing Documentation

**Files:**
- Modify: `docs/ACCEPTANCE_TESTING.md`
- Modify: `README.md`
- Create: `tests/test_package_probe_docs.py`

**Interfaces:**
- Consumes: Test execution commands for `test_published_packages_probe.py`
- Produces: Updated testing guides in `docs/ACCEPTANCE_TESTING.md`

- [ ] **Step 1: Write failing test verifying probe docs present**

```python
from pathlib import Path


def test_acceptance_testing_contains_published_probe_instructions():
    doc = Path("docs/ACCEPTANCE_TESTING.md").read_text()
    assert "test_published_packages_probe.py" in doc
    assert "verify_published_packages.py" in doc
```

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/test_package_probe_docs.py -v --no-cov`
Expected: FAIL

- [ ] **Step 3: Update `docs/ACCEPTANCE_TESTING.md` and `README.md`**

Add clear instructions and command table entries for executing the published package verification probe.

- [ ] **Step 4: Run test to verify it passes**

Run: `uv run pytest tests/test_package_probe_docs.py -v --no-cov`
Expected: PASS

- [ ] **Step 5: Commit**

```bash
git add docs/ACCEPTANCE_TESTING.md README.md tests/test_package_probe_docs.py
git commit -m "docs: add execution instructions for published package verification probe"
```

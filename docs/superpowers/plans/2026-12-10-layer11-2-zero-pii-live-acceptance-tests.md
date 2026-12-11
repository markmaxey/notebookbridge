# Zero-PII Live Acceptance Test Suite & Config Automator Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create a zero-PII live acceptance test configuration setup script ([scripts/setup_test_config.py](../../../scripts/setup_test_config.py)) and unmocked acceptance test suite ([tests/step_defs/test_live_acceptance.py](../../../tests/step_defs/test_live_acceptance.py)) ensuring zero secrets or PII are logged or committed.

**Architecture:** Environment configuration helper validating/generating `.env.test` templates with PII sanitization checks. Pytest live acceptance test suite guarded by environment flags and `.gitignore` safety assertions.

**Tech Stack:** Python 3.11+, `pytest`, `pytest-bdd`, `pathlib`, `pydantic-settings`.

**Spec:** [docs/adr/0013-notebookbridge-rebranding-multi-target-distribution-and-zero-pii-acceptance-testing.md](../../adr/0013-notebookbridge-rebranding-multi-target-distribution-and-zero-pii-acceptance-testing.md) and [docs/adr/0009-wsjf-feature-prioritization-matrix.md](../../adr/0009-wsjf-feature-prioritization-matrix.md).

## Global Constraints

- All tests must use executable BDD Gherkin `.feature` files (`tests/features/`) with `pytest-bdd`.
- Type checking must pass with `uv run ty check`.
- Code formatting and linting must pass with `uv run ruff check . && uv run ruff format --check .`.
- Execution test suite must pass with `uv run pytest`.

## Review Focus

- Secrets and PII in `.env.test` are never tracked by git or printed to stdout/stderr logs.
- Config generator script runs safely in dry-run mode and overwrites/creates template files cleanly.
- Unconfigured live acceptance tests skip gracefully without false test failures.

---

### Task 1: Zero-PII Test Config Automator Script ([scripts/setup_test_config.py](../../../scripts/setup_test_config.py))

**Files:**
- Create: [scripts/setup_test_config.py](../../../scripts/setup_test_config.py)
- Modify: `.gitignore`
- Test: [tests/features/zero_pii_config.feature](../../../tests/features/zero_pii_config.feature)
- Test: [tests/step_defs/test_zero_pii_config.py](../../../tests/step_defs/test_zero_pii_config.py)

**Interfaces:**
- Produces: [setup_test_config.py](../../../scripts/setup_test_config.py) CLI script (`generate_config(target_path, dry_run=False) -> bool`, `verify_git_ignored(path) -> bool`)

- [ ] **Step 1: Write failing BDD feature test**

Create [tests/features/zero_pii_config.feature](../../../tests/features/zero_pii_config.feature):
```gherkin
Feature: Zero-PII Test Config Automator
  As a developer
  I want an automated script to generate zero-PII test configuration files
  So that I can configure live acceptance testing without risking credential leaks

  Scenario: Generate template test configuration
    Given a target path for ".env.test"
    When running zero-PII config setup script
    Then a scrubbed template configuration file is created
    And the configuration file is verified to be ignored by git
```

Write step definitions in [tests/step_defs/test_zero_pii_config.py](../../../tests/step_defs/test_zero_pii_config.py).

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_zero_pii_config.py -v`
Expected: FAIL (setup_test_config script not found)

- [ ] **Step 3: Implement [scripts/setup_test_config.py](../../../scripts/setup_test_config.py) and update `.gitignore`**

Create [scripts/setup_test_config.py](../../../scripts/setup_test_config.py) with PII sanitization and `.gitignore` validation logic. Update `.gitignore` with `.env.test`, `.env.live`, `*.credential.json`.

- [ ] **Step 4: Run verification suite**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 5: Commit task**

```bash
git add scripts/setup_test_config.py .gitignore tests/features/zero_pii_config.feature tests/step_defs/test_zero_pii_config.py
git commit -m "feat(scripts): add zero-PII config automator and update gitignore"
```

---

### Task 2: Unmocked Live Acceptance Test Suite

**Files:**
- Create: [tests/features/live_acceptance.feature](../../../tests/features/live_acceptance.feature)
- Create: [tests/step_defs/test_live_acceptance.py](../../../tests/step_defs/test_live_acceptance.py)
- Modify: [pyproject.toml](../../../pyproject.toml) (add `live` mark to pytest configuration if needed)

**Interfaces:**
- Consumes: [setup_test_config.py](../../../scripts/setup_test_config.py), `TargetProviderRegistry`
- Produces: Live acceptance test suite guarded by `NOTEBOOKLM_LIVE_TEST` env var

- [ ] **Step 1: Write failing BDD live acceptance feature test**

Create [tests/features/live_acceptance.feature](../../../tests/features/live_acceptance.feature):
```gherkin
Feature: Live Acceptance Test Suite
  As a QA engineer
  I want live acceptance tests for NotebookBridge
  So that end-to-end target workflows can be verified live with zero PII leaks

  Scenario: Execute zero-PII live acceptance workflow
    Given a valid test configuration environment
    When executing live ingestion pipeline
    Then the operation completes without exposing PII credentials in state logs
```

Write step definitions in [tests/step_defs/test_live_acceptance.py](../../../tests/step_defs/test_live_acceptance.py).

- [ ] **Step 2: Run test to verify it passes or skips gracefully**

Run: `uv run pytest tests/step_defs/test_live_acceptance.py -v`
Expected: PASS or SKIP (graceful skip when live env is not configured)

- [ ] **Step 3: Run full verification suite**

Run: `uv run pytest && uv run ty check && uv run ruff check .`
Expected: PASS

- [ ] **Step 4: Commit task**

```bash
git add tests/features/live_acceptance.feature tests/step_defs/test_live_acceptance.py pyproject.toml
git commit -m "test(e2e): add unmocked zero-PII live acceptance test suite"
```

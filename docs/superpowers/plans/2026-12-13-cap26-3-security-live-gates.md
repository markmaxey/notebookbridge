# Feature 26.3: Real Security Gates (`pip-audit`/`bandit`) & Unmocked Live Probes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace the zero-argument no-op security gate in `scripts/validate_all.sh` and `.github/workflows/ci.yml` with real `pip-audit` + `ASTSecurityService` + `bandit` scans via `CISecurityGate`, eliminate `MagicMock` shortcuts in `--live` NotebookLM probes, and wire dynamic-version published package probes into `validate_all.sh --live`.

**Architecture:** Extend `CVEAuditService` with `strict=True` execution failure reporting, teach `ASTSecurityService` to honor `# nosec` inline suppressions (using `# nosec B108` on its own detector constant line instead of `# noqa: S108`), add `CISecurityGate.run_project_security_scan()` normalizing all three scanners into `CISecurityReport`, wire it into `scripts/validate_all.sh` Step 6 and `.github/workflows/ci.yml`, and replace `MagicMock` in `test_notebooklm_live_probe.py` with real fail-closed `PlaywrightNotebookLMGateway`.

**Tech Stack:** Python 3.11+, `uv`, `pip-audit`, `bandit`, `playwright`, `pytest-bdd`, `bash`, `ty`, `ruff`.

**Spec:** [docs/superpowers/specs/2026-12-13-cap26-production-parity-bdd-sbom-docs-spec.md](../specs/2026-12-13-cap26-production-parity-bdd-sbom-docs-spec.md)

## Global Constraints

- Exclusive `uv` usage (`uv run pytest`, `uv run ty check`, `uv run ruff check .`, `uv run bandit -c pyproject.toml -r src -f json -q`).
- 100% Gherkin BDD: all new tests live in `tests/features/83_validate_all_security_live_gates.feature` and `tests/step_defs/test_83_validate_all_security_live_gates.py`.
- Never use `# noqa: S108` on [ast_security_service.py](../../../src/notebookbridge/services/ast_security_service.py) line 174 (triggers Ruff `RUF100` because `S108` is already ignored for that file in `pyproject.toml`); use `# nosec B108`.
- Preserve `offline_cve_warn_only=True` when `CI` is unset in [scripts/validate_all.sh](../../../scripts/validate_all.sh) so air-gapped local runs warn on network failure without masking real vulnerabilities, while always passing `offline_cve_warn_only=False` in CI.
- Keep [tests/e2e/smoke/test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py) function names/structure intact except updating hardcoded `"v3.0.0"` to dynamic `os.getenv("NOTEBOOKLM_RELEASE_TAG") or f"v{notebookbridge.__version__}"` (Feature 26.2 migrates it to BDD in Wave 3).

## Review Focus

- `CVEAuditService.audit_dependencies(strict=True)` encountering a `SubprocessError` or non-JSON `pip-audit` failure must return an explicit `AUDIT_EXECUTION_ERROR` entry rather than silently returning `[]` -> pinned in Task 1.
- `ASTSecurityService.analyze_code()` scanning a line containing `"/tmp/"` annotated with `# nosec B108` must suppress the S108 self-flag without suppressing unannotated `"/tmp/"` strings -> pinned in Task 1.
- `CISecurityGate.run_project_security_scan(..., offline_cve_warn_only=True)` encountering `AUDIT_EXECUTION_ERROR` must log the warning and still fail if `ASTSecurityService` or `bandit` finds a real HIGH flaw -> pinned in Task 1.
- `test_notebooklm_live_probe.py` executed with `NOTEBOOKLM_LIVE_SMOKE=true` and an empty `NOTEBOOKLM_USER_DATA_DIR` must fail closed (not `pytest.skip`) with `notebookbridge auth` guidance -> pinned in Task 2.
- `test_published_packages_probe.py` must resolve `f"v{notebookbridge.__version__}"` by default and respect `NOTEBOOKLM_RELEASE_TAG` override -> pinned in Task 2.

---

### Task 1: Story 26.3.1 — Real `pip-audit` + `ASTSecurityService` + `bandit` Execution in `CISecurityGate`, `validate_all.sh`, and `ci.yml`

**Files:**
- Modify: [src/notebookbridge/services/cve_audit_service.py](../../../src/notebookbridge/services/cve_audit_service.py) (`audit_dependencies(self, *, strict: bool = False)`)
- Modify: [src/notebookbridge/services/ast_security_service.py](../../../src/notebookbridge/services/ast_security_service.py) (`_ASTSecurityVisitor` `# nosec` support + line 174 `# nosec B108`)
- Modify: [src/notebookbridge/services/ci_security_gate.py](../../../src/notebookbridge/services/ci_security_gate.py) (`run_project_security_scan`)
- Modify: [scripts/validate_all.sh](../../../scripts/validate_all.sh) (Step 6 real scan)
- Modify: [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) (Step 6 strict scan)
- Create: `tests/features/83_validate_all_security_live_gates.feature` (Scenario 1)
- Create: `tests/step_defs/test_83_validate_all_security_live_gates.py` (Scenario 1 bindings)

**Interfaces:**
- Consumes: `CVEAuditService.audit_dependencies`, `ASTSecurityService.run_remediation`, `CISecurityGate.evaluate_vulnerabilities`.
- Produces:
  - `CVEAuditService.audit_dependencies(self, *, strict: bool = False) -> list[dict[str, Any]]`
  - `CISecurityGate.run_project_security_scan(self, target_dir: Path | str = "src", *, run_cve_audit: bool = True, run_ast_scan: bool = True, run_bandit: bool = True, offline_cve_warn_only: bool = False) -> CISecurityReport`

- [ ] **Step 1: Write failing Scenario 1 in `tests/features/83_validate_all_security_live_gates.feature` and `tests/step_defs/test_83_validate_all_security_live_gates.py`**

Verify:
  - `CISecurityGate().run_project_security_scan(target_dir=...)` against clean `src/` passes (`exit_code == 0`).
  - `run_project_security_scan()` fails (`exit_code == 1`) when `CVEAuditService` reports a CVE, or when `ASTSecurityService` / `bandit` detects an unsafe flaw (`subprocess.run(..., shell=True)` in a temp fixture).
  - `CVEAuditService.audit_dependencies(strict=True)` returns `AUDIT_EXECUTION_ERROR` on subprocess/JSON errors, and `offline_cve_warn_only=True` logs warning without passing over AST/bandit errors.
  - `scripts/validate_all.sh` Step 6 and `.github/workflows/ci.yml` invoke `run_project_security_scan` (never zero-arg `evaluate_vulnerabilities()`).

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_83_validate_all_security_live_gates.py -k "bandit" -v`
Expected: FAIL (`AttributeError: 'CISecurityGate' object has no attribute 'run_project_security_scan'`).

- [ ] **Step 3: Implement `strict` CVE audit, `# nosec` AST support, `run_project_security_scan`, and Step 6 / CI wiring**

1. In [cve_audit_service.py](../../../src/notebookbridge/services/cve_audit_service.py), add `*, strict: bool = False` to `audit_dependencies()`; when `strict=True` and subprocess/JSON/non-zero without JSON occurs, return `[{"name": "pip-audit", "version": "0.0.0", "id": "AUDIT_EXECUTION_ERROR", "error": detail}]`.
2. In [ast_security_service.py](../../../src/notebookbridge/services/ast_security_service.py), pass `source_lines = code.splitlines()` into `_ASTSecurityVisitor`, skip emitting a finding when `# nosec` (or `# nosec <RULE_ID>`) appears on that line, and annotate line 174 (`"/tmp/"`, `"/var/tmp/"`) with `# nosec B108`.
3. In [ci_security_gate.py](../../../src/notebookbridge/services/ci_security_gate.py), implement `run_project_security_scan(...)`: run `CVEAuditService().audit_dependencies(strict=True)`, `ASTSecurityService().run_remediation(Path(target_dir), auto_fix=False)`, and `subprocess.run(["uv", "run", "bandit", "-c", "pyproject.toml", "-r", str(target_dir), "-f", "json", "-q"], ...)`; normalize all findings into `evaluate_vulnerabilities(normalized_vulns, raw_log=...)`.
4. Update [scripts/validate_all.sh](../../../scripts/validate_all.sh) Step 6 (`offline_cve_warn_only=(not bool(os.getenv('CI')))`) and [.github/workflows/ci.yml](../../../.github/workflows/ci.yml) (`offline_cve_warn_only=False`).

- [ ] **Step 4: Run tests and live security scan**

Run: `uv run pytest tests/step_defs/test_83_validate_all_security_live_gates.py tests/step_defs/test_64_cve_audit_auto_upgrade.py tests/step_defs/test_65_ast_security_analysis.py tests/step_defs/test_66_ci_security_vulnerability_gate.py -v && uv run python -c "from notebookbridge.services.ci_security_gate import CISecurityGate; r = CISecurityGate().run_project_security_scan(offline_cve_warn_only=True); print(r.metrics); exit(r.exit_code)" && uv run ty check && uv run ruff check .`
Expected: PASS, `exit_code == 0`.

- [ ] **Step 5: Commit**

```bash
git add src/notebookbridge/services/cve_audit_service.py src/notebookbridge/services/ast_security_service.py src/notebookbridge/services/ci_security_gate.py scripts/validate_all.sh .github/workflows/ci.yml tests/features/83_validate_all_security_live_gates.feature tests/step_defs/test_83_validate_all_security_live_gates.py
git commit -m "feat(cap26.3): wire real pip-audit, ASTSecurityService, and bandit scans into CISecurityGate and CI"
```

---

### Task 2: Story 26.3.2 — Unmocked `--live` NotebookLM Canary & Published Package Probes

**Files:**
- Modify: [tests/e2e/smoke/test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py) (remove `MagicMock`, instantiate real `PlaywrightNotebookLMGateway`, fail closed when unauthenticated)
- Modify: [tests/e2e/smoke/test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py) (replace hardcoded `"v3.0.0"` with `NOTEBOOKLM_RELEASE_TAG` / `f"v{notebookbridge.__version__}"`)
- Modify: [scripts/validate_all.sh](../../../scripts/validate_all.sh) (Step 9 `--live` includes `test_published_packages_probe.py` with `NOTEBOOKLM_CHECK_PUBLISHED=true`)
- Modify: `tests/features/83_validate_all_security_live_gates.feature` (Scenarios 2 & 3)
- Modify: `tests/step_defs/test_83_validate_all_security_live_gates.py` (Scenarios 2 & 3 bindings)

**Interfaces:**
- Consumes: `PlaywrightNotebookLMGateway` in [src/notebookbridge/adapters/playwright_gateway.py](../../../src/notebookbridge/adapters/playwright_gateway.py); `notebookbridge.__version__`; `verify_published_assets` in [scripts/verify_published_packages.py](../../../scripts/verify_published_packages.py).
- Produces: Unmocked `--live` canary & published release verification steps in [scripts/validate_all.sh](../../../scripts/validate_all.sh) and [test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py).

- [ ] **Step 1: Append Scenarios 2 & 3 to `tests/features/83_validate_all_security_live_gates.feature` and bindings in `tests/step_defs/test_83_validate_all_security_live_gates.py`**

Verify:
  - AST/source inspection of `tests/e2e/smoke/test_notebooklm_live_probe.py` confirms zero `MagicMock` imports/calls, uses real `PlaywrightNotebookLMGateway`, and fails closed (raises `AssertionError` / `ValidationError` via `pytest.fail` when `NOTEBOOKLM_LIVE_SMOKE=true` and no saved session exists).
  - `tests/e2e/smoke/test_published_packages_probe.py` contains no hardcoded `"v3.0.0"`, resolves `f"v{notebookbridge.__version__}"` (or `NOTEBOOKLM_RELEASE_TAG`), and `scripts/validate_all.sh` `--live` block runs `NOTEBOOKLM_CHECK_PUBLISHED=true` with `tests/e2e/smoke/test_published_packages_probe.py`.

- [ ] **Step 2: Run test to verify it fails**

Run: `uv run pytest tests/step_defs/test_83_validate_all_security_live_gates.py -v`
Expected: FAIL (`MagicMock` still present in `test_notebooklm_live_probe.py` and `"v3.0.0"` hardcoded in `test_published_packages_probe.py`).

- [ ] **Step 3: Remove `MagicMock` from `test_notebooklm_live_probe.py`, parameterize release tag, and update `validate_all.sh` Step 9**

1. In [tests/e2e/smoke/test_notebooklm_live_probe.py](../../../tests/e2e/smoke/test_notebooklm_live_probe.py), remove `MagicMock` import and instantiations; construct `PlaywrightNotebookLMGateway(user_data_dir=Path(os.getenv("NOTEBOOKLM_USER_DATA_DIR", "~/.config/notebooklm/playwright")), headless=True)`; check `if not gateway.has_saved_session(): pytest.fail("... Run 'notebookbridge auth' ...")`; close `gateway.close()` in `finally`.
2. In [tests/e2e/smoke/test_published_packages_probe.py](../../../tests/e2e/smoke/test_published_packages_probe.py), compute `release_tag = os.getenv("NOTEBOOKLM_RELEASE_TAG") or f"v{notebookbridge.__version__}"` instead of `"v3.0.0"`.
3. In [scripts/validate_all.sh](../../../scripts/validate_all.sh) line 38, add `NOTEBOOKLM_CHECK_PUBLISHED=true` and `tests/e2e/smoke/test_published_packages_probe.py`.

- [ ] **Step 4: Run tests and quality checks**

Run: `uv run pytest tests/step_defs/test_83_validate_all_security_live_gates.py tests/e2e/smoke/test_notebooklm_live_probe.py tests/e2e/smoke/test_published_packages_probe.py -v && uv run ty check && uv run ruff check .`
Expected: PASS (live scenarios skip when `NOTEBOOKLM_LIVE_SMOKE` unset, mock/unit scenarios pass, AST & `validate_all.sh` assertions pass).

- [ ] **Step 5: Commit**

```bash
git add tests/e2e/smoke/test_notebooklm_live_probe.py tests/e2e/smoke/test_published_packages_probe.py scripts/validate_all.sh tests/features/83_validate_all_security_live_gates.feature tests/step_defs/test_83_validate_all_security_live_gates.py
git commit -m "feat(cap26.3): remove MagicMock from live probes and add published package check to validate_all --live"
```

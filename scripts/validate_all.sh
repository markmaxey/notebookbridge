#!/usr/bin/env bash
set -euo pipefail

RUN_LIVE=false
if [[ "${1:-}" == "--live" ]] || [[ "${RUN_LIVE_TESTS:-}" == "true" ]]; then
    RUN_LIVE=true
fi

echo "=== 1. Checking Dependencies & Lockfile ==="
uv sync --all-groups

echo "=== 1.5. Auditing Version Synchronization, Documentation Integrity & UX/Flet AST Gate ==="
uv run python scripts/sync_version.py
uv run python scripts/verify_docs_integrity.py
PYTHONIOENCODING=cp1252 uv run python scripts/verify_docs_integrity.py >/dev/null
uv run python scripts/audit_ux_patterns.py
PYTHONIOENCODING=cp1252 uv run python scripts/audit_ux_patterns.py >/dev/null
uv run python scripts/verify_journey_coverage.py --allow-planned
PYTHONIOENCODING=cp1252 uv run python scripts/verify_journey_coverage.py --allow-planned >/dev/null
uv run python scripts/check_case_collisions.py
PYTHONIOENCODING=cp1252 uv run python scripts/check_case_collisions.py >/dev/null

echo "=== 2. Running Ruff Linter ==="
uv run ruff check .

echo "=== 3. Checking Ruff Formatting ==="
uv run ruff format --check .

echo "=== 4. Running Type Checker (ty) ==="
uv run ty check src

echo "=== 5. Running Full Pytest Test Suite (Offline & Mock) ==="
uv run pytest

echo "=== 6. Evaluating CI Security Vulnerability Gate ==="
uv run python -c "import os; from notebookbridge.services.ci_security_gate import CISecurityGate; gate = CISecurityGate(); report = gate.run_project_security_scan(offline_cve_warn_only=(not bool(os.getenv('CI')))); print(report.metrics); (print(report.remediation_log) if (not report.passed or '[WARNING]' in report.remediation_log) else None); exit(report.exit_code)"

echo "=== 7. Validating Mermaid Diagrams in Documentation ==="
if command -v validate-mermaid >/dev/null 2>&1; then
    validate-mermaid README.md docs/architecture/*.md docs/adr/*.md tests/features/README.md tests/features/*/README.md
else
    echo "Info: validate-mermaid (Node.js) not found; pure-Python Mermaid validation already ran in Step 1.5"
fi

echo "=== 8. Verifying Release Assets Probe (Mock Mode) ==="
uv run python scripts/verify_published_packages.py --mock

echo "=== 8.5. Measuring Codebase Logical Lines of Code (LLOC Telemetry) ==="
uv run python scripts/measure_lloc.py

if [ "$RUN_LIVE" = true ]; then
    echo "=== 9. Running Opt-In Zero-PII Live Acceptance & Canary Probes ==="
    NOTEBOOKLM_LIVE_TEST=true NOTEBOOKLM_LIVE_SMOKE=true NOTEBOOKLM_LIVE_MULTI_SOURCE=true NOTEBOOKLM_CHECK_PUBLISHED=true uv run pytest tests/step_defs/e2e/test_live_acceptance.py tests/e2e/smoke/test_notebooklm_live_probe.py tests/e2e/smoke/test_published_packages_probe.py -v --no-cov
fi

echo "=== [OK] All Local Validation Gates Passed Successfully ==="

# Step Definitions: `security_resilience`

Retries, batch checkpoints, session recovery, subprocess guard, CVE audit, and AST security gates.

## Files

| File | Bound Gherkin Feature |
| :--- | :--- |
| [__init__.py](__init__.py) | Package marker |
| [test_ast_security_analysis.py](test_ast_security_analysis.py) | [ast_security_analysis.feature](../../features/security_resilience/ast_security_analysis.feature) |
| [test_checkpoint.py](test_checkpoint.py) | [checkpoint.feature](../../features/security_resilience/checkpoint.feature) |
| [test_ci_security_vulnerability_gate.py](test_ci_security_vulnerability_gate.py) | [ci_security_vulnerability_gate.feature](../../features/security_resilience/ci_security_vulnerability_gate.feature) |
| [test_cross_os_wsl_hardening.py](test_cross_os_wsl_hardening.py) | [cross_os_wsl_hardening.feature](../../features/security_resilience/cross_os_wsl_hardening.feature) |
| [test_cve_audit_auto_upgrade.py](test_cve_audit_auto_upgrade.py) | [cve_audit_auto_upgrade.feature](../../features/security_resilience/cve_audit_auto_upgrade.feature) |
| [test_resilience.py](test_resilience.py) | [resilience.feature](../../features/security_resilience/resilience.feature) |
| [test_session_recovery.py](test_session_recovery.py) | [session_recovery.feature](../../features/security_resilience/session_recovery.feature) |
| [test_subprocess_guard.py](test_subprocess_guard.py) | [subprocess_guard.feature](../../features/security_resilience/subprocess_guard.feature) |

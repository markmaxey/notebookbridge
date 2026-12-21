# Gherkin Features: `security_resilience`

Retries, batch checkpoints, session recovery, subprocess guard, CVE audit, and AST security gates.

## Table of Contents

- [Traceability Diagram](#traceability-diagram)
- [Feature & Step Binding Matrix](#feature--step-binding-matrix)

## Traceability Diagram

```mermaid
flowchart LR
    Dom["security_resilience"]
    Dom --> F0["ast_security_analysis.feature"]
    Dom --> F1["checkpoint.feature"]
    Dom --> F2["ci_security_vulnerability_gate.feature"]
    Dom --> F3["cve_audit_auto_upgrade.feature"]
    Dom --> F4["resilience.feature"]
    Dom --> F5["session_recovery.feature"]
    Dom --> F6["subprocess_guard.feature"]
    Dom --> F7["cross_os_wsl_hardening.feature"]
    Dom --> F8["cap40_browser_runtime_selection.feature"]
    Dom --> F9["auth_google_signin_hardening.feature"]
```

## Feature & Step Binding Matrix

| Feature File | Feature Title | Scenarios | Capability / Feature | Bound Test Module(s) |
| :--- | :--- | :---: | :--- | :--- |
| [ast_security_analysis.feature](ast_security_analysis.feature) | 22.2 AST Code Security Analysis & Remediation Engine | 2 | Capability 22 (22.2), Capability 22 (22.2) | [test_ast_security_analysis.py](../../step_defs/security_resilience/test_ast_security_analysis.py) |
| [checkpoint.feature](checkpoint.feature) | Batch Checkpoint Service | 2 | Capability 1 (1.1), Capability 1 (1.1) | [test_checkpoint.py](../../step_defs/security_resilience/test_checkpoint.py) |
| [ci_security_vulnerability_gate.feature](ci_security_vulnerability_gate.feature) | 22.3 CI Vulnerability Gate & Automated Security Patching Workflow | 2 | Capability 22 (22.3), Capability 22 (22.3) | [test_ci_security_vulnerability_gate.py](../../step_defs/security_resilience/test_ci_security_vulnerability_gate.py) |
| [cve_audit_auto_upgrade.feature](cve_audit_auto_upgrade.feature) | 22.1 Automated Dependency CVE Audit & Auto-Upgrade Build Step | 2 | Capability 22 (22.1), Capability 22 (22.1) | [test_cve_audit_auto_upgrade.py](../../step_defs/security_resilience/test_cve_audit_auto_upgrade.py) |
| [resilience.feature](resilience.feature) | Resilient Execution Engine with Retries | 2 | Capability 1 (1.1), Capability 1 (1.1) | [test_resilience.py](../../step_defs/security_resilience/test_resilience.py) |
| [session_recovery.feature](session_recovery.feature) | Resumable Session Checkpoint & Run Recovery | 3 | Capability 12 (12.6), Capability 12 (12.6) | [test_session_recovery.py](../../step_defs/security_resilience/test_session_recovery.py) |
| [subprocess_guard.feature](subprocess_guard.feature) | Subprocess Execution Guard | 9 | Capability 8 (8.2), Capability 8 (8.2) | [test_subprocess_guard.py](../../step_defs/security_resilience/test_subprocess_guard.py) |
| [cross_os_wsl_hardening.feature](cross_os_wsl_hardening.feature) | 30.3 Cross-Platform, WSL and Windows Resilience Hardening | 4 | Capability 30 (30.3) — Completed | [test_cross_os_wsl_hardening.py](../../step_defs/security_resilience/test_cross_os_wsl_hardening.py) |
| [cap40_browser_runtime_selection.feature](cap40_browser_runtime_selection.feature) | Windows Default Browser Detection and Non-Automated Sign-In | 4 | Capability 40 (40.3) — Planned | *Planned (Stage D)* |
| [auth_google_signin_hardening.feature](auth_google_signin_hardening.feature) | Hardened [Google NotebookLM](https://notebooklm.google.com) Browser Sign-In | 3 | Bugfix (`fix/auth-google-signin`) | [test_auth_google_signin_hardening.py](../../step_defs/security_resilience/test_auth_google_signin_hardening.py) |

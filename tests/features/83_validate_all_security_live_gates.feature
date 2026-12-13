Feature: 26.3 Real Security Gates & Unmocked Live Probes in validate_all.sh

  Scenario: Running validate_all.sh executes real pip-audit and bandit scans through CISecurityGate
    Given CISecurityGate integrated with CVEAuditService and ASTSecurityService plus scripts/validate_all.sh
    When executing CISecurityGate.run_project_security_scan against src/ and inspecting validate_all.sh Step 6
    Then real pip-audit and bandit evaluations should execute and return non-zero exit codes whenever un-remediated high vulnerabilities or AST flaws exist

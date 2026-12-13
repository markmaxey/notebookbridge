Feature: 26.3 Real Security Gates & Unmocked Live Probes in validate_all.sh

  Scenario: Running validate_all.sh executes real pip-audit and bandit scans through CISecurityGate
    Given CISecurityGate integrated with CVEAuditService and ASTSecurityService plus scripts/validate_all.sh
    When executing CISecurityGate.run_project_security_scan against src/ and inspecting validate_all.sh Step 6
    Then real pip-audit and bandit evaluations should execute and return non-zero exit codes whenever un-remediated high vulnerabilities or AST flaws exist

  Scenario: Executing validate_all.sh --live runs unmocked Google NotebookLM canary probes without MagicMock
    Given the live probe module tests/e2e/smoke/test_notebooklm_live_probe.py and scripts/validate_all.sh
    When inspecting live probe execution under NOTEBOOKLM_LIVE_SMOKE=true
    Then test_notebooklm_live_probe.py should instantiate real PlaywrightNotebookLMGateway without MagicMock page factories

  Scenario: Executing validate_all.sh --live includes published release package availability verification
    Given scripts/validate_all.sh and tests/e2e/smoke/test_published_packages_probe.py
    When inspecting --live execution and version resolution in test_published_packages_probe.py
    Then validate_all.sh --live should execute test_published_packages_probe.py using the live package version instead of hardcoded v3.0.0

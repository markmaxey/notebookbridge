Feature: 29.2 Gherkin Domain Organization & Structural Drift Guardrails

  Scenario: All Gherkin feature files and step definitions reside in approved domain subfolders with canonical names
    Given tests/features/, tests/step_defs/, and tests/e2e/ in the repository
    When running audit_gherkin_organization across the test suite
    Then zero .feature files should reside directly under tests/features/ and zero test_*.py files directly under tests/step_defs/
    And every .feature file should reside in one of the 9 approved domain subfolders using canonical snake_case naming

  Scenario: Every non-E2E domain feature file has a strict 1-to-1 step definition module without cross-file test imports
    Given all domain feature files outside tests/features/e2e/ and all modules under tests/step_defs/
    When inspecting pytest-bdd scenarios() bindings and AST imports across tests/step_defs/
    Then each non-E2E feature file should bind to exactly one tests/step_defs/<domain>/test_<topic>.py module
    And no test_*.py module should import another test_*.py module

  Scenario: Adding or deleting a test file without updating traceability or placing files at root fails CI guardrails
    Given a temporary repository where a new unorganized tests/features/foo.feature or unbound test file is added or a mapped feature is deleted
    When executing run_all_checks against the temporary repository
    Then the structural guardrail check should fail with non-zero errors explaining how to restore domain parity

  Scenario: Planned WSJF feature files pass Docs-Only Review PR checks before step definitions exist
    Given a temporary repository with a Feature marked Planned in docs/adr/0009-wsjf-feature-prioritization-matrix.md and a matching .feature file without a step definition yet
    When executing audit_gherkin_organization against the temporary repository
    Then the Planned feature file should be exempted from requiring a bound step definition module until implementation

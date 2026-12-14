Feature: 29.3 Capability, Feature & Gherkin Traceability Verification

  Scenario: Every Capability and Feature in active and archived WSJF ADRs maps to documented Gherkin feature files
    Given docs/adr/0009-wsjf-feature-prioritization-matrix.md, docs/archive/wsjf/completed-capabilities.md, and tests/features/README.md
    When running audit_traceability_atlas across the repository
    Then every active and completed Feature with BDD coverage should resolve to existing domain .feature and test_*.py paths in tests/features/README.md

  Scenario: Traceability diagrams in Scenarios View and tests/features/README.md validate with validate-mermaid
    Given docs/architecture/8_Scenarios_View.md and all domain README.md Mermaid diagrams under tests/features/
    When running audit_mermaid_syntax across active documentation
    Then every Mermaid diagram block should pass structural syntax checks without parse errors

  Scenario: Removing or renaming a mapped feature file without updating traceability fails verification
    Given a temporary repository where a mapped .feature file is deleted without updating tests/features/README.md
    When executing audit_traceability_atlas against the temporary repository
    Then the audit should fail identifying the stale traceability reference

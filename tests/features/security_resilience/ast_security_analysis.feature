Feature: 22.2 AST Code Security Analysis & Remediation Engine

  Scenario: Static AST security check detects unsafe file permission patterns
    Given a python source file containing an unsafe temporary file or permission pattern
    When the AST security analyzer runs with bandit and ruff S rules
    Then the security flaw is identified and flagged with AST line numbers

  Scenario: Auto-fixing remediable AST security warnings in pre-commit and CI
    Given a codebase with fixable security warnings
    When the AST remediation engine runs in auto-fix mode
    Then the fixable security warnings are automatically repaired
    And the security audit passes with zero high-severity findings

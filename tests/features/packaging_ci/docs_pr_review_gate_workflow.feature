Feature: 29.4 Pre-Implementation Docs-Only GitHub PR Review Gate

  Scenario: Stage C workflow documentation mandates a Docs-Only Review PR before Stage D implementation
    Given AGENTS.md and docs/adr/0015-docs-navigation-gherkin-taxonomy-and-pr-review-gate.md
    When auditing Stage C and Stage D workflow documentation
    Then the workflow should require opening a Docs-Only Review PR containing specs, architecture diagrams, plans, and planned .feature files
    And the workflow should mandate halting Stage D implementation until human GitHub PR approval and merge

  Scenario: Docs-Only Review PR artifact bundle passes offline CI doc, TOC, Mermaid, and Planned-feature checks
    Given .github/workflows/ci.yml and scripts/validate_all.sh
    When inspecting CI and local validation steps for docs-only and feature branches
    Then both scripts/validate_all.sh and .github/workflows/ci.yml should execute verify_docs_integrity.py offline without external Node.js dependencies

  Scenario: Small fix branches without architecture or new feature additions are exempt from Docs-Only PR gating
    Given AGENTS.md Stage C Docs-Only PR rules and ADR 0015 exemption clauses
    When evaluating workflow requirements for small fix/<slug> bugfixes that do not modify docs/architecture/ or add new Capabilities or Features
    Then small fix branches should be explicitly exempted from requiring a separate Docs-Only Review PR

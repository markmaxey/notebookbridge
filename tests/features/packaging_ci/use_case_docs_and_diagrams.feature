Feature: 32.5 High-Level README and Separate Diagrammed GUI and CLI Use-Case Guides
  As a NotebookBridge user or contributor
  I want a concise high-level README linking to dedicated GUI and CLI use-case guides with Mermaid diagrams
  So that desktop users and CLI automation users can immediately follow their own clear workflows

  Scenario: Separate GUI and CLI use-case guides include Mermaid flow diagrams and parameter sequences
    Given root README.md, docs/USE_CASES_GUI.md, and docs/USE_CASES_CLI.md
    When running documentation integrity and Mermaid syntax validation
    Then root README.md remains high-level linking into docs/, and both use-case guides render valid Mermaid flow/sequence diagrams, parameter tables, and links to Tier 1 E2E .feature specs

  Scenario: Traceability matrix and relationship diagram map every Capability to driving use cases
    Given docs/USE_CASE_TRACEABILITY.md and GUI HelpLinker topic mappings
    When verifying Capability 0-32 traceability and GUI guide button anchors
    Then every Capability maps cleanly to its driving use cases and every GUI "[? Guide]" anchor resolves to a valid documentation section

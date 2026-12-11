Feature: 16.3 Single-Notebook Resource Compaction Engine

  Scenario: Compacting single notebook resources to eliminate paragraph redundancy and optimize capacity
    Given an existing notebook "Research Vault" with uncompacted source documents containing layout noise and duplicate paragraphs
    When single-notebook compaction is executed
    Then web boilerplate noise and duplicate paragraphs across sources should be stripped
    And the remaining content should be re-bundled into capacity-optimized consolidated sources
    And updated consolidated sources should be synced to target notebook via TargetProvider

  Scenario: Creating local timestamped archive backup prior to notebook compaction
    Given an existing notebook "Legal Briefs" with 5 source documents
    When notebook compaction is executed
    Then a local timestamped backup of original Markdown sources should be created in the local archive directory
    And before any remote source deletion or update occurs

  Scenario: Dry-run compaction preview of single notebook resources
    Given an existing notebook "Tech Specs"
    When single-notebook compaction is executed with dry-run mode enabled
    Then estimated word count savings and bundle count reduction stats should be generated
    And no remote notebook modification or state store updates should occur

  Scenario: Compacting a notebook whose resources are already fully optimal
    Given an existing notebook "Optimal Notebook" whose sources contain zero boilerplate or redundancy
    When single-notebook compaction is executed
    Then the engine should report zero compaction changes needed
    And existing target notebook sources should remain untouched

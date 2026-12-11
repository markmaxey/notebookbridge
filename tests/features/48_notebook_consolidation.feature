Feature: 16.1 Multi-Notebook Consolidation & Compaction

  Scenario: Merging multiple source notebooks into a new target notebook with compaction
    Given two source notebooks "Notebook Alpha" and "Notebook Beta" with existing source documents
    When multi-notebook consolidation is executed targeting new notebook "Merged Knowledge Vault"
    Then target notebook "Merged Knowledge Vault" should be created in TargetProvider
    And consolidated source bundles from both notebooks should be deduplicated, compacted, and uploaded
    And original sources from both notebooks should be preserved locally

  Scenario: Merging multiple source notebooks into an existing target notebook
    Given source notebooks "Notebook Gamma" and "Notebook Delta" and existing target notebook "Master Notebook"
    When multi-notebook consolidation is executed targeting existing notebook "Master Notebook"
    Then consolidated documents from "Notebook Gamma" and "Notebook Delta" should be merged into "Master Notebook"
    And paragraph-level redundancies across source notebooks should be pruned during compaction

  Scenario: Dry-run preview of multi-notebook merge and compaction stats
    Given source notebooks "Notebook Epsilon" and "Notebook Zeta"
    When multi-notebook consolidation is executed with dry-run mode enabled
    Then projected word count savings, bundle count reduction, and deduplication statistics should be returned
    And no remote notebook or local state repository should be mutated

  Scenario: Handling empty source notebooks during multi-notebook consolidation
    Given empty source notebooks "Notebook Empty 1" and "Notebook Empty 2"
    When multi-notebook consolidation is executed targeting "Target Notebook"
    Then a consolidation error or empty payload notification should be returned gracefully

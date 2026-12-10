Feature: Multi-Mode Consolidation Engine

  Scenario: Consolidation mode CONSOLIDATE_ONLY ignores remote network documents and packages local cached documents
    Given a list of documents containing 2 local documents and 2 remote HTTP documents
    When ConsolidationService processes the documents in CONSOLIDATE_ONLY mode
    Then only local documents should be consolidated into the output bundles

  Scenario: Consolidation mode FILL_CAPACITY truncates raw documents to target capacity
    Given a list of 10 source documents
    When ConsolidationService processes the documents in FILL_CAPACITY mode with target capacity 3
    Then the resulting output bundles should contain at most 3 source documents total

  Scenario: Consolidation mode FULL_SYNC processes all provided local and remote documents
    Given a list of documents containing 2 local documents and 2 remote HTTP documents
    When ConsolidationService processes the documents in FULL_SYNC mode
    Then all 4 source documents should be processed into the output bundles

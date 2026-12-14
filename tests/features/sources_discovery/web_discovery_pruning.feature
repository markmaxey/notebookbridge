Feature: Layer 13 Web Resource Discovery & Logical Redundancy Pruning

  Scenario: Discover candidate web resources and filter by similarity threshold
    Given a list of processed source documents on topic "Machine Learning"
    When candidate web resources are discovered with auto-approval threshold 0.80
    Then candidates above 0.80 similarity should be auto-approved
    And lower similarity candidates should be marked for manual checklist approval

  Scenario: Prune near-duplicate documents
    Given a collection of documents containing two near-identical articles
    When near-duplicate pruning is executed with max similarity threshold 0.85
    Then the redundant duplicate document should be pruned

  Scenario: Deduplicate repeated paragraphs across documents
    Given a document containing repeated copyright notices and identical paragraphs
    When paragraph deduplication is applied
    Then duplicate paragraphs should be stripped while preserving unique body text

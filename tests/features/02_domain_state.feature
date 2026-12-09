Feature: Ingestion State Tracking Aggregate
  Scenario: Tracking source sync status in IngestionState
    Given an empty IngestionState aggregate
    When a source "doc_001" is registered with hash "abc123hash" and NotebookLM ID "nlm_99"
    Then the state should record "doc_001" as present
    And the state should confirm "doc_001" is synced for hash "abc123hash"
    And the state should confirm "doc_001" is not synced for modified hash "different_hash"

  Scenario: Normalizing uppercase content hashes in state coercion
    Given an empty IngestionState aggregate
    When a source "doc_002" is registered with uppercase hash "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA" and NotebookLM ID "nlm_100"
    Then the state should confirm "doc_002" is synced for hash "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"

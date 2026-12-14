Feature: Cross-Run Source Content Deduplication
  Scenario: Detecting duplicate documents across ingestion runs
    Given an IngestionState with recorded payload hashes
    And a new SourceDocument with matching payload hash
    When the DeduplicationService checks the document
    Then the document should be identified as a duplicate

  Scenario: Detecting duplicate documents by URL
    Given an IngestionState with recorded source URL
    And a new SourceDocument with matching source URL
    When the DeduplicationService checks the document
    Then the document should be identified as a duplicate

  Scenario: Allowing unique document content
    Given an IngestionState with recorded payload hashes
    And a new SourceDocument with unique payload hash and URL
    When the DeduplicationService checks the document
    Then the document should not be identified as a duplicate

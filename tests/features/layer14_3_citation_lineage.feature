Feature: Feature 14.3 Source Lineage & Citation Verification Graph
  As a NotebookBridge user or automated pipeline
  I want to verify transcript claims against original source document lineage
  So that I can ensure Audio Overview statements are grounded in source content.

  Scenario: Verify audio transcript citations against source document lineage graph
    Given a downloaded audio transcript with claims for notebook "Bible Research"
    And canonical source documents stored in the notebook archive
    When the system builds the citation lineage graph for the transcript
    Then each transcript segment is mapped to one or more source document chunks
    And a confidence score between 0.0 and 1.0 is computed for each citation link
    And unanchored claims are flagged with an unanchored status warning

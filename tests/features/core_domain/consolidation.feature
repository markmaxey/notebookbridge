Feature: Consolidation Domain Service
  Scenario: Bundling multiple source documents into a single consolidated source
    Given a list of 2 source documents for notebook "Bible"
    When ConsolidationService processes the documents with max word cap 500000
    Then a single ConsolidatedSource bundle should be created
    And the bundle content should contain headers for both documents
    And the bundle composite hash should be non-empty

  Scenario: Splitting documents when word count cap is exceeded
    Given a source document exceeding 500000 words
    When ConsolidationService processes the document
    Then multiple ConsolidatedSource bundles should be produced

  Scenario: Handling empty document list
    Given an empty list of source documents
    When ConsolidationService processes the documents
    Then no ConsolidatedSource bundles should be produced

  Scenario: Validating max word cap bounds
    Given a list of 1 source document for notebook "Test"
    When ConsolidationService processes the documents with invalid max word cap 0
    Then a ConsolidationError should be raised

  Scenario: Validating default max word cap constructor bounds
    Given an attempt to instantiate ConsolidationService with invalid default max words 0
    Then a ConsolidationError should be raised

  Scenario: Ensuring every consolidated bundle respects the word count cap strictly
    Given a source document with 200 words and title "A Very Long Multi Word Technical Specification Title For Testing Chunking Overhead"
    When ConsolidationService processes the documents with max word cap 30
    Then every produced ConsolidatedSource bundle should have word count less than or equal to 30

  Scenario: Preventing bundle ID collisions for notebooks with similar titles
    Given two notebooks titled "AI & ML" and "AI / ML"
    When ConsolidationService processes documents for both notebooks
    Then the generated bundle IDs should be distinct

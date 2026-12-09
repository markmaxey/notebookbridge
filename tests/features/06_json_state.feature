Feature: Atomic State Store JSON Repository
  Scenario: Persisting IngestionState atomically to state.json
    Given a JsonStateRepository targeting a temporary state file
    When an IngestionState with entry "doc_100" is saved
    Then the state file should exist on disk
    And loading the repository should restore entry "doc_100"
    And loading the repository should preserve the content hash for entry "doc_100"

  Scenario: Loading state repository when file does not exist
    Given a JsonStateRepository targeting a non-existent file
    When loading the repository
    Then an empty IngestionState aggregate should be returned

  Scenario: Overwriting and updating existing state atomically
    Given a JsonStateRepository targeting a temporary state file
    When an IngestionState with entry "doc_100" is saved
    And an updated IngestionState with entries "doc_100" and "doc_200" is saved
    Then loading the repository should restore entry "doc_100"
    And loading the repository should restore entry "doc_200"

  Scenario: Recovering gracefully from corrupted or empty state file
    Given a JsonStateRepository targeting a corrupted state file
    When loading the repository
    Then an empty IngestionState aggregate should be returned

  Scenario: Default file path initialization and Protocol compliance
    Given a JsonStateRepository created with default settings
    Then it should satisfy the StateRepository protocol
    And target the default "state.json" file path

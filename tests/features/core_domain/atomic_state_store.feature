Feature: Atomic File Persistence State Store
  Scenario: Writing state safely using atomic file replacement
    Given an AtomicJsonStateRepository targeting "test_state.json"
    When state updates are committed to the repository
    Then the target file "test_state.json" should be created atomically without residual temporary files
    And reading the state back should reflect all committed updates

  Scenario: AtomicJsonStateRepository satisfies StateRepository protocol with default path
    Given a default AtomicJsonStateRepository instance
    When checking protocol conformance and default file_path
    Then it should implement StateRepository and default to "state.json"

  Scenario: Loading from a non-existent state file returns an empty IngestionState
    Given an AtomicJsonStateRepository targeting a non-existent file "missing.json"
    When loading state from the repository
    Then it should return an empty IngestionState with zero entries

  Scenario: Loading from a corrupt JSON state file raises StateError
    Given a corrupt JSON file "corrupt.json" targeted by AtomicJsonStateRepository
    When attempting to load the corrupt state file
    Then it should raise StateError indicating invalid JSON

  Scenario: Save failure during fsync cleans up temporary files without creating state file
    Given an AtomicJsonStateRepository targeting "fail_state.json" with fsync failing
    When attempting to save an IngestionState
    Then an OSError should be raised and no target or temporary files should remain

  Scenario: Save failure during atomic replace cleans up temporary files without creating state file
    Given an AtomicJsonStateRepository targeting "fail_replace.json" with Path.replace failing
    When attempting to save an IngestionState
    Then an OSError should be raised and no target or temporary files should remain

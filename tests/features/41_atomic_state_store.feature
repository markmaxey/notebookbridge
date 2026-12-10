Feature: Atomic File Persistence State Store
  Scenario: Writing state safely using atomic file replacement
    Given an AtomicJsonStateRepository targeting "test_state.json"
    When state updates are committed to the repository
    Then the target file "test_state.json" should be created atomically without residual temporary files
    And reading the state back should reflect all committed updates

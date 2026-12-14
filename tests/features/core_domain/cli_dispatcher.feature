Feature: NotebookLM CLI Dispatcher
  Scenario: Executing the CLI help command
    Given the CLI arguments ["--help"]
    When main() is executed
    Then the return exit code should be 0

  Scenario: Executing the CLI without arguments
    Given the CLI arguments []
    When main() is executed
    Then the return exit code should be 0

  Scenario: Executing the test-health subcommand with healthy environment
    Given the CLI arguments ["test-health", "--path", ".", "--min-disk-gb", "0.001"]
    When main() is executed
    Then the return exit code should be 0

  Scenario: Executing the test-health subcommand when disk check fails
    Given the CLI arguments ["test-health", "--min-disk-gb", "999999999.0"]
    When main() is executed
    Then the return exit code should be 1

  Scenario: Executing the consolidate subcommand with default arguments
    Given the CLI arguments ["consolidate"]
    When main() is executed
    Then the return exit code should be 0

  Scenario: Executing the consolidate subcommand with a source file
    Given a source file containing valid document JSON
    And the CLI arguments for consolidate with that source file
    When main() is executed
    Then the return exit code should be 0

  Scenario: Executing the sync-state subcommand to inspect state
    Given the CLI arguments for sync-state targeting a temporary state file
    When main() is executed
    Then the return exit code should be 0

  Scenario: Executing the sync-state subcommand to register an entry
    Given the CLI arguments to register source "doc1" in a temporary state file
    When main() is executed
    Then the return exit code should be 0

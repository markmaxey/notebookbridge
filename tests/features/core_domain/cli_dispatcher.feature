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

  Scenario: Importing notebookbridge.cli defers heavy adapters and GUI modules
    Given a fresh Python subprocess importing notebookbridge.cli
    When sys.modules is inspected before running subcommands
    Then heavy modules httpx, bs4, playwright, and flet are not loaded

  Scenario: Executing consolidate with --ingestion-mode dry_run
    Given a source file containing valid document JSON
    And the CLI arguments for consolidate with --ingestion-mode dry_run
    When main() is executed
    Then the return exit code should be 0

  Scenario: Remote NotebookLM pull fails fast when non-TTY and unauthenticated
    Given a non-TTY stdin and unauthenticated NotebookLM profile
    And the CLI arguments for pull targeting notebooklm
    When main() is executed
    Then the return exit code should be 1
    And stderr should contain "[ERROR] Google NotebookLM session not authenticated." and "[NEXT STEP] Run 'notebookbridge auth' to sign in."

  Scenario: Remote NotebookLM pull prompts JIT sign-in when TTY and unauthenticated
    Given a TTY stdin and unauthenticated NotebookLM profile where user declines JIT sign-in
    And the CLI arguments for pull targeting notebooklm
    When main() is executed
    Then the return exit code should be 1
    And the interactive JIT sign-in prompt was shown

  Scenario: Remote NotebookLM pull handles missing browser runtime when TTY user accepts JIT sign-in
    Given a TTY stdin and unauthenticated NotebookLM profile where user accepts JIT sign-in with missing browser runtime
    And the CLI arguments for pull targeting notebooklm
    When main() is executed
    Then the return exit code should be 1
    And stderr should contain "[ERROR]" and "[NEXT STEP] Install Microsoft Edge, Google Chrome, or run 'playwright install chromium'."

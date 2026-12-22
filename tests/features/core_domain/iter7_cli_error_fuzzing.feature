Feature: Iteration 7 CLI error fuzzing and resilience
  As a NotebookBridge CLI user on Linux and Windows cp1252
  I want malformed inputs, bad paths, stdin EOF, broken pipes, and bug-reporter edge cases handled cleanly
  So that user errors never emit raw tracebacks or corrupted output

  Scenario: Consolidate rejects deeply nested JSON source file without RecursionError
    Given a temporary file containing deeply nested JSON arrays
    When I run CLI "consolidate --source-file {deep_json}"
    Then the CLI exits with code 1
    And stderr contains "[ERROR]"

  Scenario: Consolidate rejects deeply nested JSON bookmarks file without RecursionError
    Given a temporary file containing deeply nested JSON arrays
    When I run CLI "consolidate --bookmarks {deep_json}"
    Then the CLI exits with code 1
    And stderr contains "[ERROR]"

  Scenario: Consolidate handles non-list skipped_unextractable JSON field safely
    Given a source JSON file with an integer skipped_unextractable field
    When I run CLI "consolidate --source-file {bad_unext_json}"
    Then the CLI exits with code 0

  Scenario: Consolidate handles zero and negative max-words cleanly
    Given a valid markdown source file
    When I run CLI "consolidate --source-file {source_md} --max-words 0"
    Then the CLI exits with code 1
    And stderr contains "[ERROR]"

  Scenario: Consolidate handles file-as-directory workspace-dir on to-disk export
    Given a valid markdown source file
    And a regular file used as a directory path
    When I run CLI "consolidate --source-file {source_md} --to-disk --workspace-dir {file_as_dir}"
    Then the CLI exits with code 1
    And stderr contains "[ERROR]"

  Scenario: Sync-state rejects deeply nested JSON state file without RecursionError
    Given a temporary file containing deeply nested JSON arrays
    When I run CLI "sync-state --state-file {deep_json}"
    Then the CLI exits with code 1
    And stderr contains "[ERROR]"

  Scenario: Watch rejects deeply nested JSON watchlist file without RecursionError
    Given a temporary file containing deeply nested JSON arrays
    When I run CLI "watch --list --watchlist-file {deep_json}"
    Then the CLI exits with code 1
    And stderr contains "Watchlist operation failed"

  Scenario: Test-health rejects NaN min-disk-gb cleanly
    When I run CLI "test-health --min-disk-gb nan"
    Then the CLI exits with code 1
    And stderr contains "Health check failed"

  Scenario: Merge handles file-as-directory workspace-dir on to-disk export
    Given two valid markdown source files
    And a regular file used as a directory path
    When I run CLI "merge --source {source_md_1} --source {source_md_2} --dest iter7-nb --to-disk --workspace-dir {file_as_dir}"
    Then the CLI exits with code 1
    And stderr contains "[ERROR]"

  Scenario: Backup handles file-as-directory backup-dir and vault-dir cleanly
    Given a valid markdown source file
    And a regular file used as a directory path
    When I run CLI "backup --notebook iter7-nb --source-file {source_md} --backup-dir {file_as_dir}"
    Then the CLI exits with code 1
    And stderr contains "[ERROR]"

  Scenario: Backup handles file-as-directory vault-dir during Obsidian export
    Given a valid markdown source file
    And a regular file used as a directory path
    When I run CLI "backup --notebook iter7-nb --source-file {source_md} --backup-dir {backup_dir} --to-obsidian --vault-dir {file_as_dir}"
    Then the CLI exits with code 1
    And stderr contains "[ERROR]"

  Scenario: JIT NotebookLM auth prompt handles stdin EOF cleanly
    Given a TTY stdin that raises EOFError
    When I invoke the JIT NotebookLM auth prompt
    Then the prompt returns False
    And stderr contains "stdin EOF"

  Scenario: Main CLI handles BrokenPipeError cleanly without traceback
    Given a CLI handler that raises BrokenPipeError on stdout write
    When I run CLI "bug-report --error broken-pipe-test"
    Then the CLI exits with code 0

  Scenario: Library list JSON output stays ASCII-only under cp1252
    Given a workspace containing a markdown file with a non-ASCII title
    When I run CLI "library list --workspace-dir {ws_dir} --state-dir {state_dir} --json"
    Then the CLI exits with code 0
    And stdout is strictly ASCII JSON

  Scenario: Bug reporter submit rejects invalid repository slugs
    When I call submit_github_issue with repo "--evil/flag"
    Then submission returns failure mentioning invalid repository slug
    And gh subprocess is not invoked

  Scenario: Bug reporter submit decodes subprocess output as UTF-8 with replacement
    When I call submit_github_issue with a mocked gh runner
    Then subprocess is invoked with UTF-8 replace decoding

  Scenario: Bug reporter URL truncation does not leave partial percent-encoding
    When I build a GitHub issue URL with a long non-ASCII title
    Then the URL length is at most MAX_ISSUE_URL_CHARS
    And the URL does not end with a truncated percent sequence

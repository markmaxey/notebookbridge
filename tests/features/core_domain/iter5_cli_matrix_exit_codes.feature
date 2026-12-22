@domain_core @iter5_ws5
Feature: Complete CLI subcommand matrix and exit-code parity

  Every CLI subcommand must respond deterministically to --help, invalid arguments,
  --json, --dry-run, missing/corrupt paths, and strict cp1252 stdout/stderr without
  raw tracebacks or UnicodeEncodeError.

  Scenario Outline: Every subcommand help exits zero with ASCII-only stdout and no traceback
    When I invoke the CLI with "<args>"
    Then the CLI exits with code 0
    And stdout is ASCII-only without traceback

    Examples:
      | args                     |
      | --help                   |
      | test-health --help       |
      | health --help            |
      | library --help           |
      | library list --help      |
      | library prune --help     |
      | library delete --help    |
      | library reconcile --help |
      | consolidate --help       |
      | sync-state --help        |
      | bug-report --help        |
      | extract-notebook --help  |
      | gui --help               |
      | web-dashboard --help     |
      | auth --help              |
      | watch --help             |
      | setup --help             |
      | recommend --help         |
      | merge --help             |
      | backup --help            |
      | pull --help              |

  Scenario Outline: Unknown commands, unknown flags, and missing required arguments exit non-zero cleanly
    When I invoke the CLI with "<args>"
    Then the CLI exits with code 2
    And stderr is ASCII-only without traceback

    Examples:
      | args                   |
      | does-not-exist         |
      | health --bogus-flag    |
      | merge --source a.md    |
      | backup --source-file a |
      | pull --target obsidian |
      | library prune --notebook n1 |
      | library delete         |

  Scenario: Library without subcommand exits non-zero cleanly
    When I invoke the CLI with "library"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Health JSON output is valid standalone JSON
    When I run health CLI with --json in a temporary workspace
    Then the CLI exits with code 0 or 1
    And stdout is valid ASCII-only JSON

  Scenario: Library list JSON output is valid standalone JSON
    When I run library list CLI with --json in a temporary workspace
    Then the CLI exits with code 0
    And stdout is valid ASCII-only JSON

  Scenario: Recommend JSON output is valid standalone JSON
    When I run recommend CLI with --topic "quantum computing" and --json
    Then the CLI exits with code 0
    And stdout is valid ASCII-only JSON

  Scenario: Consolidate dry-run does not mutate workspace filesystem
    When I run consolidate CLI with --ingestion-mode dry_run and --to-disk
    Then the CLI exits with code 0
    And no files were created in the target workspace

  Scenario: Merge dry-run does not mutate workspace filesystem
    When I run merge CLI with --dry-run and --to-disk
    Then the CLI exits with code 0
    And no files were created in the target workspace

  Scenario: Sync-state with corrupt JSON file exits 1 cleanly
    Given a corrupt JSON file named "state.json"
    When I run sync-state CLI with --state-file pointing to "state.json"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Sync-state with directory path exits 1 cleanly
    Given a directory named "state_dir"
    When I run sync-state CLI with --state-file pointing to "state_dir"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Consolidate with missing source file exits 1 cleanly
    When I run consolidate CLI with --source-file pointing to missing "nope.json"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Consolidate with corrupt JSON source file exits 1 cleanly
    Given a corrupt JSON file named "bad_src.json"
    When I run consolidate CLI with --source-file pointing to "bad_src.json"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Consolidate with directory passed as source file exits 1 cleanly
    Given a directory named "src_dir"
    When I run consolidate CLI with --source-file pointing to "src_dir"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Consolidate with corrupt JSON bookmarks file exits 1 cleanly
    Given a corrupt JSON file named "bookmarks.json"
    When I run consolidate CLI with --bookmarks pointing to "bookmarks.json"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Consolidate replace-in-place without confirm exits 1 cleanly
    When I invoke the CLI with "consolidate --compact --replace-in-place"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Consolidate to-disk with corrupt config.json exits 1 cleanly
    Given a corrupt JSON config file set via NOTEBOOKBRIDGE_CONFIG_PATH
    When I run consolidate CLI with --to-disk and a valid source file
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Recommend with missing arguments exits 1 cleanly
    When I invoke the CLI with "recommend"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Recommend with directory passed as source file exits 1 cleanly
    Given a directory named "rec_dir"
    When I run recommend CLI with --source-file pointing to "rec_dir"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Merge with fewer than two sources exits 1 cleanly
    When I invoke the CLI with "merge --source only_one.md --dest combined"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Merge with non-existent source exits 1 cleanly
    When I run merge CLI with two missing sources
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Backup with neither source-dir nor source-file exits 1 cleanly
    When I invoke the CLI with "backup --notebook nb1"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Backup with file passed as source-dir exits 1 cleanly
    Given a valid text file named "plain.txt"
    When I run backup CLI with --source-dir pointing to "plain.txt"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Backup with directory passed as source-file exits 1 cleanly
    Given a directory named "backup_src_dir"
    When I run backup CLI with --source-file pointing to "backup_src_dir"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Watch with corrupt JSON watchlist file exits 1 cleanly
    Given a corrupt JSON file named "watchlist.json"
    When I run watch CLI with --watchlist-file pointing to "watchlist.json" and --list
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Watch with directory passed as watchlist file exits 1 cleanly
    Given a directory named "wl_dir"
    When I run watch CLI with --watchlist-file pointing to "wl_dir" and --list
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Setup show with corrupt config.json exits 1 cleanly
    Given a corrupt JSON file named "config.json"
    When I run setup CLI with --show and --config-path pointing to "config.json"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Setup with regular file passed as workspace-dir exits 1 cleanly
    Given a valid text file named "not_a_dir.txt"
    When I run setup CLI with --workspace-dir pointing to "not_a_dir.txt"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Bug-report with directory passed as --out exits 1 cleanly
    Given a directory named "out_dir"
    When I run bug-report CLI with --out pointing to "out_dir"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Bug-report with directory passed as --output-zip exits 1 cleanly
    Given a directory named "zip_dir"
    When I run bug-report CLI with --output-zip pointing to "zip_dir"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Extract-notebook with regular file passed as output-dir exits 1 cleanly
    Given a valid text file named "extract_blocker.txt"
    When I run extract-notebook CLI with --output-dir pointing to "extract_blocker.txt"
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Pull with unknown backend exits 1 cleanly
    When I run pull CLI with --target unknown_backend and --source src1
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Library prune with unknown target backend exits 1 cleanly
    When I run library prune CLI with --target-type unknown_backend
    Then the CLI exits with code 1
    And stderr is ASCII-only without traceback

  Scenario: Strict cp1252 stdout handles unicode paths across CLI commands
    When I run test-health, consolidate dry-run, extract-notebook, and watch under strict cp1252
    Then none of those commands raised UnicodeEncodeError
    And all captured stdout streams are ASCII-only

  Scenario: Bug-report CLI defaults cleanly on missing inputs and redacts secrets to --out
    When I run bug-report CLI with empty args and then with secrets and --out
    Then the default bug-report exits 0 with ASCII-only stdout
    And the exported bug-report file redacts API keys, cookies, and emails

  Scenario: create_bug_report does not leak a partial API key crossing the 50-char title slice
    When I call create_bug_report with an API key spanning past character 50 of error_message
    Then the generated GitHub issue URL does not contain any raw key prefix

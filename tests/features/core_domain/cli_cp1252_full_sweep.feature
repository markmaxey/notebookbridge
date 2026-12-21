Feature: Full CLI cp1252 Sweep and Unescaped Print Audit

  Scenario: CLI health handles Unicode directories safely under cp1252
    Given a temporary Unicode workspace directory
    When I run the CLI "health" command in both text and JSON modes under cp1252
    Then every subprocess exits with code 0
    And every subprocess output contains no UnicodeEncodeError and is strictly ASCII-safe

  Scenario: CLI setup saves and displays Unicode paths and profile names safely under cp1252
    Given a temporary Unicode workspace directory
    When I run the CLI "setup" command with Unicode profile and directories under cp1252
    Then the subprocess exits with code 0
    And stdout and stderr contain no UnicodeEncodeError and are strictly ASCII-safe

  Scenario: CLI setup reports non-writable Unicode directories safely under cp1252
    Given a regular file at a Unicode path used as a setup directory
    When I run the CLI "setup" command pointing to the non-writable Unicode path under cp1252
    Then the subprocess exits with code 1
    And stdout and stderr contain no UnicodeEncodeError and are strictly ASCII-safe

  Scenario: CLI setup reports corrupt config.json at Unicode path safely under cp1252
    Given a corrupt config.json file at a Unicode path
    When I run the CLI "setup --show" command for the corrupt config under cp1252
    Then the subprocess exits with code 1
    And stdout and stderr contain no UnicodeEncodeError and are strictly ASCII-safe

  Scenario: CLI bug-report dry-run prints Unicode message and traceback safely under cp1252
    Given a Unicode stress error message and traceback
    When I run the CLI "bug-report" dry-run command under cp1252
    Then the subprocess exits with code 0
    And stdout and stderr contain no UnicodeEncodeError and are strictly ASCII-safe

  Scenario: CLI sync-state saves Unicode source ID safely under cp1252
    Given a state file path containing Unicode characters
    When I run the CLI "sync-state" command with a Unicode source ID under cp1252
    Then the subprocess exits with code 0
    And stdout and stderr contain no UnicodeEncodeError and are strictly ASCII-safe

  Scenario: CLI recommend reports missing Unicode source file safely under cp1252
    Given a missing source file path containing Unicode characters
    When I run the CLI "recommend --source-file" command under cp1252
    Then the subprocess exits with code 1
    And stdout and stderr contain no UnicodeEncodeError and are strictly ASCII-safe

  Scenario: CLI recommend handles Unicode topic safely under cp1252
    Given a Unicode stress topic string
    When I run the CLI "recommend --topic" command under cp1252
    Then the subprocess exits with code 0
    And stdout and stderr contain no UnicodeEncodeError and are strictly ASCII-safe

  Scenario: CLI library reconcile and delete handle Unicode inputs safely under cp1252
    Given a temporary Unicode workspace directory
    When I run CLI "library reconcile" and "library delete" with Unicode source ID under cp1252
    Then every subprocess exits with code 0
    And every subprocess output contains no UnicodeEncodeError and is strictly ASCII-safe

  Scenario: CLI merge reports missing Unicode sources safely under cp1252
    Given two missing merge source paths containing Unicode characters
    When I run the CLI "merge --dry-run" command under cp1252
    Then the subprocess exits with code 1
    And stdout and stderr contain no UnicodeEncodeError and are strictly ASCII-safe

  Scenario: CLI backup reports missing Unicode source file safely under cp1252
    Given a missing backup source file path containing Unicode characters
    When I run the CLI "backup" command with a Unicode notebook name under cp1252
    Then the subprocess exits with code 1
    And stdout and stderr contain no UnicodeEncodeError and are strictly ASCII-safe

  Scenario: CLI watch adds, lists, and reports missing Unicode entries safely under cp1252
    Given a watchlist file path containing Unicode characters
    When I run CLI "watch" add, list, and missing remove with Unicode inputs under cp1252
    Then the watch add and list subprocesses exit with code 0 and missing remove exits with code 1
    And every subprocess output contains no UnicodeEncodeError and is strictly ASCII-safe

  Scenario: CLI invalid subcommand exits cleanly without UnicodeEncodeError under cp1252
    Given a Unicode stress string as an invalid subcommand
    When I invoke the CLI with the invalid Unicode subcommand under cp1252
    Then the subprocess exits with code 2
    And stdout and stderr contain no UnicodeEncodeError

  Scenario: Static AST audit ensures CLI exception prints use ASCII-safe escaping
    Given the CLI source files under "src/notebookbridge/cli/"
    When I inspect all print calls via Python AST for unescaped exception interpolations
    Then zero print calls directly interpolate exception variables without _ascii_safe

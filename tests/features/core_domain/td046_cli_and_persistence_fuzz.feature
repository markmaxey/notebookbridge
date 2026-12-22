Feature: TD-046 CLI Error Handling and Persistence Fuzz Matrix

  Scenario: CLI library list returns exit code 1 with diagnostic stderr on corrupt sync_ledger.json
    Given a workspace with a corrupt sync_ledger.json file
    When I invoke the CLI library list handler
    Then the CLI exit code should be 1
    And stderr should mention sync ledger corruption

  Scenario: GUI StateError error catalog message references sync_ledger.json
    Given the GUI error catalog entry for StateError
    When I inspect its user guidance message
    Then the guidance message should mention "sync_ledger.json"

  Scenario: AppConfigStore rejects truncated and empty JSON with StateError
    Given an AppConfigStore targeting a temporary config.json
    When loading truncated JSON or empty file payloads
    Then every payload should raise StateError

  Scenario: AppConfigStore safely falls back on non-object JSON and malformed field types
    Given an AppConfigStore targeting a temporary config.json
    When loading non-object JSON roots and wrong field types including bool for int
    Then every payload should return a valid AppConfig without unhandled errors

  Scenario: AppConfigStore handles PermissionError on read and write
    Given an AppConfigStore targeting a temporary config.json
    When PermissionError occurs during read or write operations
    Then config read returns default and write raises PermissionError cleanly

  Scenario: SyncLedgerService rejects truncated and empty JSON with StateError
    Given a SyncLedgerService targeting a temporary state directory
    When loading truncated JSON or empty file payloads in sync_ledger.json
    Then every payload should raise StateError

  Scenario: SyncLedgerService handles non-object root JSON without unhandled AttributeError
    Given a SyncLedgerService targeting a temporary state directory
    When loading non-object JSON roots in sync_ledger.json
    Then every payload should raise StateError or return an empty ledger without AttributeError

  Scenario: SyncLedgerService handles malformed entries and bundles containers
    Given a SyncLedgerService targeting a temporary state directory
    When loading sync_ledger.json with non-object entries or bundles containers
    Then every payload should raise StateError or return an empty ledger without AttributeError

  Scenario: SyncLedgerService handles invalid nested numeric and bool types
    Given a SyncLedgerService targeting a temporary state directory
    When loading sync_ledger.json with invalid nested field types
    Then every payload should raise StateError or coerce safely without TypeError or ValueError

  Scenario: SyncLedgerService handles PermissionError on read and write
    Given a SyncLedgerService targeting a temporary state directory
    When PermissionError occurs during ledger read or write operations
    Then ledger read returns empty and write raises PermissionError cleanly

  Scenario: AtomicJsonStateRepository rejects truncated and empty JSON with StateError
    Given an AtomicJsonStateRepository targeting a temporary state.json
    When loading truncated JSON or empty file payloads in state.json
    Then every payload should raise StateError

  Scenario: AtomicJsonStateRepository handles non-object root and entries
    Given an AtomicJsonStateRepository targeting a temporary state.json
    When loading non-object root JSON or non-object entries in state.json
    Then every payload should raise StateError or return an empty state without AttributeError

  Scenario: AtomicJsonStateRepository handles PermissionError on read and write
    Given an AtomicJsonStateRepository targeting a temporary state.json
    When PermissionError occurs during state read or write operations
    Then state read raises StateError and write raises PermissionError cleanly

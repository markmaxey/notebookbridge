@security_resilience @persistence @locking
Feature: Iteration 8 Persistence Decoding Hardening and Cross-Process Ledger Locking

  Scenario: JsonStateRepository rejects deeply nested JSON without RecursionError
    Given a temporary JsonStateRepository with deeply nested JSON
    When load is called on the JsonStateRepository
    Then a StateError is raised and no RecursionError leaks

  Scenario: AtomicJsonStateRepository rejects deeply nested JSON without RecursionError
    Given a temporary AtomicJsonStateRepository with deeply nested JSON
    When load is called on the AtomicJsonStateRepository
    Then a StateError is raised and no RecursionError leaks

  Scenario: AtomicWatchlistRepository rejects deeply nested JSON without RecursionError
    Given a temporary AtomicWatchlistRepository with deeply nested JSON
    When load_entries is called on the AtomicWatchlistRepository
    Then a StateError is raised and no RecursionError leaks

  Scenario: SyncLedgerService rejects deeply nested JSON without RecursionError
    Given a temporary SyncLedgerService with deeply nested JSON
    When load_ledger is called on the SyncLedgerService
    Then a StateError is raised and no RecursionError leaks

  Scenario: Persistence stores reject NaN and Infinity JSON tokens with StateError
    Given temporary persistence stores seeded with NaN, Infinity, and -Infinity tokens
    When every store loads the non-standard JSON payload
    Then every store raises StateError for each non-standard constant

  Scenario: AtomicWatchlistRepository load_baseline rejects non-UTF-8 bytes with StateError
    Given an AtomicWatchlistRepository with a non-UTF-8 baseline snapshot
    When load_baseline is called for that entry
    Then a StateError is raised and no UnicodeDecodeError leaks

  Scenario: SyncLedgerService rejects a directory at sync_ledger.json with StateError
    Given a SyncLedgerService where sync_ledger.json is a directory
    When load_ledger is called on the SyncLedgerService
    Then a StateError is raised describing the directory path

  Scenario: SyncLedgerService parse_ledger_int wraps OverflowError as StateError
    Given a float infinity value for a ledger integer field
    When _parse_ledger_int parses the value
    Then a StateError is raised and no OverflowError leaks

  Scenario: SyncLedgerService preserves all commits across separate instances in threads
    Given a shared temporary ledger directory
    When 8 threads using distinct SyncLedgerService instances each commit 10 entries
    Then all 80 entries and 80 audit records persist without loss

  Scenario: SyncLedgerService preserves all commits across concurrent subprocesses
    Given a shared temporary ledger directory
    When 4 subprocesses each commit 10 entries with distinct SyncLedgerService instances
    Then all 40 entries and 40 audit records persist without loss

  Scenario: SyncLedgerService times out when the advisory file lock is held externally
    Given a shared temporary ledger directory with its lock file held exclusively
    When _ledger_lock is acquired with a short timeout
    Then a TimeoutError is raised cleanly

  Scenario: Persistence saves leave no stray temp files when atomic replacement fails
    Given temporary persistence stores configured to fail during file replacement
    When each store attempts to save valid state
    Then each save propagates the OSError and leaves zero temp files

  Scenario: Windows lock initialization tolerates concurrent EACCES on first byte write
    Given a simulated Windows zero-byte lock descriptor whose initial byte write raises EACCES
    When _lock_fd_exclusive acquires the lock
    Then the lock acquisition completes cleanly without leaking PermissionError

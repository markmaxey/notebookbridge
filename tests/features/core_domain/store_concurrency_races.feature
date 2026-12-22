Feature: Store and ledger concurrency safety
  As a NotebookBridge user running parallel ingestion and GUI workers
  I want state, watchlist, ledger, and source-library stores to be thread-safe
  So that concurrent access never causes lost updates, torn reads, temp-file collisions, or deadlocks

  Scenario: SyncLedgerService concurrent commit_export_mapping preserves all entries and bundles
    Given a fresh SyncLedgerService workspace
    When 16 threads concurrently commit distinct export mappings behind a barrier
    Then the persisted ledger contains all 16 entries and 16 bundles
    And no residual temporary files remain in the ledger directory

  Scenario: SyncLedgerService concurrent mark and clear pending delete preserve sibling bundles
    Given a SyncLedgerService seeded with 12 bundles
    When 6 threads mark bundles pending delete and 6 threads clear sibling bundles behind a barrier
    Then all 6 marked bundles remain pending delete and all 6 cleared bundles are removed

  Scenario: SyncLedgerService cold-start load_ledger and commit_export_mapping do not lose commits
    Given a fresh SyncLedgerService workspace with a legacy state.json file
    When 6 threads call load_ledger and 6 threads commit new export mappings behind a barrier
    Then the persisted ledger retains both the migrated legacy entry and all 6 newly committed entries

  Scenario: SyncLedgerService concurrent append_audit writes complete valid JSONL records
    Given a fresh SyncLedgerService workspace
    When 16 threads each append 20 audit records concurrently behind a barrier
    Then the audit log contains 320 valid JSONL records with no corrupted lines

  Scenario: AtomicJsonStateRepository concurrent writers and readers never see torn JSON
    Given an AtomicJsonStateRepository targeting "state.json"
    When 8 writer threads and 8 reader threads hammer the repository behind a barrier
    Then no reader observes torn JSON or unhandled exceptions
    And no residual temporary files remain next to the state file

  Scenario: JsonStateRepository concurrent writers and readers never see torn JSON
    Given a JsonStateRepository targeting "state.json"
    When 8 writer threads and 8 reader threads hammer the repository behind a barrier
    Then no reader observes torn JSON or unhandled exceptions
    And no residual temporary files remain next to the state file

  Scenario: AtomicWatchlistRepository concurrent upserts, removes, reads, and baselines are thread-safe
    Given an AtomicWatchlistRepository targeting "watchlist.json"
    When 12 threads concurrently upsert, remove, read entries, and write baselines behind a barrier
    Then the watchlist completes without deadlock and retains all expected entries
    And all persisted baseline snapshots match valid written content

  Scenario: SourceLibraryService concurrent index_workspace and cache eviction raise no errors
    Given a SourceLibraryService workspace with 20 markdown documents
    When 12 threads concurrently call index_workspace while files are added and deleted behind a barrier
    Then no thread raises RuntimeError, KeyError, or any unhandled exception

  Scenario: SourceLibraryService concurrent write_source and resolve_blob_document never observe torn blobs
    Given a SourceLibraryService workspace
    When 8 writer threads repeatedly overwrite the same source while 8 reader threads resolve its blob
    Then every resolved document matches a complete valid payload and no unhandled exception occurs

  Scenario: SourceLibraryService concurrent tombstone_and_vacuum tolerates already-deleted blobs
    Given a SourceLibraryService workspace containing a tombstoned CAS blob
    When 8 threads concurrently call tombstone_and_vacuum behind a barrier
    Then no thread raises FileNotFoundError and the tombstoned blob is removed exactly once

  Scenario: atomic_replace_with_retry holds path lock across backoff to prevent Windows PermissionError starvation
    Given a target file protected by a simulated Windows scanner lock on replace
    When 8 threads concurrently call atomic_replace_with_retry with short backoff delays
    Then all 8 threads succeed without raising PermissionError

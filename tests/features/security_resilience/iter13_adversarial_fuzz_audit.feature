Feature: Iteration 13 adversarial fuzz audit hardening for WS-5 services

  Scenario: PayloadCache evicts digest-mismatched JSON cache envelope on disk
    Given a PayloadCache backed by a temporary directory
    When a JSON cache file is poisoned with a mismatched digest envelope
    Then reading that entry returns a cache miss and removes the poisoned file

  Scenario: PreflightValidator rejects boolean min_disk_gb and handles null-byte paths
    Given a PreflightValidator instance
    When I pass boolean min_disk_gb values or a path with an embedded null byte
    Then boolean min_disk_gb raises ValidationError and null-byte path returns invalid

  Scenario: PreflightValidator rejects invalid session health timeout values
    Given a PreflightValidator instance
    When I call check_session_health with NaN, non-positive, or boolean timeouts
    Then each invalid timeout raises ValidationError

  Scenario: WatchlistMonitorService rejects control characters in HTTP target URIs
    Given a WatchlistMonitorService with a temporary repository
    When I register an HTTP watchlist entry containing CRLF control characters
    Then registration raises ValidationError

  Scenario: WatchlistMonitorService blocks symlink escapes and catches null-byte local paths
    Given a WatchlistMonitorService monitoring a local directory with an escaping symlink
    When I read local content for the directory and for a null-byte path
    Then the escaping symlink target is excluded and the null-byte path returns an error

  Scenario: SourceLibraryService blocks traversal hashes during tombstone_and_vacuum
    Given a workspace with a file outside the CAS blobs directory and a traversal ledger hash
    When I run tombstone_and_vacuum for the malicious source ID
    Then the outside file remains intact and is not deleted

  Scenario: SourceLibraryService skips symlinks during legacy notebook migration
    Given a legacy notebooks directory containing a symlink to an outside markdown file
    When I run migrate_legacy_notebook_dirs
    Then the symlinked file is not migrated and the outside file remains intact

  Scenario: SourceLibraryService sorts extreme ISO timestamps without OverflowError
    Given library entries containing extreme boundary ISO timestamps
    When I filter and sort by original_timestamp
    Then sorting succeeds without raising OverflowError

  Scenario: NotebookSyncCoordinator blocks sibling path traversal and unreadable UTF-8 files
    Given a workspace with an outside secret file and an invalid UTF-8 sibling file
    When I resolve surviving siblings using traversal IDs and the corrupt filename
    Then traversal IDs are rejected and invalid UTF-8 returns None without crashing

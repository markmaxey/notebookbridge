Feature: Cap 41 CLI cp1252, SourceLibrary Cache/Dates and Coordinator Isolation Matrix

  Scenario: CLI library list prints Unicode titles and paths safely under cp1252
    Given a workspace containing a markdown source with Unicode title, source ID, and filename
    When I run the CLI "library list" command in a subprocess with PYTHONIOENCODING=cp1252
    Then the subprocess exits with code 0
    And stdout and stderr contain no UnicodeEncodeError and are strictly ASCII-safe

  Scenario: CLI library list json outputs ASCII-safe JSON for Unicode titles and paths under cp1252
    Given a workspace containing a markdown source with Unicode title, source ID, and filename
    When I run the CLI "library list --json" command in a subprocess with PYTHONIOENCODING=cp1252
    Then the subprocess exits with code 0
    And stdout and stderr contain no UnicodeEncodeError and are strictly ASCII-safe
    And the JSON output preserves the exact Unicode title

  Scenario: CLI library prune emits ASCII-safe errors for Unicode notebook names and source IDs under cp1252
    Given an empty library workspace directory
    When I run the CLI "library prune" with Unicode notebook and source ID under PYTHONIOENCODING=cp1252
    Then the subprocess exits with code 1
    And stdout and stderr contain no UnicodeEncodeError and are strictly ASCII-safe

  Scenario: CLI library list emits ASCII-safe error on corrupt ledger at Unicode path under cp1252
    Given a workspace at a Unicode path with a corrupt sync_ledger.json file
    When I run the CLI "library list" command in a subprocess with PYTHONIOENCODING=cp1252
    Then the subprocess exits with code 1
    And stdout and stderr contain no UnicodeEncodeError and are strictly ASCII-safe
    And stderr mentions sync ledger

  Scenario: CLI main prints library list safely to strict cp1252 TextIOWrapper streams
    Given a workspace containing a markdown source with Unicode title, source ID, and filename
    When I invoke CLI main for library list with strict cp1252 TextIOWrapper stdout and stderr
    Then the in-process CLI exit code is 0
    And the strict cp1252 streams decode to strictly ASCII-safe output

  Scenario: SourceLibraryService invalidates cache on same-size rewrite with new mtime_ns
    Given a SourceLibraryService and workspace with an indexed markdown source
    When the source is rewritten with identical byte length and a newer mtime_ns
    Then re-indexing returns the updated title and a different content hash

  Scenario: SourceLibraryService evicts deleted files from index cache
    Given a SourceLibraryService and workspace with two indexed markdown sources
    When one markdown source is deleted from disk and the workspace is re-indexed
    Then the deleted source is absent from both results and internal cache

  Scenario: SourceLibraryService handles corrupt YAML frontmatter without crashing
    Given a SourceLibraryService and workspace with a markdown source containing corrupt YAML frontmatter
    When the workspace is indexed
    Then the source entry falls back to its filename stem and accurate body word count

  Scenario: SourceLibraryService skips symlinked markdown files during workspace indexing
    Given a SourceLibraryService and workspace with a real markdown file and a symlinked external markdown file
    When the workspace is indexed
    Then only the real markdown file is indexed and the symlink is skipped

  Scenario: SourceLibraryService filters naive and timezone-aware ISO-8601 dates accurately
    Given a SourceLibraryService and entries with UTC, positive offset, negative offset, and naive timestamps
    When filtering with timezone-aware original dates and naive processed dates
    Then only matching chronological entries are returned without TypeError

  Scenario: SourceLibraryService validates inverted date ranges across timezone offsets
    Given a SourceLibraryService and an empty entry list
    When validating inverted naive, inverted cross-offset, and valid cross-offset date ranges
    Then truly inverted ranges raise ValidationError and chronologically valid cross-offset ranges succeed

  Scenario: Coordinator delete_local_sources propagates partial PermissionError failures in failed_paths
    Given a NotebookSyncCoordinator with two local source files and matching ledger entries
    When deleting both files where one raises PermissionError on unlink
    Then the succeeded file is deleted and marked locally_deleted while the failed file is recorded in failed_paths

  Scenario: Coordinator delete_local_sources captures vacuum OSError into failed_paths
    Given a NotebookSyncCoordinator with one local source file and a matching ledger entry
    When tombstone_and_vacuum raises OSError during local deletion
    Then the deleted file path is captured in failed_paths and tombstoned_blobs is empty

  Scenario: Coordinator execute_merge isolates partial remote failure without corrupting ledger
    Given a NotebookSyncCoordinator with an existing ledger entry for an unrelated notebook
    When execute_merge fails during remote upload_document
    Then the remote failure propagates and the unrelated notebook ledger entry remains intact

  Scenario: Coordinator execute_compaction isolates cross-notebook sources and preserves unrelated ledger entries on failure
    Given a NotebookSyncCoordinator with workspace sessions for two notebooks and an unrelated ledger entry
    When compacting a third notebook with no session docs and failing compaction on the first notebook
    Then the third notebook receives zero leaked documents and the unrelated ledger entry remains intact

  Scenario: Coordinator isolates cross-notebook slug collisions during remove_sources_from_notebook
    Given a NotebookSyncCoordinator with identical source_id entries across two distinct notebooks
    When remove_sources_from_notebook removes that source from only the first notebook
    Then only the first notebook entry and remote source are removed while the second notebook remains intact

@security_resilience @disk_fault @partial_io
Feature: Disk fault, partial I/O, and corruption resilience
  Storage, cache, checkpoint, cloud sync, and extractor modules must preserve
  prior valid state, clean up orphan temp files, and fail cleanly when disk
  faults, permission errors, torn JSON, or truncated inputs occur.

  Scenario: PayloadCache preserves prior JSON entry and cleans temp files on ENOSPC
    Given a PayloadCache with an existing valid JSON entry on disk
    When saving a new payload fails with ENOSPC during fsync
    Then the PayloadCache write raises an OSError with ENOSPC
    And the prior valid JSON cache file remains intact
    And no orphan temp files remain in the cache directory

  Scenario: PayloadCache preserves prior binary entry and cleans temp files on failing os.replace
    Given a PayloadCache with an existing valid binary entry on disk
    When saving a replacement binary payload fails during os.replace
    Then the PayloadCache write raises an OSError
    And the prior valid binary cache file remains intact
    And no orphan temp files remain in the cache directory

  Scenario: PayloadCache handles binary garbage in a JSON cache file without crashing
    Given a PayloadCache containing binary garbage in a digest JSON file
    When looking up that digest in the PayloadCache
    Then the lookup returns a cache miss without raising UnicodeDecodeError

  Scenario: PayloadCache handles truncated torn JSON in a cache file as a miss
    Given a PayloadCache containing truncated JSON in a digest JSON file
    When looking up that digest in the PayloadCache
    Then the lookup returns a cache miss without raising

  Scenario: CloudSyncGateway preserves prior synced file on ENOSPC during copy
    Given a CloudSyncGateway with an existing valid synced file in the target directory
    When syncing an updated archive file fails with ENOSPC during fsync
    Then the cloud sync raises an OSError with ENOSPC
    And the prior synced file remains intact
    And no orphan temp files remain in the cloud target directory

  Scenario: CloudSyncGateway cleans temp files when os.replace fails
    Given a CloudSyncGateway with an existing valid synced file in the target directory
    When syncing an updated archive file fails during os.replace
    Then the cloud sync raises an OSError
    And the prior synced file remains intact
    And no orphan temp files remain in the cloud target directory

  Scenario: CloudDriveBrowserService preserves prior target file on failing atomic write
    Given a target download file containing valid prior data
    When CloudDriveBrowserService writes updated bytes and os.replace fails
    Then the download write raises an OSError
    And the prior download file remains intact
    And no orphan temp files remain in the download directory

  Scenario: CloudDriveBrowserService skips unreadable child entry during local folder listing
    Given a local cloud sync directory with one readable file and one unreadable entry
    When CloudDriveBrowserService lists the local folder
    Then the listing succeeds and includes the readable file

  Scenario: CheckpointService rolls back in-memory entry when repo.save fails with stop_on_error false
    Given a CheckpointService processing two documents where the first save fails with ENOSPC
    When process_batch runs with stop_on_error set to false
    Then only the second document is persisted in the repository
    And the batch reports one success and one error

  Scenario: AtomicJsonStateRepository cleans temp files on failing fsync and rejects torn JSON
    Given an AtomicJsonStateRepository with an existing valid state file
    When saving updated state fails during os.fsync
    Then the state save raises an OSError
    And the prior state file remains valid and readable
    And no orphan temp files remain next to the state file

  Scenario: Document parsers raise DocumentCorruptedError on zero-byte and truncated binary files
    Given zero-byte and truncated PDF, DOCX, PPTX, and XLSX input files
    When each corresponding parser parses its corrupted file
    Then every parser raises DocumentCorruptedError

  Scenario: Document parsers handle unreadable file permissions cleanly
    Given a document path whose read fails with PermissionError
    When TextParser and HTMLParserStrategy attempt to parse the path
    Then both parsers raise DocumentCorruptedError wrapping PermissionError

  Scenario: MediaTranscriptExtractor handles truncated XML, RSS, and JSON payloads cleanly
    Given truncated timedtext XML, podcast RSS XML, and podcast JSON transcript payloads
    When MediaTranscriptExtractor parses each truncated payload
    Then empty results are returned without raising unhandled exceptions

  Scenario: Read-only parent directory EACCES fails cleanly without silent data loss
    Given a PayloadCache and CloudSyncGateway whose target write raises EACCES
    When writing a cache entry and syncing an archive
    Then both operations raise PermissionError without leaving orphan temp files

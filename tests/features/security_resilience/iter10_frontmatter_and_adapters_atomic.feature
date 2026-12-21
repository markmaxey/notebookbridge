@security_resilience @persistence @windows_parity
Feature: Iteration 10 Frontmatter Edge Cases, Atomic Replace Retry, and Scheduler Validation

  Scenario: OSSchedulerAdapter macOS plist install retries transient PermissionError on replace
    Given an OSSchedulerAdapter targeting darwin with a temporary home directory
    When install_schedule encounters two transient PermissionError failures on replace
    Then the launchd plist is written cleanly with zero stray temp files

  Scenario: Playwright gateway atomic byte write retries transient PermissionError on replace
    Given a destination path for playwright_gateway _atomic_write_bytes
    When playwright _atomic_write_bytes encounters two transient PermissionError failures
    Then the destination file contains the expected bytes with zero stray temp files

  Scenario: SourceLibraryService atomic writes retry transient PermissionError on replace
    Given target paths for SourceLibraryService atomic text and byte writes
    When both atomic writes encounter two transient PermissionError failures
    Then both target files contain the expected content with zero stray temp files

  Scenario: SourceLibraryService split_frontmatter tolerates trailing whitespace on opening fence
    Given markdown documents with spaces or tabs after the opening frontmatter fence
    When SourceLibraryService.split_frontmatter parses each whitespace-fence document
    Then the frontmatter dict and body text are parsed accurately

  Scenario: SourceLibraryService split_frontmatter preserves plain text wrapped in horizontal rules
    Given a markdown document with plain text between two horizontal rules
    When SourceLibraryService.split_frontmatter parses the horizontal rule document
    Then an empty dict and the full original raw text are returned

  Scenario: SourceLibraryService resolve_blob_document handles non-dict meta JSON gracefully
    Given a workspace containing CAS blobs with array JSON and null metadata sidecars
    When SourceLibraryService.resolve_blob_document loads both blobs
    Then the array sidecar returns None and the null metadata sidecar returns a document

  Scenario: TrayScheduler rejects infinite interval_seconds on initialization
    Given a positive infinity interval value
    When a TrayScheduler is initialized with that interval
    Then ValueError is raised

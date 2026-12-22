Feature: Iteration 10 Security Auth and Atomic Replace Audit

  Scenario: Compaction atomic text write retries on transient PermissionError
    Given a temporary directory for atomic file writes
    When compaction writes text atomically with one transient PermissionError
    Then the target file contains the expected text
    And no leftover temp files remain

  Scenario: Payload cache atomic byte write retries on transient PermissionError
    Given a temporary directory for atomic file writes
    When payload cache writes bytes atomically with one transient PermissionError
    Then the target binary file contains the expected bytes
    And no leftover temp files remain

  Scenario: Watchlist monitor atomic text write retries on transient PermissionError
    Given a temporary directory for atomic file writes
    When watchlist monitor writes text atomically with one transient PermissionError
    Then the target file contains the expected text
    And no leftover temp files remain

  Scenario: Session recovery persist retries on transient PermissionError and cleans up on failure
    Given a temporary directory for atomic file writes
    When session recovery persists a checkpoint with one transient PermissionError
    Then the checkpoint file is written and readable
    And when session recovery persists and write fails it leaves no temp files

  Scenario: Audio downloader urllib download uses atomic replace with retry
    Given a temporary directory for atomic file writes
    When audio downloader downloads bytes with one transient PermissionError
    Then the target binary file contains the expected bytes
    And no leftover temp files remain

  Scenario: Auth session storage state file uses owner-only permissions on POSIX
    Given an auth session manager with a temporary base directory
    When authenticated navigation writes storage_state.json
    Then the saved storage_state.json has owner-only permissions on POSIX

  Scenario: Auth exception messages redact tokens and PII
    Given an auth session manager with a temporary base directory
    When an authentication exception contains a bearer token and email
    Then the returned status message redacts the token and email

  Scenario: IMAP failure messages redact password and embedded tokens
    Given an auth session manager with a temporary base directory
    When IMAP login fails with the password and an embedded API key
    Then the returned status message redacts the password and API key

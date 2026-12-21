@security_resilience @persistence @windows_parity
Feature: Iteration 9 Adapter Atomic Replace Retry, Watchlist BOM, and Webhook JSON Parity

  Scenario: JsonStateRepository retries transient PermissionError during atomic save
    Given a temporary JsonStateRepository configured to fail twice with PermissionError on replace
    When save is called with valid IngestionState
    Then the state file is saved cleanly after retries with zero stray temp files

  Scenario: JsonStateRepository cleans up temp files when PermissionError persists
    Given a temporary JsonStateRepository configured to always fail with PermissionError on replace
    When save is called with valid IngestionState
    Then PermissionError is raised and zero stray temp files remain

  Scenario: CloudSyncGateway atomic copy retries transient PermissionError and cleans up on failure
    Given a source file and destination path for CloudSyncGateway atomic copy
    When _atomic_copy_file encounters two transient PermissionError failures
    Then the destination file matches the source bytes with zero stray temp files

  Scenario: CloudDriveBrowserService atomic write retries transient PermissionError
    Given a target path for CloudDriveBrowserService atomic byte write
    When _atomic_write_bytes encounters two transient PermissionError failures
    Then the target file contains the expected bytes with zero stray temp files

  Scenario: CloudDriveBrowserService atomic copy retries transient PermissionError
    Given a source file and target path for CloudDriveBrowserService atomic copy
    When _atomic_copy_file encounters two transient PermissionError failures
    Then the target file matches the source bytes with zero stray temp files

  Scenario: AtomicWatchlistRepository load_entries reads UTF-8 JSON with BOM
    Given an AtomicWatchlistRepository whose JSON file starts with a UTF-8 BOM
    When load_entries is called on the AtomicWatchlistRepository
    Then the watchlist entry is loaded without StateError

  Scenario: WebhookRelayHub rejects NaN and Infinity payloads before HTTP dispatch
    Given a WebhookRelayHub with a mock HTTP client and a non-standard float payload
    When dispatch_to_endpoint is called with the payload
    Then dispatch fails fast with zero attempts and no HTTP call is made

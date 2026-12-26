Feature: 44.2 Daily GitHub Releases Update Checker

  Scenario: Detect newer semver release once per day using injected clock and HTTP client
    Given an update checker with an injected clock and HTTP client returning latest tag "v4.1.0" for current version "4.0.0"
    When checking for updates twice within the same 24-hour window
    Then the first check queries the GitHub Releases API and reports update "4.1.0" as available
    And the second check within 24 hours reuses the cached check result without calling the HTTP client
    And advancing the injected clock past 24 hours triggers a fresh GitHub Releases API request

  Scenario: Ignore equal or downgrade releases and handle offline or 403 rate-limited responses
    Given an update checker configured for current version "4.0.0"
    When the GitHub Releases API returns equal version "v4.0.0", older version "v3.12.1", HTTP 403 rate limit, corrupt JSON, or a network offline error
    Then no upgrade offer is surfaced to the user
    And the checker returns a non-fatal status without crashing or corrupting persisted "update_state.json"

  Scenario: Reject downloaded installer when SHA-256 checksum mismatches or file is truncated
    Given an available release asset with expected SHA-256 digest in the release checksum manifest
    When the downloaded ".msi" bytes have a mismatched SHA-256 digest or are truncated mid-transfer
    Then the update checker rejects the artifact and deletes the unverified partial file
    And no installer process is launched

  Scenario: Construct Windows msiexec /passive upgrade command only after SHA-256 verification
    Given a downloaded ".msi" installer whose computed SHA-256 matches the expected release digest
    When requesting the Windows in-place upgrade launch command
    Then the checker returns the command tokens for "msiexec /i <verified-path> /passive"
    And attempting to construct the launch command for an unverified artifact raises a verification error

  Scenario: Surface non-blocking update-available banner in the status-bar footer
    Given a desktop NotebookBridgeUniversalApp wired with an update checker reporting newer version "v9.9.9"
    When the app checks for updates in the status-bar footer
    Then the footer retains the current version badge and displays the visible "Update v9.9.9" button
    And a subsequent failing update check does not crash or raise an exception

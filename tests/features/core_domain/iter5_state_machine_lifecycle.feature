Feature: Iteration 5 Multi-Step State Machine and Lifecycle Transitions
  As a NotebookBridge maintainer
  I want multi-step state machine and lifecycle sequences exercised across stores, services, and wizards
  So that transition invariants, rollback, persistence, concurrency, and expiry bugs are caught and fixed

  Scenario: Watchlist entry add pause resume update remove re-add and poll clears stale baseline
    Given a fresh watchlist repository and monitor service with a controlled HTTP source
    When I run the watchlist add pause resume update remove and re-add lifecycle
    Then the re-added entry poll should report NEW with no stale baseline content

  Scenario: Watchlist summarize_and_notify does not resurrect a removed entry
    Given a fresh watchlist repository and monitor service with a controlled HTTP source
    When I poll a watchlist entry remove it and then call summarize_and_notify
    Then the removed watchlist entry should not be resurrected in the repository

  Scenario: Watchlist store deduplicates identical URIs and rejects corrupt JSON
    Given a fresh watchlist repository and monitor service with a controlled HTTP source
    When I register the same URI twice and then corrupt the watchlist file
    Then the duplicate URI should map to a single entry and corrupt JSON should raise StateError

  Scenario: Sync ledger commit pending delete replace clear double-clear and re-record lifecycle
    Given a fresh sync ledger service on a temporary state directory
    When I run the sync ledger commit pending delete replace clear and re-record lifecycle
    Then ledger counts linkages and audit records should remain consistent after every reload

  Scenario: Sync ledger rejects non-UTF-8 bytes with StateError and skips malformed entry values
    Given a fresh sync ledger service on a temporary state directory
    When I load a non-UTF-8 sync ledger file and a ledger with a non-dict entry value
    Then non-UTF-8 should raise StateError and malformed non-dict entries should be skipped

  Scenario: Sync ledger mark_pending_delete for unknown bundle leaves existing bundles intact
    Given a fresh sync ledger service on a temporary state directory
    When I commit one bundle and mark an unknown bundle as pending delete
    Then the existing bundle should remain active and not pending delete

  Scenario: Bookmark wizard full forward back modify selection complete and double-submit lifecycle
    Given a fresh visual setup wizard with sample HTML bookmarks
    When I run the full forward back modify selection complete and double-submit lifecycle
    Then the wizard should enforce validation keep selections consistent and avoid duplicate queued URLs

  Scenario: Bookmark wizard direct step jump still validates against synced base step
    Given a fresh visual setup wizard with sample HTML bookmarks
    When I jump directly to ACCOUNT_CREDENTIALS without syncing and advance with invalid email
    Then the wizard should reject advancing and record a validation error

  Scenario: Auth session authenticate validate revoke revalidate reauth and clock-advance expiry lifecycle
    Given a fresh AuthSessionManager with an isolated temporary base directory
    When I run authenticate revoke revalidate reauth and clock-advance expiry transitions
    Then revoked and expired transitions should never report connected status

  Scenario: Auth session cancel_active_auth reports cancelled instead of connected
    Given a fresh AuthSessionManager with an isolated temporary base directory
    When I launch a system browser sign-in and call cancel_active_auth mid-flight
    Then the sign-in outcome should be cancelled and provider status should not be connected

  Scenario: Auth session concurrent authenticate respects single-flight guard and releases slot
    Given a fresh AuthSessionManager with an isolated temporary base directory
    When two threads call authenticate_browser_provider concurrently and disconnect runs afterward
    Then only one sign-in should succeed the slot should be released and disconnect should revoke access

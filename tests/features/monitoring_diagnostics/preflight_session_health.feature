Feature: Fast Preflight Session Health Checker & System Tray Warning
  As a NotebookBridge user
  I want fast HTTP preflight health checks for Google NotebookLM sessions and desktop system tray warnings on auth expiry
  So that batch jobs do not fail silently or stall on invalid credentials.

  Scenario: Fast HTTP preflight check confirms active Google NotebookLM session
    Given a PreflightValidator instance and a user data directory with valid session credentials
    When check_google_session is invoked with a timeout threshold of 0.5 seconds
    Then the preflight check returns True within less than 500 milliseconds

  Scenario: Fast HTTP preflight check detects expired or redirected session
    Given a PreflightValidator instance and a user data directory with expired credentials returning 302 login redirect
    When check_google_session is invoked with a timeout threshold of 0.5 seconds
    Then the preflight check returns False

  Scenario: Expired session triggers system tray alert popup
    Given a SystemTrayAdapter with a registered desktop notification handler
    When notify_session_expired is called after detecting an expired Google session
    Then the system tray notification handler receives a session expired warning title and message

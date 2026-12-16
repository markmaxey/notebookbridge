Feature: Settings and Tools End-to-End Lifecycle and Desktop Launch
  As a NotebookBridge user
  I want standalone desktop launch and a clean Settings and Tools menu separate from primary use cases
  So that minimal setup, profile switching, activity logs, and diagnostics never get in the way

  Scenario: Launch standalone native desktop window by default and auto-prompt Setup when config.json is missing or incomplete
    Given no completed config.json exists and flet-desktop is installed with an active desktop display
    When the user launches "notebookbridge-gui"
    Then a standalone native desktop window opens directly on Setup and Preferences inside the single GUI without browser chrome

  Scenario: Complete minimal global setup step-by-step without mandatory email and land directly on Import, Process, and Export on next launch
    Given the user starts in Setup and Preferences
    When the user steps through storage folders (with writable defaults), optional blank Profile Name or Anonymous Local Profile, and default export target without entering any email address
    Then config.json persists setup completion and subsequent launches open straight onto "Import, Process & Export"

  Scenario: Warn user about impact before completing or leaving setup prematurely
    Given incomplete required storage folder configuration in Setup and Preferences
    When the user clicks "Complete Setup" or navigates to a primary use case early
    Then a confirmation dialog explains the exact impact before proceeding

  Scenario: Edit preferences, switch active profile via sidebar footer badge, or Delete and Recreate setup preserving state.json by default
    Given a completed config.json with multiple profiles and existing sync history in state.json
    When the user switches profiles or confirms "Delete and Recreate Setup" without clearing sync history
    Then config.json resets and restarts the setup wizard while preserving existing state.json sync history and downloaded files

  Scenario: Inspect live activity log, launch WebDashboard, run preflight checks, and export scrubbed bug report from Settings and Tools
    Given the user opens the "Settings & Tools" menu
    When the user opens Activity Log & Metrics or Diagnostics & Bug Report
    Then live job history, WebDashboard metrics, health checks, sanitized diagnostic ZIP export, and scrubbed bug reports run cleanly outside the primary use-case sidebar

  Scenario: Fall back to web mode only on headless environments or explicit --web flag
    Given a headless display or explicit "--web" launch option
    When the user starts "notebookbridge gui"
    Then web fallback launches cleanly while desktop environments remain standalone native windows

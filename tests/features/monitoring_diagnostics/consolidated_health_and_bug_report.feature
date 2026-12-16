Feature: System Health Check and Non-gh GitHub Bug Reporting
  As a NotebookBridge user encountering issues
  I want comprehensive system health diagnostics and frictionless bug reporting without requiring GitHub CLI
  So that I can diagnose local failures and submit complete sanitized reports directly to the maintainers

  Scenario: System Health Check validates disk, writable paths, Playwright, session, OCR, and network
    Given the application is running on Windows, macOS, or Linux
    When the user initiates System Health Check from Settings & Tools
    Then bounded probes validate disk space, writable paths, Playwright profile, session health, Tesseract OCR, and network connectivity
    And status indicators display pass, warning, or failure results with actionable guidance

  Scenario: Create a GitHub Bug Report generates diagnostics zip, copies report, reveals folder, and opens browser without gh
    Given diagnostic logs and configuration state exist
    When the user clicks Create a GitHub Bug Report in Settings & Tools
    Then a PII-scrubbed size-capped diagnostics zip archive is generated and revealed in the system file manager
    And sanitized markdown diagnostics are copied to the clipboard
    And a pre-populated GitHub issue URL opens in the default web browser without requiring the gh command-line tool

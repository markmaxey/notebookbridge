Feature: 1-Click PII-Scrubbed GitHub Bug Reporter

  Scenario: Collect non-PII system context
    Given a GitHub bug reporter instance
    When system context is collected
    Then system context should contain "os", "python_version", "package_version", and "architecture"

  Scenario: Generate bug report markdown scrubbing sensitive PII
    Given a GitHub bug reporter instance
    And an error message "Failed request for user@example.com at /home/john/data with IP 192.168.1.50"
    And a traceback string "Traceback: Error with token Bearer secret_token_123"
    When generating report markdown
    Then the generated report should contain "## Bug Report"
    And the generated report should not contain "user@example.com"
    And the generated report should contain "[REDACTED_EMAIL]"
    And the generated report should not contain "/home/john"
    And the generated report should contain "[REDACTED_PATH]"
    And the generated report should not contain "secret_token_123"
    And the generated report should contain "[REDACTED_TOKEN]"
    And the generated report should not contain "192.168.1.50"
    And the generated report should contain "[REDACTED_IP]"

  Scenario: Build GitHub issue creation URL with URL-encoded parameters
    Given a GitHub bug reporter instance
    When building GitHub issue URL with title "Bug in Ingestion" and body "Error details"
    Then the GitHub URL should start with "https://github.com/notebooklm/notebookbridge/issues/new?"
    And the GitHub URL query string should contain encoded title and body

  Scenario: Export bug report file to disk
    Given a GitHub bug reporter instance
    And an error message "Disk error for test@user.org"
    And a traceback string "Traceback details"
    When exporting report file to temporary path
    Then the exported file should exist
    And the exported file content should contain "[REDACTED_EMAIL]"

  Scenario: Use create_bug_report helper function
    When calling create_bug_report helper with error "Helper error admin@domain.com" and traceback "Traceback info"
    Then it should return a tuple of markdown body and github url
    And the markdown body should contain "[REDACTED_EMAIL]"
    And the github url should contain "https://github.com/notebooklm/notebookbridge/issues/new?"

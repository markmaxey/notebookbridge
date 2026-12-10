Feature: PII-Free Diagnostic Support Exporter
  Scenario: Exporting diagnostic bundle scrubs sensitive PII and creates zip archive
    Given a log file containing sensitive emails "user@example.com", home path "/home/testuser/secret", and token "Bearer secret123"
    When I export a diagnostic support bundle
    Then the output zip archive should exist
    And system_info.json inside the archive should contain valid system metadata
    And errors.log inside the archive should have "user@example.com" replaced with "[REDACTED_EMAIL]"
    And errors.log inside the archive should have "Bearer secret123" replaced with "[REDACTED_TOKEN]"
    And errors.log inside the archive should have "/home/testuser/secret" replaced with "[REDACTED_PATH]"

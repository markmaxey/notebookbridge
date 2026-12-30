Feature: PII-Free Diagnostic Support Exporter
  Scenario: Exporting diagnostic bundle scrubs sensitive PII and creates zip archive
    Given a log file containing sensitive emails "user@example.com", home path "/home/testuser/secret", and token "Bearer secret123"
    When I export a diagnostic support bundle
    Then the output zip archive should exist
    And system_info.json inside the archive should contain valid system metadata
    And errors.log inside the archive should have "user@example.com" replaced with "[REDACTED_EMAIL]"
    And errors.log inside the archive should have "Bearer secret123" replaced with "[REDACTED_TOKEN]"
    And errors.log inside the archive should have "/home/testuser/secret" replaced with "[REDACTED_PATH]"

  Scenario: Sanitizer scrubs quoted JSON passwords, macOS home paths, tagged emails, and base64 tokens
    Given raw log text containing quoted credential '"user_key": "dummy_value_123"', macOS path '/Users/macuser/docs', tagged email 'john+dev@example.com', and base64 token 'Bearer abc+def/123=='
    When I sanitize the raw log text
    Then the sanitized text should not contain "dummy_value_123"
    And the sanitized text should not contain "/Users/macuser/docs"
    And the sanitized text should not contain "john+dev@example.com"
    And the sanitized text should not contain "abc+def/123=="

  Scenario: Sanitizer scrubs passphrases, pin numbers, and private keys
    Given raw log text containing passphrase 'passphrase: "super_secret_phrase"', pin 'pin_number: "9876"', and private key 'key: "dummy_priv_key_999"'
    When I sanitize the raw log text
    Then the sanitized text should not contain "super_secret_phrase"
    And the sanitized text should not contain "9876"
    And the sanitized text should not contain "dummy_priv_key_999"

  @issue:94
  Scenario: Exporting diagnostic bundle with error context populates errors.log and error_context.json
    Given an error context containing exception type, PII message, traceback, active view, and recent logs
    When I export a diagnostic support bundle with that error context
    Then the output zip archive should exist
    And errors.log should contain the scrubbed exception details without the empty fallback text
    And error_context.json inside the archive should contain scrubbed structured error fields

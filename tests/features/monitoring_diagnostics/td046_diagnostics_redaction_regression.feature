Feature: TD-046 Diagnostics Prefix-Free Secret Redaction Regression

  Scenario: Sanitizer redacts prefix-free OpenAI API keys
    Given raw diagnostics text containing bare OpenAI keys "sk-proj-AbCdEf1234567890" and "sk-9876543210zyxwvuts"
    When I run sanitize_pii on the diagnostics text
    Then the sanitized output should not contain "sk-proj-AbCdEf1234567890"
    And the sanitized output should not contain "sk-9876543210zyxwvuts"
    And the sanitized output should contain "[REDACTED_SECRET]"

  Scenario: Sanitizer redacts prefix-free Gemini API keys
    Given raw diagnostics text containing bare Gemini key "AIzaSyDummyTestKey1234567890"
    When I run sanitize_pii on the diagnostics text
    Then the sanitized output should not contain "AIzaSyDummyTestKey1234567890"
    And the sanitized output should contain "[REDACTED_SECRET]"

  Scenario: Sanitizer redacts prefix-free GitHub personal access tokens
    Given raw diagnostics text containing bare GitHub token "ghp_1234567890abcdefghijklmnopqrstuvwxyz12"
    When I run sanitize_pii on the diagnostics text
    Then the sanitized output should not contain "ghp_1234567890abcdefghijklmnopqrstuvwxyz12"

  Scenario: Sanitizer redacts Authorization Bearer headers
    Given raw diagnostics text containing header "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.payload.sig"
    When I run sanitize_pii on the diagnostics text
    Then the sanitized output should not contain "eyJhbGciOiJIUzI1NiJ9.payload.sig"
    And the sanitized output should contain "[REDACTED_TOKEN]"

  Scenario: Sanitizer redacts credentialed URLs without leaking credentials
    Given raw diagnostics text containing credentialed URLs "https://alice:s3cr3tPass@internal-host:8080/api" and "https://deploy:p4ssw0rd@git.example.com/repo"
    When I run sanitize_pii on the diagnostics text
    Then the sanitized output should not contain "s3cr3tPass"
    And the sanitized output should not contain "p4ssw0rd"

  Scenario: Sanitizer preserves benign identifiers, metrics, and plain URLs
    Given raw diagnostics text containing "task-123", "disk-usage", and "https://example.com/docs/guide"
    When I run sanitize_pii on the diagnostics text
    Then the sanitized output should contain "task-123"
    And the sanitized output should contain "disk-usage"
    And the sanitized output should contain "https://example.com/docs/guide"

Feature: Extended Secret Redaction Corpus and Exporter Coverage

  Scenario: Sanitizer redacts GitHub fine-grained personal access tokens
    Given raw diagnostics text containing bare secret "github_pat_11ABCDEFG0123456789abc_DEFGHIJKLMNOPQRSTUVWXYZ0123456789abcdef"
    When I run sanitize_pii on the raw diagnostics text
    Then the sanitized result should not contain "github_pat_11ABCDEFG0123456789abc_DEFGHIJKLMNOPQRSTUVWXYZ0123456789abcdef"
    And the sanitized result should contain "[REDACTED_SECRET]"

  Scenario: Sanitizer redacts GitLab personal access tokens
    Given raw diagnostics text containing bare secret "glpat-0123456789abcdefghij"
    When I run sanitize_pii on the raw diagnostics text
    Then the sanitized result should not contain "glpat-0123456789abcdefghij"
    And the sanitized result should contain "[REDACTED_SECRET]"

  Scenario: Sanitizer redacts Slack bot and user tokens
    Given raw diagnostics text containing bare secrets "xoxb-123456789012-1234567890123-DummyBotTokenAbCdEf123456" and "xoxp-123456789012-1234567890123-1234567890123-DummyUserToken123456"
    When I run sanitize_pii on the raw diagnostics text
    Then the sanitized result should not contain "xoxb-123456789012-1234567890123-DummyBotTokenAbCdEf123456"
    And the sanitized result should not contain "xoxp-123456789012-1234567890123-1234567890123-DummyUserToken123456"
    And the sanitized result should contain "[REDACTED_SECRET]"

  Scenario: Sanitizer redacts AWS access key IDs
    Given raw diagnostics text containing bare secret "AKIAIOSFODNN7EXAMPLE"
    When I run sanitize_pii on the raw diagnostics text
    Then the sanitized result should not contain "AKIAIOSFODNN7EXAMPLE"
    And the sanitized result should contain "[REDACTED_SECRET]"

  Scenario: Sanitizer redacts Hugging Face tokens
    Given raw diagnostics text containing bare secret "hf_AbCdEfGhIjKlMnOpQrStUvWxYz01234567"
    When I run sanitize_pii on the raw diagnostics text
    Then the sanitized result should not contain "hf_AbCdEfGhIjKlMnOpQrStUvWxYz01234567"
    And the sanitized result should contain "[REDACTED_SECRET]"

  Scenario: Sanitizer redacts npm access tokens
    Given raw diagnostics text containing bare secret "npm_AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"
    When I run sanitize_pii on the raw diagnostics text
    Then the sanitized result should not contain "npm_AbCdEfGhIjKlMnOpQrStUvWxYz0123456789"
    And the sanitized result should contain "[REDACTED_SECRET]"

  Scenario: Sanitizer redacts Anthropic API keys
    Given raw diagnostics text containing bare secret "sk-ant-api03-DummyAnthropicKey1234567890abcdef"
    When I run sanitize_pii on the raw diagnostics text
    Then the sanitized result should not contain "sk-ant-api03-DummyAnthropicKey1234567890abcdef"
    And the sanitized result should contain "[REDACTED_SECRET]"

  Scenario: Sanitizer redacts credentialed URLs with percent-encoded special characters
    Given raw diagnostics text containing URL "https://user:p%40ss%3Aword@internal.local:8443/api"
    When I run sanitize_pii on the raw diagnostics text
    Then the sanitized result should not contain "p%40ss%3Aword"
    And the sanitized result should not contain "user:p%40ss%3Aword"
    And the sanitized result should contain "https://[REDACTED_SECRET]@internal.local:8443/api"

  Scenario: Sanitizer redacts token query-string parameter
    Given raw diagnostics text containing URL "https://api.example.com/v1/items?token=tok_secret_value_12345"
    When I run sanitize_pii on the raw diagnostics text
    Then the sanitized result should not contain "tok_secret_value_12345"
    And the sanitized result should contain "[REDACTED_SECRET]"

  Scenario: Sanitizer redacts api_key query-string parameter
    Given raw diagnostics text containing URL "https://api.example.com/v1/items?api_key=ak_secret_value_12345"
    When I run sanitize_pii on the raw diagnostics text
    Then the sanitized result should not contain "ak_secret_value_12345"
    And the sanitized result should contain "[REDACTED_SECRET]"

  Scenario: Sanitizer redacts access_token query-string parameter
    Given raw diagnostics text containing URL "https://api.example.com/v1/items?access_token=at_secret_value_12345"
    When I run sanitize_pii on the raw diagnostics text
    Then the sanitized result should not contain "at_secret_value_12345"
    And the sanitized result should contain "[REDACTED_SECRET]"

  Scenario: Sanitizer redacts chained secret query-string parameter
    Given raw diagnostics text containing URL "https://api.example.com/v1/items?page=2&secret=sec_secret_value_12345"
    When I run sanitize_pii on the raw diagnostics text
    Then the sanitized result should not contain "sec_secret_value_12345"
    And the sanitized result should contain "[REDACTED_SECRET]"

  Scenario: DiagnosticExporter scrubs secrets inside exported log content
    Given a log file containing an OpenAI key, a credentialed URL, a query-string secret, and a GitHub fine-grained PAT
    When I export a diagnostic zip bundle from that log file
    Then the exported errors.log should not contain any of the fixture secrets
    And the exported errors.log should contain "[REDACTED_SECRET]"

  Scenario: DiagnosticExporter scrubs secrets inside exported system metadata
    Given system metadata containing a secret token in the platform description
    When I export a diagnostic zip bundle without a log file
    Then the exported system_info.json should not contain "sk-ant-api03-SysInfoLeak9876543210abcdef"
    And the exported system_info.json should contain "[REDACTED_SECRET]"

  Scenario: GitHubBugReporter scrubs secrets inside markdown report fields
    Given a bug report error message, traceback, and extra context containing secrets
    When I generate the bug report markdown
    Then the generated markdown should not contain any of the bug report secrets
    And the generated markdown should contain "[REDACTED_SECRET]"

  Scenario: create_bug_report scrubs secrets inside generated GitHub issue URL
    Given a bug report error message and traceback containing secrets
    When I call create_bug_report
    Then the decoded GitHub issue URL query parameters should not contain any of the bug report secrets

  Scenario: GitHubBugReporter build_github_issue_url scrubs secrets passed directly
    Given a direct issue title and body containing secrets
    When I call build_github_issue_url directly
    Then the decoded GitHub issue URL query parameters should not contain any of the direct URL secrets

  Scenario: GitHubBugReporter submit_github_issue scrubs secrets inside mocked stderr
    Given a mocked gh CLI that fails with secrets in stderr
    When I call submit_github_issue
    Then the submission should fail with a message that does not contain any of the stderr secrets
    And the submission message should contain "[REDACTED_SECRET]"

  Scenario: Sanitizer preserves ordinary words, filenames, version numbers, and benign query parameters
    Given raw diagnostics text containing benign words, filenames, versions, and query URL "https://docs.example.com/list?page=2&sort=asc"
    When I run sanitize_pii on the raw diagnostics text
    Then the sanitized result should preserve all benign tokens and query parameters

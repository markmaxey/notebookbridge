Feature: Iteration 4 security and hostile-input hardening
  As a NotebookBridge user and operator
  I want hostile URLs, traversal paths, unredacted secrets, and unsafe redirects rejected
  So that ingestion, reporting, diagnostics, and webhooks resist common attacks

  Scenario: WebhookRelayHub rejects unsafe schemes and internal SSRF targets
    Given a WebhookRelayHub with a recording mock HTTP client
    When I dispatch an event to hostile webhook endpoint URLs
    Then every hostile webhook dispatch fails without issuing an HTTP request

  Scenario: DynamicWebScraper rejects SSRF loopback, metadata, private IPs, and control characters
    Given a DynamicWebScraper with a fake page factory
    When DynamicWebScraper attempts to scrape hostile SSRF and control-char URLs
    Then every hostile scrape URL is rejected with ValidationError without navigating

  Scenario: WebClipperEndpoint rejects unsafe URL schemes, control chars, and traversal source_id
    Given a WebClipperEndpoint without authentication
    When WebClipperEndpoint receives clips with unsafe URLs or traversal source IDs
    Then every hostile clip request raises ValueError

  Scenario: WebClipperHandler hides internal exception details in HTTP 500 responses
    Given a running WebClipperEndpoint whose handler raises an internal exception with a secret path
    When an HTTP client posts a valid clip request to /api/clip
    Then the HTTP 500 response omits the internal exception detail

  Scenario: PlaywrightNotebookLMGateway blocks metadata SSRF and unsafe redirects on audio download
    Given a PlaywrightNotebookLMGateway with a mocked httpx client
    When the gateway attempts to download audio from metadata or redirecting-to-metadata URLs
    Then every unsafe audio download fails with ValidationError

  Scenario: PlaywrightNotebookLMGateway rejects null bytes and control chars in artifact_id
    Given a PlaywrightNotebookLMGateway configured with a fake authenticated page
    When download_audio_and_transcript is called with null-byte or control-char artifact IDs
    Then every invalid artifact_id raises ValidationError

  Scenario: validate_wsl_profile_path blocks dot-dot and mixed-case DrvFs mount paths
    Given a WSL environment with WSL_DISTRO_NAME set
    When validate_wsl_profile_path checks obfuscated /mnt profile paths
    Then every obfuscated WSL /mnt path raises ValidationError

  Scenario: export_diagnostics_gui_action rejects backslash, nested slash, and null-byte filenames
    Given a temporary diagnostics destination directory
    When export_diagnostics_gui_action is called with hostile output filenames
    Then every hostile diagnostic filename raises ValidationError

  Scenario: GitHubBugReporter redacts extra_context keys, labels, cookies, and gh CLI output
    Given a GitHubBugReporter instance
    When I generate reports, concise URLs, and submit issues containing secrets and cookies
    Then no raw secret, token, or cookie appears in generated output or errors

  Scenario: GitHubBugReporter rejects hostile repository slugs in build_github_issue_url
    Given a GitHubBugReporter instance
    When build_github_issue_url is called with hostile repository slugs
    Then every hostile repository slug raises ValueError

  Scenario: CLI _format_safe_config_json redacts sensitive nested and alternate secret keys
    Given a config dictionary containing API keys, webhook secrets, tokens, and emails
    When _format_safe_config_json formats the configuration
    Then no raw secret or email value appears in the formatted JSON

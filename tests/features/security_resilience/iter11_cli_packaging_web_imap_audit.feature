Feature: Iteration 11 CLI, Packaging, WebSocket, and IMAP Audit Regressions
  As a NotebookBridge maintainer
  I want verified regressions covering resource leaks, MIME decoding, spec collisions,
  bounded WebSocket queues, and subprocess ValueError handling
  So that edge-case inputs fail safely without leaks or silent data loss.

  Scenario: IMAPEmailAdapter disconnects newly created client on unexpected login exception
    Given an IMAPEmailAdapter that creates a mock SSL client whose login raises RuntimeError
    When connect is called on the IMAPEmailAdapter
    Then connect raises RuntimeError and logs out and clears the client

  Scenario: IMAPEmailAdapter decodes RFC 2047 encoded headers and attachment filenames
    Given a raw MIME email with RFC 2047 UTF-8 encoded subject, sender, and attachment filename
    When parse_raw_mime parses the encoded email
    Then the decoded summary fields match plain text and the OTP code is extracted

  Scenario: IMAPEmailAdapter handles RFC 2047 header with unknown charset without crashing
    Given a raw MIME email with an unknown charset in the Subject header
    When parse_raw_mime parses the encoded email
    Then the decoded summary subject is a string containing replacement text

  Scenario: PackageDistributionMatrix writes distinct non-overlapping RPM and PyInstaller specs
    Given a PackageDistributionMatrix instance and a temporary output directory
    When generate_distribution_specs is called on the output directory
    Then the RPM and PyInstaller spec paths are distinct and contain their own template headers

  Scenario: websocket_status uses a bounded queue and unsubscribes on disconnect
    Given a mock EventHub and WebSocket client that disconnects after accepting
    When websocket_status handles the connection
    Then the subscribed queue has a positive maxsize matching MAX_WS_QUEUE_SIZE and is unsubscribed

  Scenario: GitHubBugReporter submit_github_issue catches ValueError from embedded null byte
    Given a GitHubBugReporter and a mocked gh binary on PATH
    When submit_github_issue is called with an embedded null byte in the body
    Then submit_github_issue returns False with a failure message

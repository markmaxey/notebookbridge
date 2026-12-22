Feature: Adapter Iteration 2 Hostile Input and Resilience Hardening
  As a NotebookBridge user
  I want ingestion and scheduling adapters to handle hostile inputs and faults safely
  So that malformed payloads, encoding errors, and partial failures do not crash or leak resources

  Scenario: IMAP adapter decodes MIME parts with unknown charset without crashing
    Given a raw MIME email containing text and HTML parts with unknown charset
    When the IMAP adapter parses the raw MIME payload
    Then the parsed email body contains replacement text without raising LookupError

  Scenario: IMAP adapter passes timeout and closes socket when login fails
    Given an IMAP adapter configured with a 12 second timeout and a failing login client
    When the IMAP adapter attempts to connect
    Then IMAPAuthenticationError is raised and the created client is disconnected and cleared

  Scenario: IMAP adapter rejects control characters and escapes quotes in search criteria
    Given an IMAP adapter connected to a fake client
    When searching with a subject containing a quote and backslash
    Then the search criteria escapes the quote and backslash safely
    And searching with a CRLF injection payload raises ValueError

  Scenario: IMAP adapter decodes non-UTF-8 message IDs safely during fetch
    Given an IMAP adapter whose search returns non-UTF-8 message ID bytes
    When the IMAP adapter searches the inbox
    Then fetch receives the decoded replacement ID without raising UnicodeDecodeError

  Scenario: OCR engine raises OCRExtractionError on corrupt image even with preprocessing
    Given an available OCR engine adapter with preprocessing enabled
    When extracting text from corrupt image bytes
    Then OCRExtractionError is raised instead of a raw Pillow exception

  Scenario: OCR engine normalizes string paths when creating a SourceDocument
    Given an available OCR engine adapter and a valid PNG image passed as a string path
    When extracting the image to a SourceDocument
    Then the SourceDocument title and source URL reflect the image file path

  Scenario: Web clipper rejects malformed, negative, and oversized Content-Length headers
    Given a running WebClipperEndpoint configured with a test auth token
    When sending raw HTTP POST requests with malformed, negative, and oversized Content-Length
    Then the server responds with 400, 400, and 413 respectively

  Scenario: Web clipper rejects invalid UTF-8 and non-object JSON payloads with HTTP 400
    Given a running WebClipperEndpoint configured with a test auth token
    When sending invalid UTF-8 bytes and a JSON array to the clip endpoint
    Then both requests are rejected with HTTP 400

  Scenario: Webhook relay handles non-JSON-serializable payloads without crashing
    Given a WebhookRelayHub targeting an enabled endpoint
    When dispatching an event whose payload contains a set object
    Then dispatch returns a failed WebhookDispatchResult with zero attempts

  Scenario: Webhook relay verify_signature returns False for non-dict inputs
    Given a WebhookRelayHub signing secret
    When verifying signatures for None and a list payload
    Then both signature checks return False

  Scenario: Tray scheduler clears thread handle safely on repeated stop and recovers after errors
    Given a TrayScheduler with a callback that fails once then succeeds
    When triggering sync twice and stopping the scheduler twice
    Then the first trigger records the error, the second succeeds, and stop clears the thread cleanly

  Scenario: OS scheduler escapes unescaped percent signs in Linux crontab commands
    Given a Linux OSSchedulerAdapter with a mocked SubprocessGuard
    When installing a daily schedule whose command contains a percent sign
    Then the written crontab entry escapes the percent sign

  Scenario: OS scheduler writes macOS launchd plist atomically without leaving temp files on error
    Given a macOS OSSchedulerAdapter with a temporary home directory
    When installing a daily schedule succeeds
    Then the plist file is written cleanly with no leftover temp files

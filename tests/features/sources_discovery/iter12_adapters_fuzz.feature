Feature: Adapter Fuzzing and Hardening (Iteration 12 WS-4)
  As a NotebookBridge maintainer
  I want cloud, webhook, watchlist, state, and target provider adapters to reject hostile inputs
  So that corrupted persistence files, spoofed URLs, and malformed payloads cannot crash or escape

  Scenario: JsonStateRepository rejects non-string entry fields
    Given a state JSON file with a non-string entry field
    When the state repository loads the file
    Then a StateError is raised

  Scenario: AtomicWatchlistRepository wraps invalid entry validation as StateError
    Given a watchlist JSON file with a boolean interval_seconds
    When the watchlist repository loads entries
    Then a StateError is raised

  Scenario: AtomicWatchlistRepository refuses to read a symlinked baseline snapshot
    Given a baseline snapshot path that is a symlink to an external file
    When the watchlist repository loads the baseline snapshot
    Then a StateError is raised

  Scenario: verify_signature returns False for non-ASCII signatures and NaN payloads
    Given a webhook event dictionary with a non-ASCII signature or NaN payload
    When the webhook signature is verified
    Then verification returns False without raising

  Scenario: WebhookRelayHub rejects malformed IPv6 URLs without crashing
    Given a webhook endpoint URL with malformed IPv6 brackets
    When the webhook hub dispatches an event to the endpoint
    Then the dispatch result reports failure with zero attempts

  Scenario: WebhookRelayHub rejects CRLF header injection
    Given a webhook endpoint with CRLF characters in a custom header
    When the webhook hub dispatches an event to the endpoint
    Then the dispatch result reports failure with zero attempts

  Scenario: Cloud storage scrapers reject spoofed hostnames
    Given spoofed Google Drive, OneDrive, and Dropbox URLs
    When scraper can_handle checks are evaluated
    Then every spoofed URL is rejected while valid URLs are accepted

  Scenario: Cloud storage scrapers coerce null and non-string JSON fields safely
    Given a Google Drive JSON payload with null title and null content
    When sources are extracted from the payload
    Then a SourceDocument is returned with safe string fields

  Scenario: CloudDriveBrowserService rejects boolean and negative remote item sizes
    Given remote item payloads with boolean True and negative size_bytes
    When the remote items are parsed
    Then size_bytes is normalized to zero

  Scenario: CloudDriveBrowserService rejects null bytes in local folder and item paths
    Given a local sync folder and paths containing an embedded null byte
    When listing the folder or fetching local item content
    Then a ValidationError is raised

  Scenario: validate_destination_name rejects control characters and null bytes
    Given a destination title containing a null byte or newline
    When validate_destination_name is called
    Then a ValidationError is raised

  Scenario: AnythingLLM and LocalRAG providers percent-encode path segments and ignore bool counts
    Given mocked AnythingLLM and LocalRAG HTTP clients
    When deleting traversal IDs and listing notebooks with boolean counts
    Then path segments are percent-encoded and boolean counts do not render as True

Feature: HTTP Retry/Backoff/Malformed-Response and OSError Resilience (Iteration 5)
  As a NotebookBridge user and operator
  I want HTTP retry/backoff, 429 Retry-After, malformed responses, and OSError faults handled safely
  So that transient failures recover, corrupt files never crash pipelines, and no partial temp files leak.

  Scenario: WebhookRelayHub retries HTTP 429 with integer Retry-After seconds and recovers
    Given a WebhookRelayHub with RetryPolicy max_retries 3 and backoff_factor 0.1
    When the endpoint returns HTTP 429 with Retry-After "2" and then HTTP 200
    Then the webhook dispatch should succeed on attempt 2
    And the recorded sleep durations should equal "2.0"

  Scenario: WebhookRelayHub clamps zero and negative Retry-After values without error
    Given a WebhookRelayHub with RetryPolicy max_retries 4 and backoff_factor 0.1
    When the endpoint returns HTTP 429 with Retry-After "0", then "-5", then HTTP 200
    Then the webhook dispatch should succeed on attempt 3
    And all recorded sleep durations should be non-negative

  Scenario: WebhookRelayHub falls back to exponential backoff for non-numeric Retry-After
    Given a WebhookRelayHub with RetryPolicy max_retries 3 and backoff_factor 0.25
    When the endpoint returns HTTP 429 with Retry-After "not-a-number" and then HTTP 200
    Then the webhook dispatch should succeed on attempt 2
    And the recorded sleep durations should equal "0.25"

  Scenario: WebhookRelayHub caps huge Retry-After values to a safe maximum
    Given a WebhookRelayHub with RetryPolicy max_retries 2 and backoff_factor 0.1
    When the endpoint returns HTTP 429 with Retry-After "999999" and then HTTP 200
    Then the webhook dispatch should succeed on attempt 2
    And the recorded sleep duration should be at most 60.0 seconds and at least 1.0

  Scenario: WebhookRelayHub parses HTTP-date Retry-After headers safely
    Given a WebhookRelayHub with RetryPolicy max_retries 2 and backoff_factor 0.1
    When the endpoint returns HTTP 429 with an HTTP-date Retry-After 3 seconds in the future and then HTTP 200
    Then the webhook dispatch should succeed on attempt 2
    And the recorded sleep duration should be greater than 0.0 and at most 60.0

  Scenario: WebhookRelayHub recovers across transient 500, 502, 503, and 504 responses
    Given a WebhookRelayHub with RetryPolicy max_retries 5 and backoff_factor 0.0
    When the endpoint returns statuses "500,502,503,504,200"
    Then the webhook dispatch should succeed on attempt 5

  Scenario: WebhookRelayHub exhausts retries on persistent HTTP 503
    Given a WebhookRelayHub with RetryPolicy max_retries 3 and backoff_factor 0.0
    When the endpoint returns statuses "503,503,503"
    Then the webhook dispatch should fail with status 503 and attempts 3

  Scenario Outline: WebhookRelayHub does not retry non-retryable 4xx status codes
    Given a WebhookRelayHub with RetryPolicy max_retries 4 and backoff_factor 0.0
    When the endpoint returns statuses "<status>"
    Then the webhook dispatch should fail with status <status> and attempts 1

    Examples:
      | status |
      | 400    |
      | 401    |
      | 403    |
      | 404    |

  Scenario: WebhookRelayHub retries connection errors and read timeouts until recovery
    Given a WebhookRelayHub with RetryPolicy max_retries 3 and backoff_factor 0.0
    When the endpoint raises ConnectError then ReadTimeout then returns HTTP 200
    Then the webhook dispatch should succeed on attempt 3

  Scenario: WebhookRelayHub does not retry TooManyRedirects errors
    Given a WebhookRelayHub with RetryPolicy max_retries 4 and backoff_factor 0.0
    When the endpoint raises TooManyRedirects
    Then the webhook dispatch should fail with attempts 1 and error containing "redirect"

  Scenario: WebhookRelayHub handles HTTP 200 with invalid UTF-8, empty body, and wrong Content-Type
    Given a WebhookRelayHub with RetryPolicy max_retries 2 and backoff_factor 0.0
    When the endpoint returns HTTP 200 with invalid UTF-8 bytes and Content-Type "application/octet-stream"
    Then the webhook dispatch should succeed on attempt 1
    When the endpoint returns HTTP 200 with an empty body and Content-Type "text/plain"
    Then the webhook dispatch should succeed on attempt 1

  Scenario: WebhookRelayHub handles extreme backoff exponent without OverflowError
    Given a WebhookRelayHub with RetryPolicy max_retries 1100 and backoff_factor 1.0
    When the endpoint returns HTTP 503 repeatedly
    Then the webhook dispatch should fail cleanly without OverflowError
    And all recorded sleep durations should be finite and at most 60.0

  Scenario: WebhookRelayHub handles RetryPolicy max_retries 0 and negative backoff_factor
    Given a WebhookRelayHub with RetryPolicy max_retries 0 and backoff_factor -2.0
    When dispatching an event to a mock endpoint returning HTTP 200
    Then the webhook dispatch should fail cleanly with attempts 0

  Scenario: WebhookRelayHub succeeds against a loopback server returning 429 then 200
    Given a local loopback webhook server returning 429 with Retry-After "0" then 200
    When dispatching an event via WebhookRelayHub with allow_local enabled
    Then the webhook dispatch should succeed on attempt 2

  Scenario: ResilientExecutionEngine rejects invalid max_attempts and clamps negative delays
    When constructing ResilientExecutionEngine with max_attempts 0
    Then construction or execution should raise ValueError
    When constructing ResilientExecutionEngine with min_delay -0.5 and max_delay -0.1
    Then executing a function that fails once with OSError should still succeed after 2 calls

  Scenario: ResilientExecutionEngine does not retry non-retryable exceptions
    Given a ResilientExecutionEngine with max_attempts 3 and default retry_exceptions
    When executing a function that raises ValueError
    Then ValueError should be raised after 1 invocation

  Scenario: CloudStorageScraper wraps bogus charset Content-Type in ValidationError
    When GoogleDriveScraper fetches HTTP 200 with invalid charset header "bogus-invalid-charset"
    Then ValidationError should be raised

  Scenario Outline: Cloud storage scrapers survive malformed JSON items field shapes
    When <scraper> receives HTTP 200 with malformed JSON '<payload>'
    Then the scraper should return without raising TypeError or AttributeError

    Examples:
      | scraper            | payload                            |
      | GoogleDriveScraper | {"is_folder": true, "items": null} |
      | GoogleDriveScraper | {"items": "not-a-list"}            |
      | GoogleDriveScraper | {"items": [null, "bad", 42]}       |
      | OneDriveScraper    | {"items": null}                    |
      | DropboxScraper     | {"items": [null, 123]}             |

  Scenario: CloudDriveBrowserService handles invalid UTF-8 bytes and ENOSPC on HTTP download
    When CloudDriveBrowserService downloads an HTTP 200 response containing invalid UTF-8 bytes
    Then the download succeeds with Latin-1 decoded text and valid saved file
    When CloudDriveBrowserService encounters ENOSPC while writing a downloaded file
    Then OSError is raised and no temporary files remain in the destination directory

  Scenario: CloudDriveBrowserService handles infinite size_bytes in remote item metadata
    When parsing a remote folder item with infinite size_bytes
    Then the parsed item size_bytes should equal 0

  Scenario: CloudDriveBrowserService wraps HTTP redirect loops and timeouts in ValidationError
    When CloudDriveBrowserService downloads an item whose HTTP client raises TooManyRedirects
    Then ValidationError should be raised
    When CloudDriveBrowserService downloads an item whose HTTP client raises ReadTimeout
    Then ValidationError should be raised

  Scenario: CloudSyncGateway handles archive_dir that is a regular file instead of directory
    Given a CloudSyncGateway profile whose archive_dir is a regular file
    When sync_archive_to_cloud is invoked
    Then the sync result status should not be "SUCCESS"

  Scenario: CloudSyncGateway cleans up temp files on PermissionError, ENOSPC, and IsADirectoryError
    Given a CloudSyncGateway profile with a valid archive file
    When _atomic_copy_file encounters PermissionError on source open
    Then PermissionError is raised and no temporary files remain
    When _atomic_copy_file encounters ENOSPC during copy
    Then OSError is raised and no temporary files remain
    When _atomic_copy_file targets an existing directory
    Then IsADirectoryError is raised and no temporary files remain

  Scenario: AudioSTTFallbackPipeline recovers from corrupt UTF-8 cached transcript
    Given a downloads directory containing a corrupt non-UTF-8 cached transcript file
    When process_audio_fallback runs with a working downloader and STT engine
    Then it should recover cleanly and write a valid UTF-8 transcript

  Scenario: AudioSTTFallbackPipeline handles cached transcript path that is a directory
    Given a downloads directory where the transcript path is an existing directory
    When process_audio_fallback runs with a working downloader and STT engine
    Then MediaExtractionError should be raised instead of IsADirectoryError

  Scenario: AudioSTTFallbackPipeline does not leave truncated transcript on ENOSPC
    Given a clean downloads directory and an STT engine returning text
    When writing the transcript fails with ENOSPC
    Then OSError should be raised and no transcript or temp file should remain

  Scenario: AudioSTTFallbackPipeline cleans up partial file on empty urllib response or ENOSPC
    When _download_with_urllib receives an empty response body
    Then MediaExtractionError should be raised and no partial file should remain
    When _download_with_urllib encounters ENOSPC while writing temp file
    Then MediaExtractionError should be raised and no partial file should remain

  Scenario: WebResourceDiscoveryService handles None metadata fields and adapter OSError
    When WebResourceDiscoveryService receives a candidate dict with None title and snippet
    Then it should process the candidate cleanly without raising
    When WebResourceDiscoveryService search adapter raises OSError
    Then it should fall back cleanly to external URLs

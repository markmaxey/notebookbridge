Feature: Subprocess, auth session, audio downloader, metrics, and event hub hardening

  Scenario: SubprocessGuard run_func returns timeout promptly without waiting for hung callable
    Given a SubprocessGuard with a 0.05 second default timeout
    When invoking run_func on a callable that sleeps for 2 seconds
    Then it should raise SubprocessTimeoutError in under 0.5 seconds

  Scenario: SubprocessGuard run decodes UTF-8 output safely in text mode
    Given a SubprocessGuard with a 5 second default timeout
    When running a text-mode Python command that prints UTF-8 characters
    Then the command should succeed and preserve the UTF-8 output

  Scenario: is_authenticated_provider_url rejects spoofed lookalike domains
    When checking authenticated URLs containing spoofed NotebookLM hostnames
    Then only genuine NotebookLM hostnames should be accepted

  Scenario: test_imap_connection redacts password from failure message
    Given an AuthSessionManager with a failing IMAP client that echoes the password
    When testing an IMAP connection with a synthetic password
    Then the returned status message should redact the password

  Scenario: cancel_active_auth safely terminates active process under lock
    Given an AuthSessionManager with an active mock browser process
    When cancel_active_auth is invoked concurrently
    Then the process should be terminated without raising errors

  Scenario: AudioSTTFallbackPipeline rejects zero-byte cached audio and re-downloads
    Given a zero-byte audio file exists in the downloads directory
    When processing the media URL through AudioSTTFallbackPipeline
    Then the downloader should be invoked to replace the empty audio file

  Scenario: AudioSTTFallbackPipeline sanitizes traversal and unsafe URL filenames
    Given an AudioSTTFallbackPipeline instance
    When resolving paths for a media URL containing traversal and unsafe characters
    Then the resolved audio and transcript paths stay inside the target directory

  Scenario: AudioSTTFallbackPipeline cleans up partial audio file when downloader fails
    Given a downloader that writes partial bytes before raising an error
    When processing the failing media URL through AudioSTTFallbackPipeline
    Then MediaExtractionError is raised and no partial audio file remains

  Scenario: SystemMetricsCollector handles psutil failure and non-finite fallback values
    Given a SystemMetricsCollector instance
    When psutil fails or load average returns NaN
    Then collected metrics return finite non-negative values

  Scenario: EventHub respects zero max_history and zero limit without returning all events
    Given an EventHub with max_history set to 0
    When publishing 3 events synchronously
    Then recent events should remain empty
    Given an EventHub with max_history set to 10 and 3 published events
    When requesting get_recent_events with limit 0
    Then recent events should remain empty

  Scenario: EventHub and HardenedEventHub safely skip coroutine subscribers in publish_sync
    Given an EventHub and HardenedEventHub with both sync and async subscribers
    When publishing an event via publish_sync
    Then sync subscribers receive the event with no unawaited coroutine warnings

  Scenario: EventHub and HardenedEventHub handle concurrent subscribe and publish_sync safely
    Given an EventHub and HardenedEventHub instance
    When multiple threads concurrently subscribe, unsubscribe, and publish_sync
    Then no thread raises an exception

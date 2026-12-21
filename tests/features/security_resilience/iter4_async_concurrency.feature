@security_resilience
Feature: Async Cancellation, Timeout, and Concurrency Resilience

  Scenario: EventHub publish closes remaining coroutines when cancelled mid-dispatch
    Given an EventHub with two async subscribers where the first blocks until cancelled
    When publish is cancelled while awaiting the first subscriber
    Then CancelledError is propagated to the caller
    And the unawaited second subscriber coroutine is closed without RuntimeWarning

  Scenario: HardenedEventHub prunes failing subscribers even when publish is cancelled
    Given a HardenedEventHub with a failing sync subscriber and a blocking async subscriber
    When publish is cancelled while awaiting the blocking subscriber
    Then CancelledError is propagated to the caller
    And the failing subscriber has been pruned from the hub

  Scenario: HardenedEventHub publish handles cross-loop queue subscribers via call_soon_threadsafe
    Given a HardenedEventHub with an asyncio Queue subscribed on a background event loop
    When publish is called from a different event loop
    Then the event is delivered to the background queue via call_soon_threadsafe

  Scenario: HardenedEventHub cross-loop delivery to a full queue prunes without loop exception
    Given a HardenedEventHub with a full bounded asyncio Queue on a background event loop
    When publish_sync is called from the main thread
    Then the background loop records no unhandled QueueFull exception
    And the full queue subscriber is pruned from the hub

  Scenario: PayloadCache stays free of TOCTOU errors under concurrent thread stress
    Given a PayloadCache in a temporary directory
    When multiple threads concurrently set, get, invalidate, and clear entries
    Then no KeyError or unexpected exception is raised
    And the cache remains usable after the concurrent burst

  Scenario: ParallelExtractor fetch_urls_async closes owned HTTP client on cancellation
    Given a ParallelExtractor with a fake AsyncClient whose get blocks until cancelled
    When fetch_urls_async is cancelled while awaiting the request
    Then CancelledError is propagated to the caller
    And the owned AsyncClient aclose method was called

  Scenario: ParallelExtractor fetch_urls_async handles zero and negative crawl delays
    Given a ParallelExtractor with a fake AsyncClient returning immediate responses
    When fetch_urls_async runs with zero and negative crawl delays
    Then all URLs succeed without hanging or raising

  Scenario: WebDashboard ingest job propagates CancelledError without emitting pipeline_error
    Given a WebDashboard EventHub and a blocking ingest executor
    When _run_ingest_job is cancelled while the executor is running
    Then CancelledError is propagated to the caller
    And no pipeline_error event is recorded in the EventHub

  Scenario: WebDashboard ingest job does not block the event loop during executor execution
    Given a WebDashboard EventHub and an executor that waits on a threading Event
    When _run_ingest_job runs concurrently with an event loop heartbeat task
    Then the heartbeat task completes while the executor is still blocked

  Scenario: SyncLedgerService preserves all entries under concurrent multi-threaded commits
    Given a SyncLedgerService in a temporary directory
    When multiple threads concurrently call commit_export_mapping with distinct entries
    Then all committed entries are present in the reloaded ledger
    And the audit log contains one valid JSON line per committed entry

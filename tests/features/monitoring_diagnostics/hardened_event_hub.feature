Feature: Hardened Async WebSockets Subscriber Event Hub
  Scenario: Disconnect handling and subscriber auto-pruning
    Given a HardenedEventHub instance with an active subscriber and a failing subscriber
    When an event is broadcast to all subscribers
    Then the functional subscriber should receive the event
    And the failing subscriber should be automatically pruned without throwing uncaught exceptions

  Scenario: Publishing synchronously from worker thread delivers event safely to async queue subscriber
    Given a HardenedEventHub with an async queue subscriber bound to a running event loop
    When a background worker thread calls publish_sync with event "worker_progress"
    Then the async queue subscriber should receive "worker_progress" on its event loop

  Scenario: Async publish prunes failing coroutine and full queue subscribers
    Given a HardenedEventHub with healthy async, failing async, and full queue subscribers
    When publishing an async event through HardenedEventHub
    Then only the healthy async subscriber should receive the event and remain subscribed

  Scenario: Async subscribe and unsubscribe manage subscriber lifecycle cleanly
    Given a fresh HardenedEventHub instance for async subscription lifecycle
    When subscribing and unsubscribing a callback asynchronously
    Then the subscriber count should update from 1 to 0

  Scenario: Hub statistics report active subscribers, event history count, and max history limit
    Given a HardenedEventHub initialized with max_history 50 and an active subscriber
    When publishing a synchronous stats event and querying get_stats
    Then get_stats should report subscriber_count 1, history_count 1, and max_history 50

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

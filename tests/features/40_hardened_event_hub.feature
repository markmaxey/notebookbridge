Feature: Hardened Async WebSockets Subscriber Event Hub
  Scenario: Disconnect handling and subscriber auto-pruning
    Given a HardenedEventHub instance with an active subscriber and a failing subscriber
    When an event is broadcast to all subscribers
    Then the functional subscriber should receive the event
    And the failing subscriber should be automatically pruned without throwing uncaught exceptions

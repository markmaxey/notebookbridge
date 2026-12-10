Feature: Multi-Target Webhook Relay Hub
  As a NotebookLM system adapter
  I want to relay structured JSON events to multiple target webhook endpoints
  So that external targets receive signed and reliable event notifications.

  Scenario: Create and sign a structured JSON webhook event
    Given a WebhookRelayHub with secret "secret123"
    When an event "notebook_created" is created with payload key "notebook_id" and value "nb_101"
    Then the event should contain event_type "notebook_created"
    And the event should contain a valid timestamp and event_id
    And the event signature should verify against secret "secret123"

  Scenario: Register and list multiple webhook endpoints
    Given a WebhookRelayHub instance
    When endpoints "https://example.com/hook1" and "https://example.com/hook2" are added
    Then the relay hub should list 2 registered endpoints
    When endpoint "https://example.com/hook1" is removed
    Then the relay hub should list 1 registered endpoint

  Scenario: Synchronous dispatch of events to endpoints with HMAC signing
    Given a WebhookRelayHub with mock endpoints receiving responses 200
    When an event "export_completed" is dispatched
    Then all endpoints should receive the event with status code 200
    And each dispatch result should be successful with 1 attempt

  Scenario: Retry policy execution on server error
    Given a WebhookRelayHub with a mock endpoint failing with status 503 and max_retries 3
    When an event "sync_failed" is dispatched
    Then the dispatch result should reflect success False
    And the endpoint should have been attempted 3 times

  Scenario: Non-blocking background event dispatch
    Given a WebhookRelayHub with secret "secret123" and mock endpoint returning status 200
    When an event "ingest_finished" is dispatched non-blocking
    Then the background task completes successfully with status 200

  Scenario: HMAC signature verification
    Given a WebhookRelayHub with secret "topsecret"
    When an event is generated and tampered with
    Then signature verification should fail for the tampered event
    And signature verification should succeed for the untampered event

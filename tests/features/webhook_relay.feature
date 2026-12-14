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

  Scenario: Dispatching to a disabled webhook endpoint returns immediate failure
    Given a WebhookRelayHub configured with a disabled endpoint
    When dispatching a test event to the disabled endpoint
    Then the dispatch result should fail with "Endpoint disabled"

  Scenario: Non-retryable 404 response halts retry attempts immediately
    Given a WebhookRelayHub targeting a mock endpoint returning HTTP 404 with max_retries 5
    When dispatching an event that receives HTTP 404
    Then the dispatch should fail after 1 attempt with status_code 404

  Scenario: Asynchronous webhook dispatch delivers events cleanly via dispatch_event_async
    Given a WebhookRelayHub with an async mock transport returning HTTP 200
    When dispatching an event asynchronously via dispatch_event_async
    Then the async dispatch result should succeed

  Scenario: Signature verification returns False when signature key is missing
    Given an unsigned webhook payload dictionary missing the signature field
    When verifying the signature with secret "secret"
    Then verify_signature should return False

  Scenario: WebhookRelayHub context manager handles secret overrides, removals, and transport errors
    Given a WebhookRelayHub used as a context manager with secret "cm_secret"
    When adding an endpoint with secret override, removing a missing URL, dispatching to mixed targets, and hitting a DNS error
    Then endpoint secret overrides, removal booleans, mixed dispatch counts, and transport error capture should behave accurately

  Scenario: Non-blocking webhook dispatch invokes completion callback on success
    Given a WebhookRelayHub with an HTTP 200 mock endpoint and a completion callback
    When dispatching an event non-blocking with the callback
    Then the completion callback should execute once the future resolves

  Scenario: Non-blocking webhook dispatch handles callback exceptions gracefully
    Given a WebhookRelayHub with an HTTP 200 mock endpoint and a failing completion callback
    When dispatching an event non-blocking with the failing callback
    Then the future should resolve cleanly without crashing the caller

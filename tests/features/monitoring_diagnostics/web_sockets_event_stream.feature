Feature: WebSockets Event Stream Hub

  Scenario: Subscribing to live pipeline progress events via WebSocket
    Given a WebSocket connection established to "/ws/status"
    When an ingestion event "ingestion_started" is emitted by the pipeline
    Then the WebSocket client should receive a JSON event payload containing event type and timestamp

  Scenario: Broadcast emitted events to multiple WebSocket clients
    Given multiple WebSocket connections established to "/ws/status"
    When an ingestion event "ingestion_completed" with payload key "doc_id" value "doc_123" is emitted
    Then all connected WebSocket clients should receive the event payload with key "doc_id" value "doc_123"

  Scenario: Disconnect cleanup of WebSocket subscribers
    Given a WebSocket connection established to "/ws/status"
    When the WebSocket client disconnects
    Then the subscriber count in EventHub should decrease and no active subscriber should remain for that connection

Feature: FastAPI Web Dashboard & Event Hub Service
  As a NotebookLM developer or system administrator
  I want a real-time FastAPI web dashboard and event hub service
  So that I can monitor pipeline status, publish events, and stream real-time updates over WebSockets

  Scenario: EventHub registers subscribers and broadcasts events
    Given a fresh EventHub instance
    When a subscriber listener is registered with EventHub
    And an event "pipeline_start" with payload key "stage" value "ingestion" is published
    Then the subscriber should receive the event with type "pipeline_start"
    And get_recent_events should contain 1 event

  Scenario: Requesting health check endpoint
    Given a WebDashboard application with an EventHub
    When requesting "GET" "/health"
    Then the REST response status code should be 200
    And the response JSON should contain status "ok" and version "3.11.0"

  Scenario: Requesting pipeline status endpoint
    Given a WebDashboard application with an EventHub
    When requesting "GET" "/api/v1/status"
    Then the REST response status code should be 200
    And the response JSON should contain status "ok" and version "3.11.0"

  Scenario: Publishing events via REST API endpoint and retrieving events
    Given a WebDashboard application with an EventHub
    When emitting an event "source_ingested" with payload key "source_id" value "doc_101" via "POST" "/api/v1/events/emit"
    Then the REST response status code should be 200
    When requesting "GET" "/api/v1/events"
    Then the REST response status code should be 200
    And the events list should contain an event with type "source_ingested"

  Scenario: Streaming real-time events over WebSocket
    Given a WebDashboard TestClient connected to WebSocket endpoint "/ws/status"
    When emitting an event "batch_complete" with payload key "count" value "5" via "POST" "/api/v1/events/emit"
    Then the WebSocket client should receive a JSON event with type "batch_complete"

  Scenario: Accessing dashboard HTML index page
    Given a WebDashboard application with an EventHub
    When requesting "GET" "/"
    Then the REST response status code should be 200
    And the response content should contain "NotebookBridge Web Dashboard"
    And the response content should contain the live package version
    And the response content should contain "/ws/status"
    And the response content should contain "/ws/metrics"
    And the response content should contain "/api/v1/events/emit"

  Scenario: Enforcing localhost-safe CORS headers by default and disabling credentials on wildcard
    Given a WebDashboard application with default CORS configuration
    When requesting "OPTIONS" "/" with Origin "http://localhost:8550" and Access-Control-Request-Method "GET"
    Then the CORS response header "access-control-allow-origin" should equal "http://localhost:8550"
    And the CORS response header "access-control-allow-credentials" should equal "true"
    When requesting "GET" "/health" with Origin "https://evil.example.com"
    Then the CORS response should not include header "access-control-allow-origin"
    Given a WebDashboard application with wildcard CORS origins
    When requesting "GET" "/health" with Origin "https://example.com"
    Then the CORS response header "access-control-allow-origin" should equal "*"
    And the CORS response should not include header "access-control-allow-credentials"

  Scenario: Creating a WebDashboard uvicorn server without signal handlers
    Given a WebDashboard application with an EventHub
    When creating a dashboard server on host "127.0.0.1" port 0 with install_signals False
    Then the created server should be a uvicorn Server configured for "127.0.0.1" port 0 without signal capture

  Scenario: Serving WebDashboard via package-exported helper
    Given a WebDashboard application with an EventHub
    When invoking serve_web_dashboard from notebookbridge.gui on host "127.0.0.1" port 8000
    Then the uvicorn server should be created with signal handling enabled and started via run

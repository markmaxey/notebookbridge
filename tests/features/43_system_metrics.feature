Feature: System Metrics Collection and Observability Router
  As a NotebookLM system administrator or client application
  I want a system metrics collector service and real-time observability endpoints
  So that I can monitor CPU, RAM, vector count, and search latency via REST and WebSockets

  Scenario: Collect system performance metrics
    Given a fresh SystemMetricsCollector instance
    When search latency is recorded as 45.2 milliseconds
    And vector count is set to 150
    And CPU percent is set to 12.5
    And RAM usage MB is set to 256.0
    Then the collected metrics should reflect CPU 12.5, RAM 256.0, vector count 150, and latency 45.2

  Scenario: Requesting system metrics via REST API endpoint
    Given a WebDashboard application with a SystemMetricsCollector
    When search latency is recorded as 28.4 milliseconds
    And vector count is set to 300
    And requesting "GET" "/api/v1/metrics"
    Then the REST response status code should be 200
    And the response metrics JSON should contain vector count 300 and search latency 28.4

  Scenario: Streaming real-time system metrics over WebSocket
    Given a fresh SystemMetricsCollector instance
    When search latency is recorded as 15.0 milliseconds
    And vector count is set to 500
    And a WebDashboard TestClient connected to metrics WebSocket endpoint "/ws/metrics"
    Then the WebSocket client should receive a metrics JSON payload with vector count 500

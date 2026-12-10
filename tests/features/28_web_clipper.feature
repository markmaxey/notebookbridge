Feature: Lightweight Web Clipper Endpoint
  As a NotebookLM integration client
  I want a background HTTP endpoint to receive clipped web content
  So that web pages are cleaned and registered in ingestion state

  Scenario: Processing valid web clip payload with bearer token authentication
    Given a WebClipperEndpoint configured with auth token "secret123" and an IngestionState
    When sending a clip payload with URL "https://example.com/article" and HTML content "<h1>Title</h1><p>Body text</p>" and bearer token "secret123"
    Then the clip request should succeed
    And the HTML content should be cleaned to markdown
    And the source document should be registered in IngestionState

  Scenario: Health check endpoint returns status ok
    Given a WebClipperEndpoint running on a local port
    When requesting the health check endpoint "/api/health"
    Then the health check response should have status 200 and status "ok"

  Scenario: Rejecting web clip request with missing or invalid bearer token
    Given a WebClipperEndpoint configured with auth token "secret123" and an IngestionState
    When sending a clip payload with URL "https://example.com/article" and token "invalid_token"
    Then the clip request should be rejected with status 401 Unauthorized

  Scenario: Rejecting web clip payload missing required URL field
    Given a WebClipperEndpoint configured without auth token
    When sending a clip payload missing the URL field
    Then the clip request should be rejected with status 400 Bad Request

  Scenario: Server lifecycle start and stop management
    Given a WebClipperEndpoint configured on port 0
    When starting the endpoint server
    Then the server should report running status True
    When stopping the endpoint server
    Then the server should report running status False

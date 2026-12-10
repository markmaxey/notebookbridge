Feature: Interactive Dashboard RAG UI
  As a NotebookLM user
  I want to execute RAG queries, semantic searches, and check vector statistics via REST API and Web UI
  So that I can interactively inspect synthesized context and indexed document chunks

  Scenario: Executing RAG query via REST API endpoint
    Given a WebDashboard application with indexed sample documents
    When a RAG query POST request is sent to "/api/v1/rag/query" with query "What is NotebookLM architecture?"
    Then the REST response status code should be 200
    And the response payload should contain "query", "synthesis_text", "citations", and "context_chunks"

  Scenario: Executing semantic search via REST API endpoint
    Given a WebDashboard application with indexed sample documents
    When a search POST request is sent to "/api/v1/search" with query "FastAPI dashboard"
    Then the REST response status code should be 200
    And the response payload should contain "hits" and "total_hits"

  Scenario: Querying vector statistics via REST API endpoint
    Given a WebDashboard application with indexed sample documents
    When requesting GET "/api/v1/vectors/stats"
    Then the REST response status code should be 200
    And the response payload should contain index statistics

  Scenario: Accessing interactive RAG Playground HTML UI
    Given a WebDashboard application
    When requesting GET "/"
    Then the REST response status code should be 200
    And the response body should contain "RAG Search Playground"

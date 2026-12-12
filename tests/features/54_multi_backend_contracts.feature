Feature: Multi-Backend Gateway Offline Contract Test Suite
  As a software engineer
  I want to verify REST, WebSocket, and Obsidian vault contracts against offline mock backends
  So that multi-target ingestion (AnythingLLM, Local RAG, Obsidian) remains resilient and schema-compliant.

  Scenario: Validating AnythingLLM REST API contract and workspace ingestion
    Given an offline AnythingLLM FastAPI mock server with REST and WebSocket endpoints
    When AnythingLLMProvider ensures workspace "Research Workspace" exists and ingests a document
    Then the workspace REST response schema complies with AnythingLLM API specifications
    And the document ingestion endpoint returns HTTP status 200 with document ID
    And the WebSocket stream emits real-time ingestion status events

  Scenario: Validating Local RAG vector DB ingestion contract
    Given an offline Local RAG vector DB FastAPI mock server
    When LocalRAGProvider creates vector collection "technical_docs" and ingests source document chunks
    Then the collection creation REST endpoint returns valid collection ID
    And document chunk vector ingestion payload schema matches Local RAG API contract
    And querying collection metadata confirms document count is updated

  Scenario: Validating Obsidian knowledge vault formatting and front-matter integrity
    Given a source document with title "Multi-Backend Architecture" and context metadata
    When ObsidianExporter formats the document into an Obsidian vault directory
    Then the note contains valid YAML front matter with title, created date, and breadcrumbs
    And internal cross-references are converted to valid Obsidian [[wikilinks]]
    And the vault index file "_Vault_Index.md" lists the exported note

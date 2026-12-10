Feature: Local RAG Pipeline Service
  As a NotebookLM assistant
  I want to perform retrieval-augmented generation using vector search context
  So that users receive synthesized responses grounded in source documents with citations

  Scenario: Assembling RAG prompt context and citations for local query
    Given indexed vector documents about "NotebookLM Ingestion Policy"
    When a RAG query "What is the policy for robots.txt?" is submitted to RAGPipelineService
    Then the pipeline should retrieve top matching document chunks
    And assemble a structured RAG prompt containing source citations
    And produce a RAGResponse with valid citations and context chunks

  Scenario: RAG query with metadata filter and custom top_k
    Given a RAG pipeline service with documents indexed under categories "science" and "cooking"
    When executing a RAG query "cooking recipe" with top_k 2 and metadata filter category "cooking"
    Then the RAGResponse context chunks should contain at most 2 items
    And all context chunks in the RAGResponse should match category "cooking"

  Scenario: RAG query when vector store is empty or has no matches
    Given an empty RAG pipeline service
    When executing a RAG query "unmatched query"
    Then the RAGResponse context chunks and citations should be empty
    And the synthesis text should indicate no relevant context was found

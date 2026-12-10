Feature: Vector Store and Semantic Search Engine
  As a NotebookLM knowledge assistant
  I want to chunk documents, generate embeddings, store vector representations, and query with metadata filtering
  So that I can perform fast, accurate semantic search across indexed sources

  Scenario: Document chunking and indexing
    Given a vector search engine instance
    When indexing a document with source_id "doc_101" and long text content using chunk size 50 and overlap 10
    Then the document should be split into multiple chunks with correct character spans and token counts
    And all generated chunks and embeddings should be stored in the vector store

  Scenario: Semantic similarity search returning ranked hits
    Given a vector search engine with indexed documents about Python and baking
    When searching for query "Python machine learning" with top_k 2
    Then the search results should return top ranked hits sorted by similarity score descending
    And the top hit should correspond to the Python data science document

  Scenario: Metadata filtering on search results
    Given a vector search engine with documents indexed under different categories
    When searching for query "data" with metadata filter category "science"
    Then search results should only include document chunks matching the metadata filter

  Scenario: Index statistics
    Given a vector search engine with 2 indexed documents
    When requesting index statistics
    Then the index stats should accurately report total_chunks and total_embeddings

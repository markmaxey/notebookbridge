Feature: Disk-Backed SQLite Vector Storage & Retrieval
  Scenario: Persistent vector indexing and cross-session retrieval
    Given a temporary SQLite database vector store
    When 5 document chunks with embeddings are indexed into the SQLite store
    And the vector store instance is closed and re-opened from disk
    Then querying the store with a vector should return the top matching chunk
    And the total indexed chunk count should equal 5

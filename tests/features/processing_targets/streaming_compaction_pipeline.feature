Feature: 21.3 Streaming Buffer & Zero-Copy Compaction Pipeline

  Scenario: Streaming large document bundle compaction under memory budget
    Given a high-volume document stream exceeding standard buffer memory caps
    When the zero-copy streaming compactor processes the stream
    Then paragraph deduplication and boilerplate scrubbing execute in chunked streams
    And peak memory consumption remains below the configured memory budget

  Scenario: Preserving document boundary integrity during zero-copy streaming
    Given multiple source documents passing through the streaming compactor
    When content chunks are merged and deduplicated
    Then document boundaries and YAML frontmatter metadata tags are preserved intact

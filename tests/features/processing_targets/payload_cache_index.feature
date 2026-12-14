Feature: 21.2 Content-Addressed Payload Cache & Fast In-Memory Digest Index

  Scenario: Bypassing re-parsing for cached document matching content payload hash
    Given a source document payload that was previously parsed and stored in the payload cache
    When the ingestion pipeline encounters the identical content payload digest
    Then the cached parsed result is retrieved directly without re-parsing

  Scenario: Cache invalidation on configuration or payload modification
    Given a cached document payload whose content or parsing configuration is modified
    When the ingestion pipeline processes the updated document
    Then the payload cache invalidates the stale entry and re-parses the fresh content

  Scenario: PayloadCache persists and reloads binary payloads on disk
    Given a PayloadCache instance backed by a temporary cache directory
    When storing, invalidating, and reloading binary content bytes
    Then the cache should compute matching digests and retrieve the binary result from disk

  Scenario: PayloadCache supports explicit invalidation by content, doc_id, and clear
    Given a PayloadCache instance with multiple cached documents
    When calling invalidate, invalidate_doc, and clear
    Then stale entries should be evicted accurately and missing doc_ids should return False

Feature: Extractor and Compactor Logical and Content Hash Invariants

  Scenario: BoilerplateFilter clean_html produces deterministic output and valid SourceDocument hashes
    Given raw HTML containing main article content and layout boilerplate tags
    When BoilerplateFilter cleans the HTML twice and wraps each result in a SourceDocument
    Then both SourceDocuments should have identical non-empty content, content_hash, and logical_hash
    And each SourceDocument content_hash should equal ContentHash from_payload of its content

  Scenario: BoilerplateFilter clean_html handles empty and whitespace HTML with valid empty hash
    Given empty and whitespace-only HTML payloads
    When BoilerplateFilter cleans the empty payloads and wraps them in SourceDocuments
    Then every resulting SourceDocument should have empty content and valid empty content_hash and logical_hash

  Scenario: html_cleaner clean_html_to_markdown produces deterministic output and valid SourceDocument hashes
    Given raw HTML containing main article content and layout boilerplate tags
    When clean_html_to_markdown extracts markdown twice and wraps each result in a SourceDocument
    Then both SourceDocuments should have identical non-empty content, content_hash, and logical_hash
    And each SourceDocument content_hash should equal ContentHash from_payload of its content

  Scenario: html_cleaner clean_html_to_markdown handles empty HTML with valid empty hash
    Given empty and whitespace-only HTML payloads
    When clean_html_to_markdown extracts the empty payloads and wraps them in SourceDocuments
    Then every resulting SourceDocument should have empty content and valid empty content_hash and logical_hash

  Scenario: SourcePruningEngine scrub_patterns refreshes content_hash after removing noise patterns
    Given source documents containing regex-removable noise banners
    When SourcePruningEngine scrubs the configured noise patterns
    Then every resulting document content_hash should equal ContentHash from_payload of its content
    And the scrubbed document logical_hash should match from_logical_payload of its cleaned content

  Scenario: SourcePruningEngine scrub_patterns preserves logical_hash when no noise patterns are configured
    Given source documents with CRLF line endings and trailing spaces
    When SourcePruningEngine runs scrub_patterns with no noise patterns
    Then every resulting document should preserve both content_hash and logical_hash

  Scenario: SourcePruningEngine prune_and_compact returns empty list when all documents are pruned
    Given source documents that all fail the minimum word count rule
    When SourcePruningEngine runs prune and prune_and_compact
    Then both prune and prune_and_compact should return empty lists

  Scenario: SourcePruningEngine prune_and_compact maintains valid composite_hash on scrubbed bundles
    Given source documents containing regex-removable noise banners
    When SourcePruningEngine runs prune_and_compact with noise patterns configured
    Then every resulting bundle composite_hash should equal ContentHash from_payload of its content

  Scenario: StreamingCompactor process_stream refreshes content_hash after boilerplate and duplicate removal
    Given a stream of source documents containing HTML noise, boilerplate, and duplicate paragraphs
    When StreamingCompactor processes the document stream
    Then every compacted document content_hash should equal ContentHash from_payload of its content
    And every compacted document logical_hash should match from_logical_payload of its content

  Scenario: StreamingCompactor process_stream maintains valid content_hash when all body paragraphs are boilerplate
    Given a stream containing a single document whose body is entirely boilerplate
    When StreamingCompactor processes the document stream
    Then the compacted document should remain header-only with valid content_hash and logical_hash

  Scenario: StreamingCompactor process_stream produces identical logical_hash across CRLF and trailing-space variants
    Given two equivalent source documents differing only in CRLF line endings and trailing spaces
    When StreamingCompactor processes each document in separate streams
    Then both compacted documents should have valid content_hash values and identical logical_hash

  Scenario: SingleNotebookCompactionEngine split_oversized_document maintains valid content_hash on every part
    Given an oversized source document exceeding the word limit
    When SingleNotebookCompactionEngine splits the oversized document
    Then every split part should have content_hash equal to ContentHash from_payload of its content
    And unsplit documents should preserve their original content_hash and logical_hash

  Scenario: SingleNotebookCompactionEngine strip_boilerplate wrapped in SourceDocument handles empty and boilerplate-only content
    Given empty and boilerplate-only raw text inputs
    When SingleNotebookCompactionEngine strips boilerplate and wraps results in SourceDocuments
    Then every resulting SourceDocument should have empty content and valid empty content_hash and logical_hash

  Scenario: SingleNotebookCompactionEngine compact_notebook returns empty bundles for empty source list
    Given an empty source list for single-notebook compaction
    When SingleNotebookCompactionEngine compacts the empty source list
    Then the compaction result should report no changes needed and zero bundles

  Scenario: SingleNotebookCompactionEngine compact_notebook maintains valid hashes when all sources are boilerplate
    Given source documents whose content is entirely boilerplate
    When SingleNotebookCompactionEngine compacts them with dry_run enabled
    Then every resulting bundle composite_hash should equal ContentHash from_payload of its content

  Scenario: SingleNotebookCompactionEngine _persist_mutation_state stores logical_hash matching from_logical_payload for active documents
    Given an active source document with CRLF line endings and extra spaces
    When SingleNotebookCompactionEngine persists mutation state for the active document
    Then the persisted active document state entry logical_hash should equal ContentHash from_logical_payload of its content

  Scenario: SingleNotebookCompactionEngine _persist_mutation_state stores logical_hash matching from_logical_payload for consolidated bundles
    Given a consolidated bundle with CRLF line endings and extra spaces
    When SingleNotebookCompactionEngine persists mutation state for the consolidated bundle
    Then the persisted bundle state entry logical_hash should equal ContentHash from_logical_payload of its content

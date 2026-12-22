@iter9 @services @hardening
Feature: Iteration 9 Services, Frontmatter, and Cache Hardening
  As a NotebookBridge maintainer
  I want metrics overrides, frontmatter splitting, payload cache digest validation, and diff section parsing to handle adversarial inputs safely
  So that metadata, cached payloads, metrics, and diffs remain accurate and uncorrupted

  Scenario: SystemMetricsCollector sanitizes non-finite and out-of-range manual overrides
    Given a fresh SystemMetricsCollector for manual override testing
    When manual CPU and RAM overrides are set to NaN, Infinity, negative, and out-of-range values
    Then collected metrics remain finite and within valid CPU and RAM bounds

  Scenario: MetadataAuditService parses frontmatter with UTF-8 BOM, empty block, and embedded delimiters
    Given source documents with UTF-8 BOM, empty frontmatter, CRLF line endings, and embedded YAML delimiters
    When MetadataAuditService audits the documents against an empty ledger
    Then frontmatter metadata is preserved and content hashes match the exact document bodies

  Scenario: StreamingCompactor handles UTF-8 BOM, empty frontmatter, inline delimiters, and embedded YAML delimiters
    Given streaming documents with UTF-8 BOM, empty frontmatter, inline triple dashes, embedded YAML delimiters, and unclosed frontmatter
    When StreamingCompactor processes the document stream
    Then each compacted document has a single valid YAML frontmatter block and preserved body text

  Scenario: PayloadCache rejects path-traversal digests in invalidate_digest and disk operations
    Given a PayloadCache alongside a sibling JSON and binary file outside cache_dir
    When path-traversal digests are passed to invalidate_digest, _load_from_disk, and _save_to_disk
    Then the sibling files remain untouched and no data leaks outside cache_dir

  Scenario: PayloadCache tracks doc_id when process hits an already-cached shared digest
    Given a PayloadCache populated with a shared payload under doc_id d1
    When process is called for doc_id d2 with the same payload and then updated to new content
    Then the second update invalidates doc_id d2 while preserving the shared digest for d1

  Scenario: ContentDiffAnalyzer ignores single-line triple-backtick inline code when parsing headings
    Given a Markdown document containing single-line triple-backtick inline code before a heading
    When ContentDiffAnalyzer computes a delta against an empty baseline
    Then headings after the inline code line are detected as distinct sections

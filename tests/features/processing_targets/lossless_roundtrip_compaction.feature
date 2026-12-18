Feature: 36.2 Lossless Compaction Framing and Round-Trip Verification
  As a NotebookBridge operator
  I want compacted bundles to preserve every source's exact content and YAML metadata
  So that I can verify zero data loss before uploading and restore original sources verbatim

  Scenario: Assert compacted bundle preserves all input content and metadata prior to upload
    Given multiple SourceDocuments with distinct YAML metadata, code blocks, and indentation
    When SingleNotebookCompactionEngine compacts the documents with lossless framing
    Then verify_lossless_roundtrip passes prior to remote upload
    And a deliberately truncated or altered bundle raises CompactionIntegrityError and blocks remote upload

  Scenario: Round-trip compact and uncompact restores original source content and metadata verbatim
    Given SourceDocuments including an oversized document exceeding MAX_BUNDLE_WORD_LIMIT
    When ConsolidationService compacts the documents into LosslessBundleCodec bundles and calls uncompact
    Then uncompact restores every SourceDocument's content and YAML metadata verbatim ordered by part_index

Feature: Iteration 8 Clustering, Citation, Metadata Audit, and Consolidation Boundary Invariants

  Scenario: SemanticClusteringEngine rejects invalid similarity_threshold in constructor and override
    Given a SemanticClusteringEngine with default settings
    When clustering documents or initializing with invalid similarity thresholds
    Then each invalid threshold raises ValidationError including on empty documents

  Scenario: CitationVerificationService rejects duplicate source_id nodes and invalid min_confidence
    Given a CitationVerificationService instance
    When building a lineage graph with duplicate source_id documents or invalid min_confidence
    Then ValidationError is raised instead of silently overwriting nodes or ignoring thresholds

  Scenario: MetadataAuditService avoids literal None source_id and empty-id ledger collisions
    Given a document with null frontmatter source_id and a document with empty source_id
    And a sync ledger containing entries for literal none and empty source_id
    When auditing metadata against the ledger
    Then no spurious ledger content_hash issue is emitted for literal none or empty source_id

  Scenario: MetadataAuditService preserves frontmatter location and content_type and matches normalized IDs on repair
    Given a document with frontmatter resource_location and content_type but missing timestamp
    When auditing and applying approved fixes with a backslash-normalized issue source_id
    Then repaired document preserves resource_location and content_type and repairs timestamps

  Scenario: ConsolidationService rejects boolean and non-integer bounds
    Given sample documents for consolidation
    When passing bool or float values for max_words, default_max_words, or target_capacity
    Then ConsolidationError is raised in every case

  Scenario: ConsolidationService uncompact rejects non-dict frontmatter, invalid integer fields, and inconsistent total_parts
    Given corrupted lossless bundles with list frontmatter, bad integer fields, bad breadcrumbs, and mismatched total_parts
    When uncompacting each bundle
    Then CompactionIntegrityError is raised for structural corruption and non-list breadcrumbs degrade cleanly

  Scenario: MultiNotebookConsolidationEngine guards non-sequence dict docs, None object attrs, and NFC destination collisions
    Given a MultiNotebookConsolidationEngine instance
    When extracting malformed dict documents, converting objects with None attributes, and checking NFC/NFD collisions
    Then non-sequence documents are ignored safely, None attributes do not become literal None, and Unicode collisions are caught

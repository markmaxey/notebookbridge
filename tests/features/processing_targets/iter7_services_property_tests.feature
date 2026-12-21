Feature: Iteration 7 property-based service invariants

  @processing_targets
  Scenario: Validate library folder names allow double dots inside segments and reject traversal
    Given a fresh SourceLibraryService workspace
    When Hypothesis fuzzes folder names with embedded double dots, traversal segments, unicode, and NUL bytes
    Then embedded double dots are accepted while traversal segments and invalid characters raise ValidationError

  @processing_targets
  Scenario: SourceLibraryService write_source and index_workspace stay consistent across unicode content
    Given a fresh SourceLibraryService workspace
    When Hypothesis writes and indexes documents with varied titles and bodies
    Then each written document is indexed with matching body hash and frontmatter round-trips cleanly

  @processing_targets
  Scenario: DeduplicationService hash determinism and logical hash duplicate detection
    Given a DeduplicationService instance
    When Hypothesis checks hash determinism and legacy allow_url_update False duplicate matching
    Then hashes are deterministic and logically equivalent entries are detected as duplicates

  @processing_targets
  Scenario: RedundancyPruningService preserves invariants and does not mutate inputs
    Given a RedundancyPruningService instance
    When Hypothesis prunes near-duplicates and deduplicates paragraphs across varied documents
    Then results are deterministic, bounded, and do not mutate caller lists

  @processing_targets
  Scenario: SourcePruningEngine handles malformed URLs, empty inputs, and relevance bounds
    Given a SourcePruningEngine instance
    When Hypothesis checks malformed URLs, boilerplate ratios, and relevance scores
    Then no unexpected exceptions occur and all scores remain within zero to one

  @processing_targets
  Scenario: SemanticClusteringEngine guarantees complete partition and bounded cosine similarity
    Given a SemanticClusteringEngine instance
    When Hypothesis clusters empty, singleton, identical, and unicode document collections
    Then every document belongs to exactly one cluster and similarity stays within zero to one

  @processing_targets
  Scenario: ContentDiffAnalyzer satisfies identity invariant and handles unicode and empty inputs
    Given a ContentDiffAnalyzer instance
    When Hypothesis computes deltas for identical, empty, and unicode document pairs
    Then identical inputs produce UNCHANGED status with empty unified diff

  @processing_targets
  Scenario: CitationVerificationService similarity is symmetric, normalized, and bounded
    Given a CitationVerificationService instance
    When Hypothesis computes similarity and builds lineage graphs for varied texts
    Then similarity is symmetric in zero to one and NFC-equivalent texts match identically

  @processing_targets
  Scenario: PayloadCache round-trips serializable values, evicts corrupt JSON, and avoids collisions
    Given a temporary PayloadCache directory
    When Hypothesis exercises put, get, invalidate, and corrupt disk entry handling
    Then cache digests are deterministic, corrupt entries are evicted, and stored values round-trip

Feature: 12.5 Source Pruning and Automatic Bundle Compaction Engine

  Scenario: Metadata filtering by domain blacklist
    Given a list of source documents with clean and blacklisted domains
    When the SourcePruningEngine filters by metadata with domain blacklist "spam.com"
    Then the blacklisted documents should be removed from the candidate list

  Scenario: Metadata filtering by date bounds and word count limit
    Given a list of source documents with various creation dates and word counts
    When the SourcePruningEngine filters by metadata with date bounds from "2026-01-01" to "2026-12-31" and min word count 10
    Then out of bounds and short documents should be filtered out

  Scenario: Pattern scrubbing of regex noise from documents
    Given a list of source documents containing promotional noise patterns
    When the SourcePruningEngine scrubs noise patterns with pattern "ADVERTISEMENT:.*"
    Then the advertisement text should be removed from the document content

  Scenario: Semantic relevance threshold filtering against a target query
    Given a list of source documents with topic-specific content
    When the SourcePruningEngine filters by relevance for query "quantum computing" with minimum score 0.1
    Then irrelevant documents should be pruned

  Scenario: Full pruning pipeline and post-pruning bundle compaction
    Given a raw list of mixed valid, blacklisted, and noisy source documents
    When the SourcePruningEngine executes prune and compact with notebook name "TechDigest" and max words 500
    Then remaining valid documents are compacted into consolidated source bundles

  Scenario: Boilerplate ratio filtering and input validation bounds
    Given a document with high boilerplate text ratio
    When the SourcePruningEngine is configured with max boilerplate ratio 0.1
    Then the document exceeding the boilerplate threshold is pruned

  Scenario: Validation error handling for invalid pruning engine parameters
    Given invalid initialization parameters for SourcePruningEngine
    When initializing SourcePruningEngine with invalid bounds
    Then a ValidationError should be raised

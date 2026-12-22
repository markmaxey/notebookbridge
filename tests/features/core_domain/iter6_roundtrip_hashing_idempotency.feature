Feature: Iteration 6 round-trip serialization, hashing, normalization, and idempotency invariants
  As a NotebookBridge maintainer
  I want deterministic round-trip serialization, normalization-aware hashing, and idempotent services
  So that consolidation, compaction, pruning, auditing, clustering, and diffing preserve data integrity

  Scenario: Lossless bundle round-trip preserves unicode, YAML-special titles, HTML-special IDs, and edge whitespace
    Given diverse source documents with unicode, special IDs, empty content, CRLF, and leading newlines
    When the documents are consolidated losslessly and uncompacted
    Then every restored document matches the original ID, title, content, and hash verbatim

  Scenario: Lossless multi-part round-trip restores oversized CRLF and unicode documents byte-for-byte
    Given an oversized source document containing CRLF paragraph breaks and unicode text
    When the document is split losslessly into multiple bundles and uncompacted
    Then the restored document content equals the original content byte-for-byte

  Scenario: LocalNotebookExporter frontmatter preserves origin metadata, tags, and YAML scalar types
    Given a source document with tags, origin_provider, origin_uri, and string-typed boolean and numeric fields
    When LocalNotebookExporter renders its YAML frontmatter
    Then parsing the frontmatter with safe_load preserves all fields and exact string types

  Scenario: MetadataAuditService repair handles YAML null values without dropping metadata fields
    Given a document whose YAML frontmatter contains null timestamps and rich ContextMetadata
    When MetadataAuditService applies audit fixes with approval
    Then valid metadata timestamps, sender, subject, duration_seconds, and boolean flags are preserved

  Scenario: MetadataAuditService rejects internal Z characters in ISO timestamps while accepting trailing Z
    Given valid and malformed ISO-8601 timestamp strings with Z characters
    When MetadataAuditService validates each timestamp string
    Then trailing Z UTC timestamps pass and internal or repeated Z timestamps fail

  Scenario: Logical content hashing is invariant across line endings and Unicode NFC/NFD forms
    Given text variants differing only in CRLF, CR, LF, and Unicode NFC versus NFD normalization
    When logical content hashes are computed for each variant and a distinct payload
    Then all equivalent variants produce the same hash and the distinct payload produces a different hash

  Scenario: CitationVerificationService matches equivalent Unicode NFC and NFD text identically
    Given transcript and source text differing only in Unicode NFC versus NFD normalization
    When CitationVerificationService computes text similarity
    Then the similarity score is 1.0

  Scenario: DeduplicationService classifies NFC/NFD and CRLF/LF variants as unchanged for the same source ID
    Given an ingested state entry recorded with NFC LF content
    When DeduplicationService classifies an updated source with the same ID and NFD CRLF content
    Then the source change status is UNCHANGED

  Scenario: StreamingCompactor splits CRLF and CR paragraphs properly without dropping valid content
    Given a source document with CRLF paragraph breaks containing valid paragraphs and one boilerplate banner
    When StreamingCompactor processes the stream
    Then valid paragraphs are preserved, the boilerplate banner is scrubbed, and duplicates are removed

  Scenario: StreamingCompactor is idempotent across repeated invocations
    Given a stream of documents with boilerplate and duplicate paragraphs
    When StreamingCompactor processes the stream twice consecutively
    Then the second pass produces identical document contents and zero additional removals

  Scenario: SingleNotebookCompactionEngine counts removed duplicate paragraphs on CRLF documents
    Given a source document with duplicate paragraphs separated by CRLF blank lines
    When SingleNotebookCompactionEngine compacts the notebook in dry-run mode
    Then the diff summary reports a positive removed_duplicate_paragraphs count

  Scenario: SourcePruningEngine pruning pipeline is idempotent and clamps relevance scores within bounds
    Given source documents with matching query terms and optional noise patterns
    When SourcePruningEngine computes relevance scores and runs pruning twice
    Then every relevance score stays within 0.0 to 1.0 and pruning twice yields identical output

  Scenario: SourcePruningEngine domain blacklist matches URLs with explicit port numbers
    Given a SourcePruningEngine with a blacklisted domain
    When checking URLs with standard ports, explicit ports, subdomains, and benign domains
    Then blacklisted hosts with or without explicit ports are rejected while benign hosts pass

  Scenario: SemanticClusteringEngine produces deterministic cluster titles regardless of document order
    Given two related documents with tied term weights
    When SemanticClusteringEngine clusters the documents in both input orders
    Then the resulting cluster titles are identical

  Scenario: ContentDiffAnalyzer satisfies identity, symmetry, and preserves colliding numbered headings
    Given baseline and current Markdown documents including duplicate headings and a literal numbered heading
    When ContentDiffAnalyzer computes identity, forward, reverse diffs, and parses sections
    Then identity diff is UNCHANGED, forward and reverse diffs are symmetric, and no heading is overwritten

  Scenario: ConsolidationService slugify produces deterministic hashes for equivalent titles
    Given notebook names with unicode, punctuation, and mixed casing
    When ConsolidationService generates slugs repeatedly
    Then identical inputs always yield identical slugs and distinct inputs do not collide

  Scenario: Empty inputs across services produce clean empty results
    Given empty document collections for compaction, clustering, pruning, citation, and diffing
    When each service processes the empty input
    Then each service returns an empty or unchanged result without raising errors

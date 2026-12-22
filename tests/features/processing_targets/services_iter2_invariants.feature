Feature: Processing Target Services Iteration 2 Invariants
  As a document processing pipeline
  I want boundary, NaN, sanitization, and round-trip invariants enforced across services
  So that malformed or extreme inputs cannot cause crashes, bypass guardrails, or lose data

  Scenario: ContentLossGuardrail rejects NaN retention threshold
    Given a NaN retention threshold
    When constructing ContentLossGuardrail with that threshold
    Then a ValidationError should be raised

  Scenario: SourcePruningEngine rejects NaN relevance and boilerplate thresholds
    Given NaN relevance and boilerplate threshold parameters
    When constructing SourcePruningEngine with those thresholds
    Then a ValidationError should be raised for each parameter

  Scenario: ConsolidationService FILL_CAPACITY rejects negative target capacity
    Given a list of 5 source documents for consolidation
    When consolidating in FILL_CAPACITY mode with target capacity -1
    Then a ConsolidationError should be raised

  Scenario: Lossless bundle round-trip preserves explicitly empty document title
    Given a source document with an explicit id and an empty title
    When consolidating losslessly and uncompacting the resulting bundle
    Then the restored document title should remain empty and content should match verbatim

  Scenario: split_oversized_document rejects non-positive max_words
    Given a source document with sample text
    When calling split_oversized_document with max_words 0 and -5
    Then a ValidationError should be raised in both cases

  Scenario: compute_slot_aware_max_words rejects negative counts and non-positive max words
    Given invalid negative bundle counts, negative words, or non-positive configured max words
    When calling compute_slot_aware_max_words with each invalid input
    Then a ValidationError should be raised in every case

  Scenario: create_local_backup sanitizes URL and traversal characters in document ids
    Given source documents with slash URL and parent-traversal identifiers
    When creating a local backup directory
    Then all backup files are written safely inside the backup directory without errors

  Scenario: LocalNotebookExporter preserves md suffix and prevents filename collisions
    Given source documents whose ids collide after punctuation stripping or end with dot md
    When extracting notebook sources with LocalNotebookExporter
    Then every document is written to a distinct markdown file preserving the md suffix cleanly

  Scenario: ContentDiffAnalyzer keeps code fences open across mismatched fence markers
    Given markdown content containing tilde markers inside a backtick code fence
    When computing a delta with ContentDiffAnalyzer
    Then headings inside the fenced code block are not parsed as document sections

  Scenario: SemanticClusteringEngine rejects NaN or out-of-range similarity threshold
    Given invalid similarity threshold values including NaN, negative, and greater than one
    When constructing SemanticClusteringEngine with each invalid threshold
    Then a ValidationError should be raised in every case

  Scenario: SemanticClusteringEngine cosine similarity handles infinite vectors safely
    Given term vectors containing infinite weights
    When computing cosine similarity with SemanticClusteringEngine
    Then the result should be finite and within zero to one

  Scenario: DeduplicationService handles None URL attributes on entries and source metadata
    Given a state entry and source metadata whose url fields are None
    When classifying source changes with DeduplicationService
    Then classification completes cleanly without raising AttributeError

  Scenario: LosslessBundleCodec split_preserving_text round-trips arbitrary Unicode text
    Given Hypothesis-generated Unicode text and positive word caps
    When splitting text with LosslessBundleCodec.split_preserving_text
    Then concatenating the chunks reproduces the exact original text within word limits

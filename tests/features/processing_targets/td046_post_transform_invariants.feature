Feature: TD-046 Post-Transform Content Hash Invariants

  Scenario: prune_near_duplicates preserves content_hash invariant on retained documents
    Given overlapping source documents with a near-duplicate pair
    When RedundancyPruningService prunes near-duplicates
    Then every retained document content_hash should equal ContentHash from_payload of its content

  Scenario: deduplicate_paragraphs refreshes content_hash after removing intra-document duplicates
    Given a single source document containing repeated paragraphs
    When RedundancyPruningService deduplicates paragraphs within the document
    Then the resulting document content_hash should equal ContentHash from_payload of its content

  Scenario: deduplicate_paragraphs_across_documents refreshes content_hash on overlapping documents
    Given overlapping source documents sharing an identical long paragraph
    When RedundancyPruningService deduplicates paragraphs across documents
    Then every resulting document content_hash should equal ContentHash from_payload of its content

  Scenario: consolidate_multi_notebooks maintains valid hashes on deduplicated bundles
    Given two source notebooks containing overlapping paragraphs
    When MultiNotebookConsolidationEngine consolidates them with dry_run enabled
    Then every resulting bundle composite_hash should equal ContentHash from_payload of its content

  Scenario: SingleNotebookCompactionEngine compact_notebook maintains valid bundle hashes
    Given overlapping source documents for single-notebook compaction
    When SingleNotebookCompactionEngine compacts them with lossless disabled
    Then every resulting bundle composite_hash should equal ContentHash from_payload of its content

  Scenario: SourcePruningEngine prune_and_compact maintains valid bundle hashes
    Given overlapping source documents with prunable boilerplate text
    When SourcePruningEngine runs prune_and_compact
    Then every resulting bundle composite_hash should equal ContentHash from_payload of its content

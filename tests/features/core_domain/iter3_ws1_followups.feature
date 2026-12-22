Feature: Iteration 3 WS-1 follow-up bug fixes

  Scenario: Watchlist load_entries raises StateError on non-ENOENT OSError and UnicodeDecodeError
    Given an AtomicWatchlistRepository backed by an existing watchlist file
    When load_entries encounters a non-ENOENT PermissionError
    Then load_entries should raise StateError
    When load_entries encounters an ENOENT OSError
    Then load_entries should return an empty list
    When load_entries encounters invalid UTF-8 bytes
    Then load_entries should raise StateError mentioning corruption

  Scenario: Watchlist load_baseline raises StateError on non-ENOENT OSError and returns None on ENOENT
    Given an AtomicWatchlistRepository with a saved baseline snapshot
    When load_baseline encounters a non-ENOENT PermissionError
    Then load_baseline should raise StateError
    When load_baseline encounters an ENOENT OSError
    Then load_baseline should return None
    When load_baseline reads a missing entry id
    Then load_baseline should return None

  Scenario: CitationVerificationService classifies exact 0.8 match as DIRECT_MATCH and 0.75 as PARAPHRASED
    Given a CitationVerificationService and source document with five distinct words
    When building a lineage graph for a transcript segment with exact 0.8 similarity
    Then the citation edge should have link_type DIRECT_MATCH and confidence_score 0.8
    When building a lineage graph for a transcript segment with 0.75 similarity
    Then the citation edge should have link_type PARAPHRASED and confidence_score 0.75

  Scenario: validate_merge_destination_name rejects empty and whitespace-only names even with allow_overwrite
    When validating empty and whitespace-only merge destination names
    Then every blank destination name should return invalid with empty suggestion
    When validating a padded valid merge destination name
    Then the valid destination name should be returned stripped

  Scenario: consolidate_multi_notebooks rejects whitespace-only destination names with clear error
    Given a MultiNotebookConsolidationEngine and a sample source notebook
    When consolidating into a whitespace-only destination name with collision checks enabled
    Then ConsolidationError should mention empty or whitespace-only

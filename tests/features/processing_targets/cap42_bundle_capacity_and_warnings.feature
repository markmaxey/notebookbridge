@planned @capability:42 @feature:42.2 @td:TD-009 @td:TD-010 @td:TD-025
Feature: Bundle Capacity Overhead, Oversize Warnings, and Wikilink Precision
  As a NotebookBridge user consolidating documents into tight capacity limits
  I want BundleOptimizer to include header and separator word overhead and warn on oversized documents
  So that generated bundles stay within max_words_per_bundle and oversize inputs are observable

  Scenario: Include formatted entry header and separator word counts when packing bundles
    Given multiple SourceDocument items whose body words fit under max_words_per_bundle
    And whose combined body plus header and separator words exceed max_words_per_bundle
    When BundleOptimizer.create_optimal_bundles packs the documents
    Then each generated bundle respects max_words_per_bundle including formatted headers and separators

  Scenario: Emit a warning log when a single document exceeds max_words_per_bundle
    Given a single SourceDocument whose formatted entry exceeds max_words_per_bundle
    When BundleOptimizer.create_optimal_bundles packs the document
    Then the document is placed into its own isolated bundle
    And a WARNING log is emitted referencing the source identifier and word counts

  Scenario: Preserve extracted Markdown tables, headings, speaker notes, and transcripts losslessly during bundling
    Given SourceDocument items containing Markdown tables, headings, footnotes, speaker notes, and structured media transcripts
    When BundleOptimizer.create_optimal_bundles packs the documents into output bundles
    Then every document body is preserved byte-for-byte without truncating tables, notes, or paragraph breaks

  Scenario: Avoid wrapping arbitrary capitalized prose after See in wikilinks by default
    Given an ObsidianExporter with default phrase auto-linking disabled
    When convert_wikilinks processes prose containing "See Chapter 2" and "See Example Note"
    Then "See [[Chapter 2]]" is linked while "See Example Note" remains plain text
    And enabling auto_link_phrases links "See [[Example Note]]" explicitly

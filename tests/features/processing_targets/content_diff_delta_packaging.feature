Feature: 27.2 Content Diff Analyzer & Delta Digest Packaging

  Scenario: Computing structured added, modified, and removed section diffs for updated sources
    Given a baseline Markdown document and an updated version with added, modified, and removed sections
    When ContentDiffAnalyzer computes the delta between baseline and updated content
    Then the resulting ContentDelta should categorize added_sections, modified_sections, and removed_sections accurately with has_changes=True

  Scenario: Packaging detected changes into a focused What's New delta bundle
    Given one or more ContentDelta objects with detected changes
    When ContentDiffAnalyzer packages the deltas into What's New bundles under a max_words cap
    Then the produced ConsolidatedSource bundles should include change headers, diff excerpts, and valid SHA-256 ContentHash values

  Scenario: Reporting zero changes when monitored sources match prior baseline
    Given identical baseline and current document payloads
    When ContentDiffAnalyzer computes the delta and attempts to package delta bundles
    Then ContentDelta.has_changes should be False and zero delta ConsolidatedSource bundles should be emitted

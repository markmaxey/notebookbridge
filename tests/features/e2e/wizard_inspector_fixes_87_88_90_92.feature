Feature: Wizard and Bundle Inspector Fixes (#87, #88, #90, #92)
  As a NotebookBridge user adding and inspecting sources
  I want concise warnings, real source metadata, live loading progress, and readable metrics
  So that the Add & Sync wizard feels responsive, transparent, and easy to understand

  Scenario: Source Preview collapses per-page scanned-PDF warnings into one range summary (#88)
    Given a scanned PDF candidate with per-page OCR warnings for pages 1 through 4 and page 7
    When the user opens Source Preview for the scanned PDF
    Then the warning banner shows a single collapsed page range summary
    And the "Upload original PDF directly" checkbox sits outside the warning banner in a consistent container

  Scenario: Source Preview auto-defaults scanned PDFs to raw PDF passthrough for NotebookLM (#88)
    Given Google NotebookLM is selected as a destination and a low-yield PDF candidate has no user override
    When the user opens Source Preview for the low-yield PDF
    Then raw_pdf_passthrough defaults to true for that candidate
    And toggling the checkbox off records the user opt-out and stays false

  Scenario: Compacted Bundle Inspector shows real basenames, original path metadata, and stripped body (#90)
    Given two staged markdown and PDF sources compacted into a single bundle with nb-source framing
    When the wizard builds BundleSummary items for the compacted bundle inspector
    Then FILES IN lists each original source basename individually
    And Details displays the fully qualified original path and real file metadata
    And File Content strips nb-source framing metadata and renders compact readable body text

  Scenario: Source Library entry conversion strips framing metadata and preserves original path (#90)
    Given a SourceLibraryEntry whose file contains YAML frontmatter and nb-source framing
    When _entry_to_bundle_summary converts the entry for BundleInspector
    Then the summary file entry preserves original_source_location and strips framing metadata

  Scenario: Slow folder loading shows determinate progress, filename, elapsed seconds, and resets cleanly (#92)
    Given a folder scan with multiple files including a scanned PDF
    When the user starts loading the selected items
    Then the progress bar is determinate and status includes file index, filename, elapsed seconds, and scanned hint
    And on completion, error, or cancel the progress bar resets to 0.0 and timer text is cleared

  Scenario: Verification & Bundle Metrics displays original filenames and visual metric rows (#87)
    Given two staged sources with known original paths and compaction diff summaries
    When Step 2 renders Verification & Bundle Metrics
    Then each row shows the original filename instead of the raw synthetic source_id
    And each row shows original vs compacted word counts, reduction percentage, boilerplate removed, and dupes removed

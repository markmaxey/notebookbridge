@cap40 @feature_40_1 @sources_discovery
Feature: Legacy .doc Magic-Byte Routing and Off-Thread OneDrive Hydration
  As a NotebookBridge user scanning local and OneDrive folders
  I want legacy .doc files routed safely and cloud placeholders hydrated off the UI thread
  So that scanning never throws misleading DocumentCorruptedError or freezes the GUI

  Scenario: Route legacy OLE2 .doc files away from python-docx by magic bytes
    Given a file containing OLE2 Compound File Binary magic bytes D0 CF 11 E0 A1 B1 1A E1
    And a sibling file containing OLE2 magic bytes renamed with a .docx extension
    When DocxParser parses each stream after inspecting and rewinding the header bytes
    Then python-docx is never invoked for either OLE2 file
    And LegacyDocumentFormatError is raised with plain-English save-as-.docx guidance
    And valid sibling .docx ZIP files containing 50 4B 03 04 still parse normally

  Scenario: Distinguish empty and truncated .docx streams from legacy .doc files
    Given a 0-byte hydrating .docx stream and a truncated invalid ZIP .docx stream
    When DocxParser parses each stream
    Then the 0-byte stream is reported as retryable incomplete rather than legacy .doc
    And the truncated ZIP stream raises DocumentCorruptedError with plain-English damage copy

  Scenario: Hydrate OneDrive cloud-only placeholders off the UI thread with bounded cancellation
    Given a local folder containing OneDrive cloud-only placeholders and a valid PDF
    And an offline placeholder that does not hydrate within the per-file timeout
    When the user runs Scan Files in Add & Sync Sources
    Then hydration executes via coordinator.run_background_task off the UI thread
    And inline status shows "Waiting for OneDrive to finish downloading <filename>..."
    And cooperative cancellation and a batch deadline prevent hung ThreadPoolExecutor threads
    And timed-out placeholders appear under the collapsed Skipped files ExpansionTile with a Retry button
    And retrying failed downloads never swallows OSError silently

  Scenario: Reject non-existent string paths instead of echoing them as text payload (TD-007)
    Given a non-existent file path string "missing_report.txt"
    And an inline text string without newlines "Plain inline note content"
    When _read_source_content reads each input
    Then the missing file path raises FileNotFoundError
    And the inline text string is returned unchanged as payload

  Scenario: Escape literal pipe characters inside Markdown table cells (TD-008)
    Given table rows containing literal pipe characters inside cell values
    When _format_markdown_table formats the rows
    Then every literal pipe inside cell text is escaped as backslash-pipe
    And table column delimiter pipes remain intact

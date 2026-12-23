@planned
Feature: Desktop File Explorer Master-Detail Split Pane
  As a NotebookBridge desktop user managing imported sources
  I want a Master-Detail File Explorer with decoupled selection checkboxes and a tabbed inspector
  So that I can preview content, audit extraction quality, and trigger force rescans smoothly

  Scenario: Clicking a file row updates Content and Metadata tabs without toggling selection checkbox
    Given the Desktop File Explorer is open on a workspace populated with messy corpus fixtures
    And a target file row has an unchecked selection checkbox
    When the user clicks the file row or filename via its stable UI selector
    Then the right-hand Content and Metadata inspector tabs update to show that file
    And the file row selection checkbox remains unchecked

  Scenario: Toggling selection checkboxes preserves scroll position and active preview inspector
    Given the Desktop File Explorer displays a scrollable file list with an active previewed file
    When the user scrolls down and toggles selection checkboxes on other rows via UI controls
    Then the active preview inspector continues displaying the original previewed file
    And the file list preserves its current scroll position

  Scenario: Force Rescan refreshes cache status and updates Metadata SHA-256 via UI action
    Given the Desktop File Explorer displays a cached file whose bytes were overwritten with the same mtime_ns and size
    And the Metadata tab currently shows the stale cached SHA-256 and a cache hit status
    When the user triggers the Force Rescan action in the File Explorer UI
    Then the service performs a scan with force_rescan enabled
    And the Metadata tab updates with the new SHA-256 digest and refreshed cache status

  Scenario: Display low-yield PDF warning and full extracted content in the Content inspector tab
    Given the Desktop File Explorer contains a low-yield PDF source and a multi-section Markdown note
    When the user selects the low-yield PDF row and opens the Content inspector tab
    Then the Content tab displays a low-yield PDF extraction warning alongside available extracted text
    When the user selects the multi-section Markdown note row
    Then the Content tab displays the full extracted content for that note

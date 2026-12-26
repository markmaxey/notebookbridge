# Planned — Feature 46.3
@cap46 @feature_46_3 @planned
Feature: Two-Column Master-Detail Bundle Inspector
  As a NotebookBridge desktop user reviewing newly built or previously imported bundles
  I want a graphical, non-technical two-column master-detail Bundle Inspector with Details and File Content tabs
  So that I can inspect bundle metadata, read formatted document content, and select bundles for sync without reading raw Markdown or technical jargon

  Scenario: Clicking a bundle card or itemized file updates Details and File Content tabs without toggling checkboxes
    Given the Bundle Inspector is displayed with multiple selectable bundle cards and unchecked checkboxes
    When the user clicks a bundle card title or body area via its stable UI selector
    Then the itemized file list updates to show the files belonging to the active bundle
    And the right-hand Details and File Content tabs update for the active bundle
    And the bundle card selection checkbox remains unchecked
    When the user clicks an itemized file inside the active bundle list
    Then the File Content tab updates to show the selected file
    And all bundle card selection checkboxes retain their prior checked state

  Scenario: Details tab displays plain-English cards, reading time, tag chips, source icon, synced-to pills, and collapsed Technical details
    Given the Bundle Inspector displays an active bundle with title, dates, word count, topics, origin metadata, and sync targets
    When the user opens the Details tab in the right-hand pane
    Then the Details tab renders visual cards showing the title, created date, added-to-library date, and estimated reading time with word count
    And topics or tags are rendered as pill chips
    And the source origin is shown with an icon and plain-English label
    And synced-to destinations are displayed as status pills for Local Library, Google NotebookLM, and AnythingLLM
    And the Technical details expander is collapsed by default so SHA-256 hashes, slugs, MIME types, and internal file paths stay hidden until expanded

  Scenario: File Content tab renders rich formatted document via ft.Markdown with tucked-away plain-text toggle
    Given the Bundle Inspector has an active file containing headings, bullet lists, links, and a table
    When the user opens the File Content tab
    Then the document is rendered as formatted rich content via ft.Markdown rather than raw Markdown syntax
    And the Show plain text toggle is turned off and tucked away by default
    When the user enables the Show plain text toggle
    Then the tab displays the raw source text for inspection
    And toggling it back off restores the formatted rich document view

  Scenario: Expand button opens full-screen inspector for smaller windows and Collapse preserves selection state
    Given the Bundle Inspector is open inside a 960x640 viewport with an active bundle, selected file, checked checkboxes, and the File Content tab open
    When the user clicks the Expand button via its stable UI selector
    Then the Bundle Inspector opens in an enlarged full-screen overlay with zero horizontal overflow
    When the user presses Escape or clicks the Collapse button
    Then the inspector returns to the embedded two-column split pane
    And the active bundle, selected file, active tab, checkbox states, and scroll context are preserved

  Scenario: Reuse identical Bundle Inspector component in both newly built bundle preview and Browse Local Library re-sync mode
    Given the user is on Screen 3 Preview & Sync of Add New Sources with newly built bundles
    When the user inspects a newly built bundle and its itemized files
    Then the shared BundleInspector component renders the master-detail split pane with Details and File Content tabs
    When the user opens Browse Local Library mode to select previously imported bundles for re-sync
    Then the exact same shared BundleInspector component renders the library bundles with identical interaction and tab semantics

  Scenario: Inspector displays low-yield or unreadable warnings in plain English with zero CLI hints and zero layout overflow
    Given the Bundle Inspector includes a low-yield scanned PDF and an unreadable or empty source file
    When the user selects each flagged file inside the itemized file list
    Then the itemized list shows a warning icon next to the flagged file
    And the File Content tab displays a plain-English warning banner explaining the limited or missing text
    And no raw tracebacks, internal stack frames, or CLI command hints appear anywhere in the inspector copy
    And Vision Goldfish snapshot checks at 1280x720 and 960x640 in light and dark themes report zero horizontal overflow

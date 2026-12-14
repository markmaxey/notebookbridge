Feature: 24.2 Interactive Source Discovery, Filter Chips & Checklist Selection Matrix

  Scenario: Scanning candidate sources displays item checklist with word estimates
    Given a NotebookBridgeUniversalApp instance
    When the user scans candidate sources from path "tests/fixtures/sample_sources"
    Then the candidate checklist should contain 3 items
    And all candidate items should be selected by default

  Scenario: Toggling individual source selections and Select All / Deselect All controls
    Given a NotebookBridgeUniversalApp instance with 3 loaded candidate sources
    When the user clicks "Deselect All"
    Then 0 candidate items should be selected
    When the user toggles selection for candidate "doc_1"
    Then 1 candidate item should be selected

  Scenario: Filtering candidate sources with search query and category filter chips
    Given a NotebookBridgeUniversalApp instance loaded with PDF, Web, and Email candidate sources
    When the user selects the category filter chip "PDF"
    Then only PDF candidate sources should be visible in the checklist view

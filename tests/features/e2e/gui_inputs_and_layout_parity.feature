Feature: 38.2 Wrapped Multi-Select, Non-Collapsed Inputs, Scrollbars, and Centralized FilePicker
  As a NotebookBridge desktop and web user
  I want every text field, dropdown, chip row, and folder picker to stay clickable, uncollapsed, and visible
  So that I can type URLs, IMAP settings, filters, and pick folders reliably on both desktop and mobile viewports

  Scenario: Type into Web, Media, IMAP & Source Library fields and pick folders across views
    Given the NotebookBridge universal GUI rendered at desktop and mobile viewports
    When the user enables multiple source panels, types into Web, Media, IMAP, and Source Library fields, and triggers folder pickers
    Then zero TextFields or Dropdowns collapse to zero width inside wrapped rows or scrollable columns
    And every multi-select chip row wraps cleanly within viewport bounds without horizontal clipping
    And a single centralized FilePicker registered on NotebookBridgeUniversalApp handles concurrent triggers safely across views
    And clicking an entry in Source Library opens a readable full-content Markdown reader dialog

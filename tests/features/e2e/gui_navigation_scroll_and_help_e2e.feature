Feature: GUI Help Link, Vertical Scrollbar, and Switch Notebook Fix
  As an end-to-end GUI user
  I want reliable documentation links, scrollable content panes, and clean progress indicators
  So that I can navigate long forms comfortably and verify background tasks reach completion

  Scenario: Help button opens valid docs URI and anchor, main pane scrolls vertically, and Switch Notebook ends with idle progress
    Given the universal GUI is running in a desktop or browser viewport
    When the user clicks Help / User Guide, scrolls through a tall workflow view, and switches the active notebook
    Then the Help action resolves a valid documentation URI with an anchor target without OS file errors
    And the main content column scrolls vertically allowing access to all controls below the viewport fold
    And switching the active notebook completes with the bottom progress indicator returning to idle zero

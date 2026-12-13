Feature: 24.1 Flet Universal Cross-Platform App & Adaptive Navigation Shell

  Scenario: Launching universal GUI renders adaptive navigation layout based on screen form factor
    Given a NotebookBridgeUniversalApp instance initialized for form factor "DESKTOP"
    Then the navigation shell style should be "SIDE_DRAWER"
    And the available views should include "Source Checklist", "Progress Monitor", "Notebook Extractor", "State Inspector", "Settings & Overrides", and "Diagnostics"

  Scenario: Navigating between Source Checklist, Progress Monitor, Extractor, State Inspector, and Settings views
    Given a NotebookBridgeUniversalApp instance initialized for form factor "MOBILE"
    When the user navigates to "Settings & Overrides"
    Then the navigation shell style should be "BOTTOM_NAV_BAR"
    And the active view title should be "Settings & Overrides"

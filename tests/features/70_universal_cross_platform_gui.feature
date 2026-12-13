Feature: 24.1 Flet Universal Cross-Platform App & Adaptive Navigation Shell

  Scenario: Launching universal GUI renders adaptive navigation layout based on screen form factor
    Given a NotebookBridgeUniversalApp instance initialized for form factor "DESKTOP"
    Then the navigation shell style should be "SIDE_DRAWER"
    And the available views should include "Setup & Presets", "Sources & Discovery", "Process & Targets", "Audio Studio", "Monitor & Extract", and "State, Settings & Diagnostics"

  Scenario: Navigating between canonical 6-workspace views on mobile form factor
    Given a NotebookBridgeUniversalApp instance initialized for form factor "MOBILE"
    When the user navigates to "State, Settings & Diagnostics"
    Then the navigation shell style should be "BOTTOM_NAV_BAR"
    And the active view title should be "State, Settings & Diagnostics"

  Scenario: Legacy Capability 24 view names route via VIEW_ALIASES to canonical workspace and subtab
    Given a NotebookBridgeUniversalApp instance initialized for form factor "DESKTOP"
    When the user navigates to "Settings & Overrides"
    Then the active view title should be "State, Settings & Diagnostics"
    And the active subtab index for "State, Settings & Diagnostics" should be 1

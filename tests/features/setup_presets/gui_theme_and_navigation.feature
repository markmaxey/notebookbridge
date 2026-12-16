Feature: Material 3 Theme Parity, Visual Hierarchy, and 5-Destination Navigation
  As a desktop and web GUI user
  I want a modern Material 3 visual design with accessible contrast and unified 5-destination navigation
  So that the application looks professional, respects system theme settings, and provides seamless navigation

  Scenario: Switch between System, Light, and Dark themes with live WCAG-compliant token parity
    Given the GUI is rendered with the centralized Material 3 theme system
    When the user toggles Theme Mode between System, Light, and Dark in Preferences
    Then the entire interface updates live with WCAG AA-compliant semantic tokens
    And active form inputs and scroll positions are preserved without view resets

  Scenario: Navigate all five primary destinations with clear active indicators and accessible semantic labels
    Given the universal application shell with desktop rail and mobile navigation bar
    When the user navigates between Update Notebook, Source Library, Compact a Notebook, Merge Notebooks, and Settings & Tools
    Then the active destination is prominently highlighted in both rail and bar
    And every interactive control provides a unique accessible semantics label for screen readers and automated testing

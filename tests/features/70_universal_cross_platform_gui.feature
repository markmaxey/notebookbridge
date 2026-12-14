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

  Scenario: Invalid form factor raises ValueError
    Given an unsupported form factor "TABLET"
    When initializing NotebookBridgeUniversalApp with the unsupported form factor
    Then ValueError should be raised for invalid form factor "TABLET"

  Scenario: Invalid view name raises ValueError
    Given a NotebookBridgeUniversalApp instance initialized for form factor "DESKTOP"
    When navigating to an unknown view name "NonExistentView"
    Then ValueError should be raised for unknown view name "NonExistentView"

  Scenario: All legacy view aliases route cleanly to canonical workspaces and subtabs
    Given a NotebookBridgeUniversalApp instance initialized for form factor "DESKTOP"
    When iterating through every entry in VIEW_ALIASES
    Then every legacy view name should route to its canonical workspace and subtab index

  Scenario: Desktop Flet UI layout builds drawer, appbar, tabs, and shutdown callbacks
    Given a DESKTOP NotebookBridgeUniversalApp mounted on a real Flet Session
    When exercising desktop drawer navigation callbacks and page disconnect cleanup
    Then the drawer, appbar, Tabs controls, and dashboard shutdown should behave accurately

  Scenario: Mobile Flet UI layout builds navigation bar and routing callbacks
    Given a MOBILE NotebookBridgeUniversalApp mounted on a real Flet Session
    When exercising mobile navigation bar callbacks with valid and invalid indices
    Then the navigation bar should route between workspaces and fall back cleanly

  Scenario: Source preview dialog opens via show_dialog and dismisses via pop_dialog
    Given a DESKTOP NotebookBridgeUniversalApp with a mock candidate source mounted on a real Flet Session
    When clicking Preview Source Content and then clicking the dialog Close action
    Then AlertDialog should open with the source title and dismiss cleanly via pop_dialog

  Scenario: Desktop AppBar menu button opens drawer on a real Flet session loop
    Given a DESKTOP NotebookBridgeUniversalApp attached to an active Session event loop
    When clicking the AppBar Open Navigation menu button
    Then an async task future should execute and dispatch messages to the Flet connection

  Scenario: run_universal_app dispatches desktop, browser, and web app views accurately
    Given a patched flet.app.run dispatcher and FLET_FORCE_WEB_SERVER environment control
    When invoking run_universal_app across desktop, web browser, and FLET_APP_WEB modes
    Then flet.app.run should receive matching AppView, host, port, and restore FLET_FORCE_WEB_SERVER

  Scenario: load_candidate_sources_from_path respects update_ui flag and typed candidates are marked mock
    Given a mounted DESKTOP NotebookBridgeUniversalApp with a local text source directory
    When loading candidate sources with update_ui False, missing paths, update_ui True, and populate_typed_candidate_sources
    Then non-mock sources, error state, UI update counts, and typed mock flags should match expectations

  Scenario: Real non-mock ingestion delegates to PipelineCoordinator and persists state.json
    Given a headless DESKTOP NotebookBridgeUniversalApp configured for Obsidian with a real selected file
    When executing execute_ingestion_job_async
    Then job progress should reach 100, status should be "Ingestion complete", and state.json should exist

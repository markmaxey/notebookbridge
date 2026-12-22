@cap41 @feature_41_3 @e2e @gui_e2e
Feature: Cap 41 Tier 1 Settings & Tools (SET) and Shell Navigation (NAV) GUI Journeys
  As a NotebookBridge desktop user
  I want Settings & Tools and shell navigation verified end-to-end across happy, edge, recovery, and regression paths
  So that preferences, diagnostics, browser sign-in, responsive shell swapping, theming, and modal invariants never regress

  @journey:SET-H1
  Scenario: Configure profile, directories, theme, and whisper model and persist config.json
    Given a live Flet server seeded with an ephemeral default AppConfig for SET journeys
    When the user updates Profile Name, directories, Theme Mode, and Whisper Model Size and clicks Complete Setup
    Then config.json persists the updated profile, directories, theme_mode, and whisper_model_size

  @journey:SET-H2
  Scenario: Non-destructive reset clears config.json preferences while preserving state.json and library
    Given a live Flet server with populated config.json, state.json, and a workspace library file
    When the user clicks Reset Preferences and confirms in the modal dialog
    Then config.json resets user preferences to defaults while state.json and the workspace library file remain intact

  @journey:SET-H3
  Scenario: Run System Health Check, verify 500-entry Activity Log cap, WebDashboard, and Diagnostics ZIP export
    Given a live Flet server seeded with an ephemeral default AppConfig for SET journeys
    When the user runs System Health Check and starts WebDashboard in Settings & Tools
    Then Environment Healthy renders, WebDashboard connects via WebSocket, and Activity Log caps at 500 entries with a valid PII-scrubbed diagnostics ZIP

  @journey:SET-E1
  Scenario: Recover safely on cold start from malformed config.json or invalid schema_version
    Given an ephemeral config.json containing malformed JSON or an invalid schema_version
    When NotebookBridgeUniversalApp starts cold against the corrupted configuration file
    Then the app loads safely with AppConfig defaults and coerced schema_version without crashing

  @journey:SET-X1
  Scenario: Expired authentication session displays a single re-auth banner and clears cleanly on recovery
    Given a mounted NotebookBridgeUniversalApp session reporting an expired authentication error
    When the user clicks 1-Click Re-Auth and the target gateway succeeds or fails
    Then only one re-auth banner displays, successful re-auth clears it, and failure keeps auth_required active

  @journey:SET-X2
  Scenario: Create GitHub Issue attaches sanitized context and PII-free diagnostic bundle
    Given a live Flet server seeded with an ephemeral default AppConfig for SET journeys
    When the user triggers a validation error and clicks Create GitHub Issue
    Then the modal renders a PII-scrubbed Markdown report containing Active View and Diagnostic Archive name with zero leaked tokens or emails

  @journey:SET-R1 @issue:19
  Scenario: Windows UserChoice MSEdgeHTM selects Edge without Linux sandbox flags and cancels cleanly
    Given a simulated Windows UserChoice ProgId pointing to MSEdgeHTM and a live Settings & Tools view
    When the user selects Microsoft Edge in Preferences and triggers a cancelled non-automated sign-in
    Then config.json persists preferred_browser as msedge, Linux sandbox flags are stripped, and Cancel cleans up the process and stale locks

  @journey:NAV-H1
  Scenario: Navigate all five sidebar destinations with sticky header/footer and Help modal
    Given a live Flet server seeded with an ephemeral default AppConfig for NAV journeys
    When the user clicks each of the five sidebar destinations and opens then closes Help
    Then every destination renders its signature heading while the sticky footer and Help modal work cleanly

  @journey:NAV-E1
  Scenario: Resize viewport across 1280x720, 960x640, and below 600px preserving active view state
    Given a live Flet server seeded with an ephemeral default AppConfig for NAV journeys
    When the user edits Profile Name in Settings & Tools and resizes across 1280x720, 960x640, and 500x720
    Then the shell swaps between NavigationRail and NavigationBar cleanly without losing active destination or input state

  @journey:NAV-E2
  Scenario: Toggle Light and Dark theme modes persisting config.json and re-syncing global banners
    Given a live Flet server seeded with an ephemeral default AppConfig for NAV journeys
    When the user toggles Theme Mode between Dark and Light with active error and re-auth banners
    Then config.json persists theme_mode and apply_theme_mode re-syncs both banners with SemanticPalette colors

  @journey:NAV-X1
  Scenario: Dismiss stacked modals in LIFO order via Escape and maintain idle ProgressBar invariants
    Given a live Flet server seeded with an ephemeral default AppConfig for NAV journeys
    When multiple modals are stacked and Escape is pressed sequentially
    Then modals close in LIFO order, the live Help modal closes cleanly, and idle ProgressBars stay at 0.0 hidden

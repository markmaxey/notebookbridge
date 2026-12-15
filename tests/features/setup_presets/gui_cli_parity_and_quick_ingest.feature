Feature: 31.2 CLI-to-GUI Parity, Quick Ingest and Dry-Run Diff Preview

  Scenario: Importing JSON source-file payloads and upserting state entries directly in the GUI
    Given a valid JSON source payload file and manual state entry fields
    When the user loads the JSON payload in Process & Targets and upserts a state entry in State Inspector
    Then the documents stage for consolidation and the state entry persists in state.json

  Scenario: Managing individual watchlist entries and auth timeout settings in the GUI
    Given the Monitor & Extract and Preflight & Diagnostics GUI panels
    When the user adds or removes a watchlist item with custom interval and sets auth timeout and headless options
    Then the watchlist store updates per entry and auth invocations receive the configured parameters

  Scenario: Running Quick Ingest with shared active-notebook context and dry-run diff preview
    Given a user selecting an active notebook in the shared context bar
    When they stage sources in Quick Ingest and request a dry-run diff preview
    Then all workspaces reflect the active notebook and display logical skip and version replacement counts before sync

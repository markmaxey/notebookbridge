Feature: Iteration 4 GUI shell and views bug fixes
  As a NotebookBridge desktop user
  I want GUI dashboard, compact notebook, and settings views to handle edge cases cleanly
  So that transient errors, empty retry responses, and non-ASCII CLI output do not corrupt state or crash

  Scenario: Dashboard retry handler returning None does not mark source as synced with literal "None"
    Given a SourceInspectorDashboard with a pending source "src-alpha"
    And a retry handler that returns None for "src-alpha"
    When I retry syncing "src-alpha"
    Then the retry attempt reports failure
    And "src-alpha" remains unsynced with no remote ID
    And the latest sync history event for "src-alpha" has status "FAILED"

  Scenario: CompactNotebookView preserves cached live notebooks when refresh fails
    Given a CompactNotebookView with cached live notebooks "Research" and "Notes"
    And a target gateway whose list_notebooks raises "network timeout"
    When I refresh live notebooks
    Then the cached live notebooks "Research" and "Notes" are preserved
    And the status text reports the refresh error

  Scenario: SettingsToolsView gh issue submit uses UTF-8 encoding with replacement and timeout
    Given a SettingsToolsView with a mocked subprocess runner
    When I submit a bug report via the gh CLI button with non-ASCII content
    Then subprocess.run is called with UTF-8 encoding, replace errors, and a positive timeout

Feature: 38.3 Live NotebookLM Browser, Preview & Confirm, Merge Cleanup, and 1-Click GitHub Issue
  As a NotebookBridge user
  I want Compact and Merge to browse live NotebookLM notebooks with Preview & Confirm and error banners to offer 1-click GitHub issue filing
  So that I never overwrite remote notebooks blindly or hit a dead end when an unexpected error occurs

  Scenario: Browse NotebookLM, inspect Preview & Confirm with overwrite prompt, and report errors to GitHub
    Given Compact a Notebook, Merge Notebooks, and the global error banner in NotebookBridgeUniversalApp
    When the user browses live NotebookLM notebooks, opens Preview & Confirm, and triggers an unexpected error banner
    Then Compact a Notebook and Merge Notebooks show live notebook pickers, explicit empty states, and Preview & Confirm before mutating remote data
    And Replace in Place or destination name collisions show explicit destructive confirmation warnings
    And the unexpected error banner provides a 1-click "Create GitHub Issue" button copying scrubbed markdown to clipboard and opening a pre-filled issue URL

  Scenario: Merge view errors sync global error banner without stale prior exception
    Given an earlier reported error on NotebookBridgeUniversalApp
    When Merge Notebooks fails after the earlier error and a subsequent view error updates state
    Then the global error banner displays "Create GitHub Issue" for the latest view error without the stale error

  Scenario: Switching notebooks in Compact a Notebook clears replace confirmation and stale mode
    Given Compact a Notebook is mounted with Alpha Notebook and Beta Notebook
    When the user checks confirm_replace_checkbox on Alpha Notebook and switches to Beta Notebook
    Then confirm_replace_checkbox is reset to False and get_target_mode respects target_mode_radio without stale replace arming

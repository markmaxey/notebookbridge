Feature: Auto Bug-Report Modal Direct GitHub CLI Submission and Diagnostic ZIP Reveal

  As a NotebookBridge user encountering an unexpected error
  I want to submit the full scrubbed report directly via GitHub CLI when available
  And reveal the saved diagnostic ZIP folder so I can drag and drop it onto the issue

  Scenario: Modal offers direct GitHub CLI submit and Reveal Diagnostic ZIP when gh is available
    Given the desktop app is initialized with GitHub CLI available
    When the user opens the bug report modal for an unexpected error
    Then the modal includes a "Submit directly via GitHub CLI" button
    And the modal includes a "Reveal Diagnostic ZIP" button
    And the modal notes that GitHub cannot attach ZIP files automatically
    When the user clicks "Submit directly via GitHub CLI"
    Then GitHubBugReporter.submit_github_issue is called with the full scrubbed markdown report

  Scenario: Modal falls back to browser issue URL when gh is unavailable
    Given the desktop app is initialized without GitHub CLI available
    When the user opens the bug report modal for an unexpected error
    Then the modal does not show a "Submit directly via GitHub CLI" button
    And the modal still includes "Open GitHub Issue" and "Reveal Diagnostic ZIP" buttons

  @issue:84
  Scenario: Browser fallback pre-fills scrubbed error details in issue URL and auto-reveals diagnostic ZIP
    Given the desktop app is initialized without GitHub CLI available and tracks revealed paths
    When the user opens the bug report modal for a short unexpected error
    Then the opened GitHub issue URL pre-fills the scrubbed error message, system context, and diagnostic archive name within MAX_ISSUE_URL_CHARS
    And the created diagnostic ZIP is automatically revealed once without manual export

  @issue:84
  Scenario: SettingsToolsView bug report pre-fills scrubbed report in issue URL without exporting duplicate ZIPs
    Given SettingsToolsView is wired to the desktop app without GitHub CLI available
    When SettingsToolsView prepares a bug report for an error
    Then the prepared GitHub issue URL pre-fills the scrubbed error details and exports a single diagnostic ZIP

  @issue:84
  Scenario: Create GitHub Issue modal avoids oversized scroll spacer whitespace
    Given the desktop app is initialized without GitHub CLI available and tracks revealed paths
    When the user opens the bug report modal for a short unexpected error
    Then the bug report AlertDialog is scrollable with a tight non-scrolling inner Column

  @issue:94
  Scenario: Bug report modal diagnostic ZIP captures scrubbed exception context and traceback
    Given the desktop app is initialized without GitHub CLI available and tracks revealed paths
    When the user opens the bug report modal for a short unexpected error
    Then the created diagnostic ZIP errors.log and error_context.json contain scrubbed exception details

  @issue:94
  Scenario: SettingsToolsView diagnostic ZIP captures scrubbed error details and recent activity logs
    Given SettingsToolsView is wired to the desktop app without GitHub CLI available with activity logs
    When SettingsToolsView prepares a bug report for an error
    Then the SettingsToolsView diagnostic ZIP contains scrubbed error details and recent activity logs

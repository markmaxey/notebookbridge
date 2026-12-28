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

Feature: GUI version badge, unified Browse menu, silent metadata auto-fix, bundle retention, and NotebookLM auth prompt

  Scenario: Desktop status bar displays the canonical package version
    Given a mounted NotebookBridgeUniversalApp desktop shell
    Then the status bar displays the canonical version badge matching notebookbridge.__version__

  Scenario: Primary Browse menu supports both individual multi-select files and recursive folders
    Given an AddSyncWizardView on Screen 1
    When the user inspects the Screen 1 Files & Folders Browse control
    Then the Browse control is a menu exposing both Select Files and Select Folder actions

  Scenario: Metadata auto-fix detects application/pdf for PDFs instead of defaulting to text/markdown
    Given a staged PDF document with missing original_content_type
    When MetadataAuditService applies auto-fixes
    Then the repaired PDF document has original_content_type equal to application/pdf

  Scenario: Metadata audit auto-fixes safe issues silently and preserves bundles in place
    Given an AddSyncWizardView with built Screen 2 bundles and auto-fixable metadata warnings
    When the user runs the metadata audit on Screen 3
    Then safe issues are auto-fixed silently and the summary reports Metadata OK with auto-fixed count
    And compacted bundles remain valid without forcing a bounce back to Screen 2

  Scenario: NotebookLM export distinguishes auth errors from other failures and triggers auth prompt
    Given an AddSyncWizardView exporting to Disk Only and NotebookLM
    When NotebookLM raises an authentication error
    Then the export result identifies NotebookLM deferred for authentication required and sets auth_required
    When NotebookLM raises a network timeout error
    Then the export result identifies NotebookLM deferred with the timeout reason

  Scenario: Unauthenticated NotebookLM export error never leaks CLI commands, never truncates, and shows a prominent alert card
    Given an AddSyncWizardView exporting to Disk Only and NotebookLM
    When NotebookLM raises an unauthenticated session error containing a CLI hint
    Then the export alert card is visible with a Sign in to NotebookLM action and no CLI hint
    And the export warning message is not truncated with ellipsis and sets auth_required
    And the app status bar receives warning severity

Feature: Step 3 Silent Metadata Audit without ExpansionTile UI (#89)
  As a NotebookBridge user finalizing sources on Step 3
  I want metadata audit auto-fix to run silently without a noisy ExpansionTile card
  So that Step 3 stays clean and only surfaces a plain-English banner on real blocking errors

  Scenario: Step 3 omits Pre-Update Metadata Audit ExpansionTile and hides banner when clean
    Given the Add & Sync wizard has initialized its Step 3 audit controls
    When the metadata audit completes with zero warnings and zero blocking errors
    Then Step 3 does not render a Pre-Update Metadata Audit ExpansionTile
    And the blocking audit banner is hidden and sync remains enabled

  Scenario: Blocking metadata audit error surfaces plain-English banner and disables sync
    Given the Add & Sync wizard has initialized its Step 3 audit controls
    When the metadata audit completes with a blocking error
    Then the blocking audit banner is visible with a plain-English error message
    And the sync button is disabled until the blocking error is resolved

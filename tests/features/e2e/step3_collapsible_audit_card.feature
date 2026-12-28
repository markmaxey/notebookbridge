Feature: Collapsible Step 3 Pre-Update Metadata Audit Card

  As a NotebookBridge user reviewing Step 3 before syncing
  I want the Pre-Update Metadata Audit card collapsed when clean
  And automatically expanded when warnings or blocking errors exist

  Scenario: Audit card collapses to a compact summary when audit passes cleanly
    Given the Add & Sync wizard has initialized its Step 3 audit controls
    When the metadata audit completes with zero warnings and zero blocking errors
    Then the audit card is collapsed by default
    And the compact summary text reflects a clean audit

  Scenario: Audit card auto-expands when warnings or blocking errors exist
    Given the Add & Sync wizard has initialized its Step 3 audit controls
    When the metadata audit completes with a blocking error
    Then the audit card is expanded automatically
    And the audit action buttons and issue list remain accessible

@e2e @gui @regression
Feature: Add & Sync Wizard sync threading, inspect button gating, and Step 3 Bundle Inspector layout
  Users rely on the 3-step Add & Sync Wizard to build bundles safely,
  inspect compacted content only when bundles exist, and view full bundle
  details and content on Step 3 without Playwright asyncio loop errors.

  Scenario: Sync to Targets runs target export on a background worker thread
    Given an Add & Sync Wizard view on Step 3 with verified bundles and a live asyncio page loop
    When the user triggers Sync to Targets
    Then target export work is dispatched through run_background_task onto a worker thread
    And the Step 3 progress bar resets to 0.0 and is hidden on completion

  Scenario: Sync to Targets resets progress and re-enables button on background error
    Given an Add & Sync Wizard view on Step 3 with verified bundles and a live asyncio page loop
    When the background sync worker raises an unexpected error
    Then the error is recorded and the Step 3 progress bar resets to 0.0 and the Sync button re-enables

  Scenario: Step 2 Inspect Compacted Content button tracks bundle existence
    Given a freshly initialized Add & Sync Wizard view with zero compacted bundles
    Then the Step 2 Inspect Compacted Content button is disabled
    When bundles are built and verified on Step 2
    Then the Step 2 Inspect Compacted Content button is enabled
    When staged sources change and compaction is invalidated
    Then the Step 2 Inspect Compacted Content button is disabled again

  Scenario: Step 3 embedded Bundle Inspector renders content panes without nested scroll collapse
    Given an Add & Sync Wizard view with verified compacted bundles containing markdown content
    When Step 3 builds the embedded Bundle Inspector
    Then the embedded master and detail columns do not use nested AUTO scroll and the detail pane expands horizontally
    And the active bundle SHA-256 metadata is populated from composite_hash
    And selecting a bundle updates master and detail panes in place without replacing the root content

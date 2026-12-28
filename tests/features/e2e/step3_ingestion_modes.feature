Feature: Step 3 Ingestion Mode Dispatch and Explanatory Tooltips

  As a NotebookBridge user exporting bundles on Step 3
  I want Full Sync, Incremental, and Dry Run Only to execute their real behaviors
  And show clear tooltip and helper text explaining what each mode does and when to choose it

  Scenario: Ingestion mode dropdown provides tooltip and helper text for every mode
    Given the Add & Sync wizard is initialized
    Then the Ingestion Mode dropdown has explanatory tooltip text
    And switching between Full Sync, Incremental, and Dry Run Only updates helper text explaining what each mode does and why to choose it

  Scenario: DRY_RUN mode previews bundle counts and performs zero uploads or ledger mutations
    Given the Add & Sync wizard has a staged bundle ready for Local RAG export
    When the user selects "DRY_RUN" mode and executes export
    Then the export summary reports a dry-run preview count
    And zero files are exported and no ledger entries are written

  Scenario: INCREMENTAL mode skips unchanged sources whose content hash exists in the ledger
    Given the Add & Sync wizard has one unchanged source and one new source for Local RAG
    When the user selects "INCREMENTAL" mode and executes export
    Then the export summary reports 1 unchanged source skipped
    And only the new source is exported

  Scenario: FULL_SYNC mode exports all staged sources even when previously synced
    Given the Add & Sync wizard has one unchanged source and one new source for Local RAG
    When the user selects "FULL_SYNC" mode and executes export
    Then both sources are exported without skipping

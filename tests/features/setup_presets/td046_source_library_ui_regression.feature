Feature: TD-046 SourceLibrary, Coordinator, Theme, Settings, and Wizard UI Regressions

  Scenario: SourceLibrary shows empty-library CTA only when the library itself is empty
    Given a SourceLibraryView with no indexed entries
    When filters are applied on the empty library
    Then the "Go to Add & Sync Sources" button should be visible
    When the library has entries that do not match the active search filter
    Then the "Go to Add & Sync Sources" button should be hidden

  Scenario: SourceLibrary empty-library CTA navigates to Add and Sync Sources
    Given a SourceLibraryView with a navigation spy
    When the "Go to Add & Sync Sources" CTA callback is triggered
    Then the app should navigate to the add_sync_sources destination

  Scenario: SourceLibrary pagination slices rows and updates Prev and Next disabled state
    Given a SourceLibraryView with 120 indexed entries and page size 50
    When the table is rendered on page 1
    Then the pagination row should be visible with "Page 1 of 3"
    And Previous Page should be disabled and Next Page should be enabled
    And 50 rows should be displayed
    When Next Page is clicked twice to reach page 3
    Then the pagination indicator should show "Page 3 of 3"
    And Previous Page should be enabled and Next Page should be disabled
    And 20 rows should be displayed

  Scenario: SourceLibrary Reconcile button is wrapped in Semantics and forwards target_provider
    Given a SourceLibraryView built with a mock sync coordinator and target provider
    When the built view is inspected for the Reconcile action
    Then the Reconcile button should be wrapped in ft.Semantics
    When the Reconcile action callback runs
    Then reconcile_pending_deletes should be called with the resolved target_provider

  Scenario: SourceLibrary Refresh button is wrapped in Semantics
    Given a SourceLibraryView built with default configuration
    When the built view is inspected for the Refresh action
    Then the Refresh button should be wrapped in ft.Semantics labeled "Refresh Source Library"

  Scenario: SourceLibrary passes target_provider on remote delete and surfaces failed_paths
    Given a SourceLibraryView with a selected entry and a coordinator returning failed_paths
    When local deletion is confirmed with remove_remote enabled
    Then delete_local_sources should receive the resolved target_provider
    And the failure message from failed_paths should be surfaced in the status error

  Scenario: NotebookSyncCoordinator delete_local_sources matches frontmatter source_id
    Given a markdown file whose filename stem differs from its frontmatter source_id
    And a sync ledger entry keyed by that frontmatter source_id
    When NotebookSyncCoordinator deletes the local source file
    Then the ledger entry for the frontmatter source_id should be marked locally_deleted

  Scenario: NotebookSyncCoordinator captures PermissionError from unlink and non-writable blobs directory
    Given a local markdown source whose unlink raises PermissionError
    When NotebookSyncCoordinator deletes the local source file
    Then the path should be recorded in failed_paths
    Given a workspace whose .library/blobs directory is reported non-writable
    When NotebookSyncCoordinator deletes a local source file
    Then the deletion should abort with failed_paths mentioning permission denied

  Scenario: build_dark_theme outline tokens meet WCAG 3 to 1 contrast against dark surface
    When the dark theme color scheme is constructed
    Then outline should be "#94a3b8" and outline_variant should be "#64748b"
    And both outline colors should achieve at least 3.0 WCAG contrast against "#121212"

  Scenario: SettingsToolsView uses 380px desktop folder fields and 240px on mobile
    Given a SettingsToolsView initialized on desktop form factor
    Then the workspace, state, and downloads folder fields should have width 380
    When the viewport form factor changes to mobile
    Then the workspace, state, and downloads folder fields should have width 240

  Scenario: AddSyncWizardView applies bottom scroll clearance and compact 960x640 error card
    Given an AddSyncWizardView instance
    When Step 1 and Step 3 views are built
    Then Step 1 and Step 3 bottom containers should have SPACING_XL bottom padding
    When an error card is rendered with technical details
    Then the error card should use margin 0 and a dense ExpansionTile with min_tile_height 32

@ws1 @iter7 @gui @state
Feature: Iteration 7 GUI workspace state, storage roots, and view isolation

  Scenario: Default state and downloads directories delegate to resolve_default_storage_roots
    Given platformdirs storage roots resolve to a custom sandbox directory
    When a GuiWorkspaceState is instantiated without explicit directories
    Then its state_dir and downloads_dir match resolve_default_storage_roots

  Scenario: sync_state_dir prefers global state.json over legacy per-notebook state.json
    Given a state directory containing both global state.json and legacy per-notebook state.json
    When GuiWorkspaceState syncs to that state directory for notebook "alpha"
    Then the active ingestion_state matches global state.json

  Scenario: sync_state_dir falls back to legacy per-notebook state.json when global file is absent
    Given a state directory containing only legacy per-notebook state.json for notebook "alpha"
    When GuiWorkspaceState syncs to that state directory for notebook "alpha"
    Then the active ingestion_state matches legacy per-notebook state.json

  Scenario: sync_state_dir evicts stale non-active cached sessions when changing directories
    Given a GuiWorkspaceState with cached sessions for "alpha" and "beta" in dir_one
    When sync_state_dir switches to dir_two while "beta" is active
    Then switching back to "alpha" reloads state from dir_two instead of stale dir_one

  Scenario: sync_state_dir isolates in-memory webhook secrets across different state directories
    Given a GuiWorkspaceState with a watchlist entry holding an in-memory webhook secret in dir_one
    And dir_two has a watchlist entry with the same entry_id
    When sync_state_dir refreshes dir_one and then switches to dir_two
    Then the secret is preserved on same-directory refresh and cleared on directory switch

  Scenario: undo_clear_staged refuses cross-notebook restoration and preserves origin snapshot
    Given an AddSyncWizardView with staged candidate sources in notebook "alpha"
    When the user clears staged sources in "alpha" and switches to notebook "beta"
    Then calling undo_clear_staged does not restore "alpha" sources into "beta"
    And switching back to "alpha" allows undo_clear_staged to restore them

  Scenario: navigate_to_view rejects invalid and retired workspace names
    Given a NotebookBridgeUniversalApp instance
    When navigating to an unknown view name or retired "Audio Studio"
    Then ValueError is raised and the active view remains unchanged

Feature: GUI Initial Mount State Matrix Across All 5 Primary Views
  As a NotebookBridge user opening any of the 5 primary GUI views
  I want each view's controls, banners, selections, pagination, and progress indicators to reflect the initial workspace state immediately on mount
  So that I never see stale, contradictory, or crashed UI before clicking anything

  # --- 1. Cold / Empty State ---

  Scenario: AddSyncWizardView mounts cleanly in cold empty state
    Given a headless Flet session with cold empty workspace state
    When AddSyncWizardView is mounted onto the page before any user click
    Then AddSyncWizardView shows Step 1 with idle progress bars and hidden error card

  Scenario: SourceLibraryView mounts cleanly in cold empty state
    Given a headless Flet session with cold empty workspace state
    When SourceLibraryView is mounted onto the page before any user click
    Then SourceLibraryView shows empty-state guidance with hidden pagination, disabled batch actions, and idle progress bar

  Scenario: CompactNotebookView mounts cleanly in cold empty state
    Given a headless Flet session with cold empty workspace state
    When CompactNotebookView is mounted onto the page before any user click
    Then CompactNotebookView shows empty-state CTA with no selection, disabled execute button, and idle progress bar

  Scenario: MergeNotebooksView mounts cleanly in cold empty state
    Given a headless Flet session with cold empty workspace state
    When MergeNotebooksView is mounted onto the page before any user click
    Then MergeNotebooksView shows minimum-notebooks empty state with disabled execute button and idle progress bar

  Scenario: SettingsToolsView mounts cleanly in cold empty state
    Given a headless Flet session with cold empty workspace state
    When SettingsToolsView is mounted onto the page before any user click
    Then SettingsToolsView shows the setup section with hidden warning and status banners

  # --- 2. Pre-Populated / Restored Active Notebook State ---

  Scenario: AddSyncWizardView mounts with pre-populated active notebook state
    Given a headless Flet session with restored active notebook and live inventory
    When AddSyncWizardView is mounted onto the page before any user click
    Then AddSyncWizardView preserves active notebook context with idle progress bars and hidden error card

  Scenario: SourceLibraryView mounts with pre-populated library sources
    Given a headless Flet session with restored active notebook and populated library sources
    When SourceLibraryView is mounted onto the page before any user click
    Then SourceLibraryView renders source rows with hidden empty-state, hidden pagination, disabled batch actions, and idle progress bar

  Scenario: CompactNotebookView syncs restored active notebook and unextractable warning on mount
    Given a headless Flet session with restored active notebook and live notebooks including unextractable sources
    When CompactNotebookView is mounted onto the page before any user click
    Then CompactNotebookView selects the active notebook, shows the unextractable warning banner, enables execute, and keeps progress idle

  Scenario: MergeNotebooksView syncs live notebooks and checklist on mount
    Given a headless Flet session with restored active notebook and live notebooks including unextractable sources
    When MergeNotebooksView is mounted onto the page before any user click
    Then MergeNotebooksView populates destination options and source checklist with hidden empty-state and idle progress bar

  Scenario: SettingsToolsView mounts with pre-populated persisted config
    Given a headless Flet session with persisted custom configuration
    When SettingsToolsView is mounted onto the page before any user click
    Then SettingsToolsView displays the persisted configuration values with hidden warning and status banners

  # --- 3. Corrupted / Missing Ledger or Config ---

  Scenario: AddSyncWizardView mounts safely with corrupted sync ledger and missing config
    Given a headless Flet session with a corrupted sync ledger and missing config file
    When AddSyncWizardView is mounted onto the page before any user click
    Then AddSyncWizardView mounts without unhandled JSONDecodeError or AttributeError and keeps progress idle

  Scenario: SourceLibraryView mounts safely with corrupted sync ledger and missing config
    Given a headless Flet session with a corrupted sync ledger and missing config file
    When SourceLibraryView is mounted onto the page before any user click
    Then SourceLibraryView mounts without unhandled JSONDecodeError or AttributeError and keeps progress idle

  Scenario: CompactNotebookView mounts safely with corrupted sync ledger and missing config
    Given a headless Flet session with a corrupted sync ledger and missing config file
    When CompactNotebookView is mounted onto the page before any user click
    Then CompactNotebookView mounts without unhandled JSONDecodeError or AttributeError and keeps progress idle

  Scenario: MergeNotebooksView mounts safely with corrupted sync ledger and missing config
    Given a headless Flet session with a corrupted sync ledger and missing config file
    When MergeNotebooksView is mounted onto the page before any user click
    Then MergeNotebooksView mounts without unhandled JSONDecodeError or AttributeError and keeps progress idle

  Scenario: SettingsToolsView mounts safely with corrupted sync ledger and missing config
    Given a headless Flet session with a corrupted sync ledger and missing config file
    When SettingsToolsView is mounted onto the page before any user click
    Then SettingsToolsView mounts without unhandled JSONDecodeError or AttributeError and displays default setup fields

  Scenario: SettingsToolsView mounts safely with corrupted config file
    Given a headless Flet session with a corrupted config file
    When SettingsToolsView is mounted onto the page before any user click
    Then SettingsToolsView mounts without crashing and surfaces a plain-English configuration error

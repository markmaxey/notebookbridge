Feature: Iteration 9 GUI views hardening and Flet 1.1.4 API safety

  Scenario: SourceLibraryView refresh recovers when config load fails
    Given a SourceLibraryView whose config_store load raises StateError
    When the user triggers refresh in SourceLibraryView
    Then SourceLibraryView is no longer refreshing and progress bar is reset to 0.0
    And SourceLibraryView records a user-facing error message

  Scenario: SourceLibraryView reconcile recovers when config load fails
    Given a SourceLibraryView whose config_store load raises StateError
    When the user triggers reconcile in SourceLibraryView
    Then SourceLibraryView mutation lock is cleared and buttons are synced
    And SourceLibraryView records a user-facing error message

  Scenario: SourceLibraryView local deletion recovers when config load fails
    Given a SourceLibraryView with one selected entry and failing config_store
    When the user executes local deletion in SourceLibraryView
    Then SourceLibraryView mutation lock is cleared and progress bar is reset to 0.0
    And SourceLibraryView records a user-facing error message

  Scenario: SourceLibraryView batch removal recovers when coordinator resolver fails
    Given a SourceLibraryView with a failing sync coordinator resolver
    When the user executes batch notebook removal in SourceLibraryView
    Then SourceLibraryView mutation lock is cleared and progress bar is reset to 0.0
    And SourceLibraryView records a user-facing error message

  Scenario: SourceLibraryView local deletion handles None result and string failed_paths keys
    Given a SourceLibraryView whose delete_local_sources returns None or string keys
    When the user executes local deletion in SourceLibraryView
    Then SourceLibraryView clears mutation lock and reports deletion status without crashing

  Scenario: CompactNotebookView handles auth status failure and malformed provider responses
    Given a CompactNotebookView with failing auth status and malformed notebook inventory
    When CompactNotebookView syncs auth prompt, inventory, and resolves sources
    Then CompactNotebookView treats NotebookLM as unauthenticated and skips malformed entries

  Scenario: CompactNotebookView content loss handler handles None audit results and entities
    Given a CompactNotebookView instance
    When CompactNotebookView handles a ContentLossBlockedError with None results and entities
    Then CompactNotebookView shows the guardrail banner without crashing

  Scenario: SettingsToolsView health check re-enables button on malformed report probes
    Given a SettingsToolsView with health check in progress
    When health check completes with None probes or None latency_ms
    Then SettingsToolsView re-enables the health check button and clears checking flag

  Scenario: SettingsToolsView disconnect surfaces warning when provider disconnect raises
    Given a SettingsToolsView whose auth_manager disconnect_provider raises RuntimeError
    When the user disconnects a provider in SettingsToolsView
    Then SettingsToolsView displays a disconnect failure warning

  Scenario: SettingsToolsView bug report handles whitespace error and unwritable downloads dir
    Given a SettingsToolsView with whitespace-only error input and failing diagnostic export
    When the user creates a bug report in SettingsToolsView
    Then SettingsToolsView records the error and returns empty markdown and URL

  Scenario: SettingsToolsView uses Flet 1.1.4 register_service for page services
    Given a SettingsToolsView with a Flet 1.1.4 ServiceRegistry mock
    When SettingsToolsView registers a page service
    Then register_service is called instead of legacy register

  Scenario: SettingsToolsView gh CLI error callback updates export_status_text
    Given a SettingsToolsView with gh CLI submit button
    When gh CLI submission raises RuntimeError
    Then SettingsToolsView updates export_status_text and shows a warning

  Scenario: MergeNotebooksView handles auth failure and malformed inventory and sources
    Given a MergeNotebooksView with failing auth check and malformed inventory and sources
    When MergeNotebooksView checks auth, renders checklist, refreshes warnings, and resolves sources
    Then MergeNotebooksView recovers cleanly without crashing

  Scenario: AddSyncWizardView clear undo snackbar uses Flet 1.1.4 show_dialog API
    Given an AddSyncWizardView attached to a Flet 1.1.4 page with show_dialog
    When the user clears staged candidates in AddSyncWizardView
    Then the page show_dialog method is called with a SnackBar instead of setting page.snack_bar

  Scenario: AddSyncWizardView recovers from update_page, media, discover, IMAP, and export errors
    Given an AddSyncWizardView with failing error banner, constructors, dispatcher, and config_store
    When the user runs update_page, media extraction, discover, IMAP save, process, and export
    Then AddSyncWizardView clears active locks and records user-facing errors without crashing

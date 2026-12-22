Feature: Iteration 13 GUI views fault audit fixes

  Scenario: AddSyncWizardView rejects non-finite similarity threshold in topic discovery
    Given an AddSyncWizardView with a topic and a failing-if-called recommendation engine
    When the user requests topic discovery with minimum relevance "nan"
    Then topic discovery displays a validation error and does not start a background task

  Scenario: AddSyncWizardView ignores non-positive max words during local processing
    Given an AddSyncWizardView with a staged document and max words set to "0"
    When the user processes staged documents to local disk
    Then the local exporter receives a positive max words value

  Scenario: AddSyncWizardView resets crawling state when background dispatch raises
    Given an AddSyncWizardView with a coordinator whose run_background_task raises
    When the user starts a web crawl with a valid URL
    Then the crawl busy flag and progress indicators are reset and the error is recorded

  Scenario: CompactNotebookView resets busy flags when background dispatch raises
    Given a CompactNotebookView with a coordinator whose run_background_task raises
    When the user triggers refresh, preview compaction, and confirm compaction
    Then is_refreshing and is_compacting are false and progress bar is hidden

  Scenario: SourceLibraryView resets busy flags when background dispatch raises
    Given a SourceLibraryView with a coordinator whose run_background_task raises
    When the user triggers refresh, reconcile, local deletion, and batch notebook removal
    Then the library busy flags are false and the progress bar is hidden

  Scenario: SettingsToolsView resets health check and IMAP test buttons when dispatch raises
    Given a SettingsToolsView with a coordinator whose run_background_task raises
    When the user runs the system health check
    Then the health check busy flag is false and the health check button is enabled
    When the user opens the IMAP test dialog and submits a connection test
    Then the IMAP test button is enabled and the dialog progress bar is hidden

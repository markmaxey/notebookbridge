Feature: 27.3 NotebookLM Change Summarization Gateway & Multi-Channel Alerts

  Scenario: Requesting NotebookLM summary of new and updated source diffs via Playwright gateway
    Given an authenticated PlaywrightNotebookLMGateway with a mock page exposing summarize_chat and summary_output selectors
    When calling summarize_changes with focused What's New delta SourceDocuments
    Then the gateway should submit the summarization prompt, wait for summary output, and return non-empty summary text

  Scenario: Triggering InterfaceDriftError with diagnostic DOM snapshot when summary selectors fail
    Given a PlaywrightNotebookLMGateway whose page exposes none of the summarize_chat fallback selectors
    When calling summarize_changes for a notebook
    Then InterfaceDriftError should be raised containing attempted selectors and a scrubbed DOM snapshot

  Scenario: Archiving generated What's New Markdown summary and dispatching Tray and Webhook notifications
    Given a WatchlistMonitorService cycle detecting modified content wired to SystemTrayAdapter and WebhookRelayHub
    When the cycle completes change summarization and archival
    Then a timestamped What's New Markdown summary file should be written atomically and both Tray and HMAC-signed Webhook alerts should be dispatched

  Scenario: Configuring watchlist monitoring and viewing change summaries in GUI and CLI
    Given the notebookbridge watch CLI subcommand and Universal GUI Sources/Monitor workspaces
    When registering a watchlist entry via CLI or GUI and refreshing change summaries
    Then the CLI watch subcommand should exit cleanly and the GUI should persist watchlist entries and display the latest What's New summary

Feature: NotebookLM End-to-End Integration System Flow
  Scenario: End-to-end document ingestion, validation, extraction, consolidation, and state persistence
    Given a multi-format document batch with PDF, HTML, markdown, and tabular raw content
    And a preflight environment validator checking system disk space
    When HTML cleaner scrubs raw HTML content and media extractor processes transcripts
    And table extractor formats tables into Markdown tables
    And consolidation service aggregates the documents into size-capped bundles
    And JsonStateRepository atomically saves state entries to state.json
    Then state repository contains entries with valid SHA-256 hashes
    And the consolidated source bundles retain all document content without loss

  Scenario: End-to-end CLI dispatcher and gateway execution flow
    Given CLI commands for test-health, consolidate, and sync-state
    When main() is invoked sequentially with each CLI subcommand
    Then all CLI commands execute returning exit code 0
    And Playwright gateway and web clipper adapters handle requests successfully

  Scenario: End-to-end GUI controller, help linker, and diagnostic packaging setup
    Given a setup wizard controller initialized with user configuration
    When the wizard completes all configuration steps and preflight health check
    And the GUIDashboard loads state and HelpLinker resolves documentation anchors
    And DiagnosticExporter generates a sanitized support zip bundle
    And PyInstaller spec generator builds notebookbridge.spec configuration
    Then the diagnostic zip bundle exists and contains system metadata
    And PyInstaller build options match packaging specifications

  Scenario: End-to-end adapter resilience, crawling policy, and cloud sync flow
    Given an ethical crawling policy for target host domains
    When dynamic web scraper and IMAP adapter simulate gated registration and auth
    And tenacity retry policy handles transient retries
    And cloud sync and tray scheduler update background synchronization status
    Then crawling policy enforces rate limits and state tracking records sync progress

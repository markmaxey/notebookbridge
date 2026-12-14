Feature: 25.5 Audio Studio, Monitor, Tray, State Inspector & Diagnostics GUI Workspace

  Scenario: Triggering Audio Overview generation with custom host profile and inspecting citation lineage
    Given a mock AudioGateway and source documents in the "Audio Studio" workspace
    When the user configures a PodcastHostProfile, triggers Audio Overview generation, downloads artifacts, and runs citation verification
    Then AudioStudioService, AudioDownloaderService, and CitationVerificationService should display artifact paths and verified lineage edges

  Scenario: Streaming real ingestion progress (0-100%), resuming session checkpoint, and controlling tray scheduler
    Given a configured pipeline with SessionRecoveryEngine checkpoint data and TrayScheduler in "Monitor & Extract"
    When the user inspects checkpoint state, resumes or runs an ingestion job, and toggles TrayScheduler
    Then HardenedEventHub should stream 0 to 100 percent progress updates and SystemTrayAdapter should reflect status transitions

  Scenario: Extracting remote notebook sources to local Markdown archive with inline compaction
    Given a TargetProvider containing remote notebook sources and a target output directory
    When the user executes notebook extraction with inline compaction enabled from "Monitor & Extract"
    Then LocalNotebookExporter should write YAML-enriched compacted Markdown files to disk

  Scenario: Filtering State Inspector entries, retrying failed sources, and exporting sync history JSON
    Given an IngestionState with synced and failed entries loaded into "State, Settings & Diagnostics"
    When the user filters by "FAILED", retries failed entries, and exports sync history JSON
    Then SourceInspectorDashboard should update state entries via AtomicJsonStateRepository and export valid JSON history

  Scenario: Exporting/importing PII-scrubbed config overrides and running preflight session health check
    Given custom configuration overrides and a local HTTP session health fixture in "State, Settings & Diagnostics"
    When the user exports PII-scrubbed config JSON, resets defaults, re-imports the config, and runs PreflightValidator session health check
    Then exported config should contain zero raw PII, overrides should restore cleanly, and preflight metrics should render

  Scenario: Generating 1-click PII-scrubbed diagnostic bundle, GitHub bug report, and context help modal
    Given a simulated error message with PII email/path strings in "State, Settings & Diagnostics"
    When the user generates a diagnostic zip bundle, triggers 1-click GitHub bug report, and opens a HelpTopic modal
    Then DiagnosticExporter should create a PII-scrubbed zip, GitHubBugReporter should build a markmaxey/notebookbridge issue URL, and HelpLinker should display guide content

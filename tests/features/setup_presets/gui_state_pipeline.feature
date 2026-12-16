Feature: 25.1a Shared GUI State, Error Translation, PipelineCoordinator, and Active View Builders

  Scenario: UseCaseDestination, SourceLibraryFilterState, and ClearStagedSnapshot resolve destinations and session state
    Given the GUI state module constants UseCaseDestination, SourceLibraryFilterState, and ClearStagedSnapshot
    When inspecting UseCaseDestination, SourceLibraryFilterState, and NotebookWorkspaceSession
    Then UseCaseDestination should expose all 5 use-case destinations
    And NotebookWorkspaceSession should isolate per-notebook workspace state
    And SourceLibraryFilterState and ClearStagedSnapshot provide filter and undo state

  Scenario: GuiWorkspaceState synchronizes state_dir from state.json and deduplicates merged candidates
    Given a GuiWorkspaceState initialized in a temporary workspace directory
    And an existing state.json file in a second directory containing a synced source entry
    When sync_state_dir switches to the second directory and merge_candidates merges overlapping candidate sources
    Then ingestion_state should reflect the synced entry from the second directory
    And candidate_sources should contain no duplicate entries by URI or ID

  Scenario: FriendlyErrorTranslator scrubs PII and translates domain and generic exceptions
    Given exceptions containing sensitive email, bearer token, home path, and secret strings
    When FriendlyErrorTranslator translates ValidationError, StateError, InterfaceDriftError, and generic RuntimeError
    Then every FriendlyErrorReport should provide actionable title and guidance
    And no raw PII strings should remain in title, user_guidance, technical_summary, or traceback_text

  Scenario: ObsidianTargetProvider, build_target_provider, and Unconfigured Audio Gateways enforce target contracts
    Given a temporary Obsidian vault directory and target provider factory
    When building Obsidian, LocalRAG, AnythingLLM, and NotebookLM target providers and uploading a document to Obsidian
    Then ObsidianTargetProvider should create the notebook folder, write a Markdown file, and list the notebook
    And UnconfiguredAudioGateway and UnconfiguredAudioDownloadGateway should raise ValidationError

  Scenario: PipelineCoordinator executes background tasks, real ingestion pipeline, and in-process WebDashboard lifecycle
    Given a PipelineCoordinator with HardenedEventHub and GuiWorkspaceState configured for Obsidian
    When running a background task, executing run_ingestion on non-mock sources, and starting the in-process WebDashboard on port 0
    Then run_ingestion should persist state.json, export bundles, emit 100 percent progress events, and purge the session checkpoint
    And the in-process WebDashboard should respond HTTP 200 on "/health" and shut down cleanly

  Scenario: Active workspace and use-case view builders mount on a real Flet Session without placeholder stubs
    Given a lightweight app host backed by GuiWorkspaceState and PipelineCoordinator mounted on a real Flet Session
    When building and mounting active workspace and use-case builders onto the Flet Page
    Then every mounted control tree should mount cleanly via get_page_patch with interactive controls and zero "View:" stubs
    And MonitorExtractWorkspace should expose ProgressBar, stage label, runtime mode, endpoint, Execute Ingestion Job, and Launch WebDashboard

  Scenario: MonitorExtractWorkspace preserves live endpoint and runtime mode across sequential callbacks
    Given a lightweight app host backed by GuiWorkspaceState and PipelineCoordinator mounted on a real Flet Session
    When the user updates the Remote Server Endpoint and then switches Runtime Mode in MonitorExtractWorkspace
    Then the app should preserve both the updated endpoint URL and runtime mode
    When the user rebuilds MonitorExtractWorkspace, switches Runtime Mode first, and then updates Remote Server Endpoint
    Then the app should preserve both the switched runtime mode and updated endpoint URL

  Scenario: SourcesDiscoveryWorkspace and ImportExportView async scan updates UI thread and falls back cleanly on minimal host
    Given a minimal host without source loader and a live NotebookBridgeUniversalApp on a session loop
    When clicking "Scan Local Path" and running async candidate scan on both hosts
    Then the minimal host should show a not available message and the live app should scan on the worker and update UI on the loop thread

  Scenario: MonitorExtractWorkspace and UniversalApp execute fallback coordinator ingestion and live async loop ingestion
    Given a fallback host without async ingestion and a live NotebookBridgeUniversalApp on a session loop
    When clicking "Execute Ingestion Job" and running async ingestion on both hosts
    Then both hosts should transition to 100 percent progress and "Ingestion complete" status

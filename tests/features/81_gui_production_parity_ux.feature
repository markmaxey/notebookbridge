Feature: 26.1 Production GUI Gateway Wiring, Auth Flow, Remote Dispatch & UX Parity

  Scenario: Authenticating Google NotebookLM session via notebookbridge auth and GUI button
    Given the NotebookBridge CLI parser and mounted "State, Settings & Diagnostics" workspace
    When executing "notebookbridge auth" and clicking "Authenticate NotebookLM" with an injected PlaywrightNotebookLMGateway
    Then PlaywrightNotebookLMGateway.authenticate should execute against the configured user_data_dir and update session status

  Scenario: Executing NotebookLM sync and Audio Studio generation with default wired gateways
    Given a NotebookBridgeUniversalApp launched via run_universal_app or default gateway wiring
    When inspecting the app default target_gateway, audio_gateway, and audio_download_gateway
    Then all three gateways should resolve to wired PlaywrightNotebookLMGateway instances without Unconfigured errors

  Scenario: Dispatching ingestion jobs and streaming telemetry in REMOTE_SERVER mode
    Given a running WebDashboard server with a PipelineCoordinator job executor and NotebookBridgeUniversalApp set to "REMOTE_SERVER"
    When the user executes an ingestion job from Monitor & Extract targeting the remote endpoint
    Then NotebookBridgeUniversalApp should POST the job to "/api/v1/jobs/ingest" and stream 0 to 100 percent progress updates

  Scenario: Importing preset share links, inspecting detailed source tokens, and viewing global error banner
    Given a mounted NotebookBridgeUniversalApp with a preset share link, synced state entries, and a failing action
    When the user imports the share link, clicks "Inspect" on a state entry, and triggers a validation error in another workspace
    Then ViralityShareEngine.decode_share_link should apply the preset, the inspect modal should show char/word/token stats, and the global error banner should render on every workspace

  Scenario: Selecting paths with FilePicker browse buttons on Local Scan, Config, and Extractor tabs
    Given a mounted NotebookBridgeUniversalApp on a real Flet Session with FilePicker services
    When inspecting controls on Local & Cloud, Notebook Extractor, State Inspector, and Settings & Overrides
    Then FilePicker browse buttons should populate Local Directory Path, Export Output Directory, Sync History Export Path, and Config Export/Import Path

  Scenario: Binding UrlLauncher service safely when Flet context holds a destroyed session page
    Given Flet context_page still references a garbage-collected destroyed Session page
    When building StateDiagnosticsWorkspace on a fresh active Flet Session page
    Then UrlLauncher should attach to the fresh active page without raising a destroyed session RuntimeError

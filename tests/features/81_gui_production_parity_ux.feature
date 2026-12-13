Feature: 26.1 Production GUI Gateway Wiring, Auth Flow, Remote Dispatch & UX Parity

  Scenario: Authenticating Google NotebookLM session via notebookbridge auth and GUI button
    Given the NotebookBridge CLI parser and mounted "State, Settings & Diagnostics" workspace
    When executing "notebookbridge auth" and clicking "Authenticate NotebookLM" with an injected PlaywrightNotebookLMGateway
    Then PlaywrightNotebookLMGateway.authenticate should execute against the configured user_data_dir and update session status

  Scenario: Executing NotebookLM sync and Audio Studio generation with default wired gateways
    Given a NotebookBridgeUniversalApp launched via run_universal_app or default gateway wiring
    When inspecting the app default target_gateway, audio_gateway, and audio_download_gateway
    Then all three gateways should resolve to wired PlaywrightNotebookLMGateway instances without Unconfigured errors

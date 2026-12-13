Feature: 26.1 Production GUI Gateway Wiring, Auth Flow, Remote Dispatch & UX Parity

  Scenario: Authenticating Google NotebookLM session via notebookbridge auth and GUI button
    Given the NotebookBridge CLI parser and mounted "State, Settings & Diagnostics" workspace
    When executing "notebookbridge auth" and clicking "Authenticate NotebookLM" with an injected PlaywrightNotebookLMGateway
    Then PlaywrightNotebookLMGateway.authenticate should execute against the configured user_data_dir and update session status

Feature: 25.2 Setup, Bookmarks, Presets, Encrypted Vault & Multi-Account GUI Workspace

  Scenario: Completing step-by-step setup wizard with custom state and download directories
    Given a mounted NotebookBridgeUniversalApp on the "Setup & Presets" workspace
    When the user enters profile name "Researcher", email "researcher@example.com", custom state_dir, and custom downloads_dir
    And advances through all wizard steps to completion
    Then SetupWizardController and AppConfigStore should produce valid configurations with matching paths
    And GuiWorkspaceState should synchronize state_dir and downloads_dir across all workspaces

  Scenario: Generating 1-click zero-PII configuration profile from Setup workspace
    Given a mounted NotebookBridgeUniversalApp on the "Setup & Presets" workspace
    When the user clicks the "1-Click Zero-PII Config" action button
    Then a zero-PII profile "zero-pii-user@example.com" is generated with 100 percent wizard completion

  Scenario: Importing Netscape HTML and Chrome JSON bookmarks into queued sources
    Given a mounted NotebookBridgeUniversalApp on the "Setup & Presets" workspace
    When the user imports a Netscape HTML bookmark file and a Chrome JSON bookmark file
    Then BookmarkImporter and ImportExportView should queue extracted bookmark URLs without duplicates

  Scenario: Selecting preset pipeline templates in Setup workspace
    Given a mounted NotebookBridgeUniversalApp on the "Setup & Presets" workspace
    When the user selects a built-in preset from PresetLibrary
    Then PresetLibrary should update the active preset configuration

  Scenario: Registering and switching active multi-account profiles in Setup workspace
    Given a mounted NotebookBridgeUniversalApp on the "Setup & Presets" workspace
    When the user registers "personal" and "work" account profiles and switches the active profile to "work"
    Then CloudSyncGateway should report "work" as the active profile

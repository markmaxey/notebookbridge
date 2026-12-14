Feature: 25.2 Setup, Bookmarks, Presets, Encrypted Vault & Multi-Account GUI Workspace

  Scenario: Completing step-by-step setup wizard with custom state and download directories
    Given a mounted NotebookBridgeUniversalApp on the "Setup & Presets" workspace
    When the user enters profile name "Researcher", email "researcher@example.com", custom state_dir, and custom downloads_dir
    And advances through all wizard steps to completion
    Then SetupWizardController should produce a valid WizardConfiguration with matching state_dir and downloads_dir
    And GuiWorkspaceState should synchronize state_dir and downloads_dir across all workspaces

  Scenario: Generating 1-click zero-PII configuration profile from Setup workspace
    Given a mounted NotebookBridgeUniversalApp on the "Setup & Presets" workspace
    When the user clicks the "1-Click Zero-PII Config" action button
    Then a zero-PII profile "zero-pii-user@example.com" is generated with 100 percent wizard completion

  Scenario: Importing Netscape HTML and Chrome JSON bookmarks into queued sources
    Given a mounted NotebookBridgeUniversalApp on the "Setup & Presets" workspace
    When the user imports a Netscape HTML bookmark file and a Chrome JSON bookmark file
    Then BookmarkImporter should queue all extracted HTTP/HTTPS bookmark URLs into candidate sources without duplicates

  Scenario: Selecting preset pipeline templates and generating share links
    Given a mounted NotebookBridgeUniversalApp on the "Setup & Presets" workspace
    When the user selects a built-in preset from PresetLibrary and invokes share link generation
    Then ViralityShareEngine should render a decodable share URL and Markdown badge snippet

  Scenario: Exporting and importing encrypted team vault bundles with passphrase and RBAC role
    Given a mounted NotebookBridgeUniversalApp on the "Setup & Presets" workspace
    When the user exports an encrypted team vault file with passphrase and RBAC role "editor"
    And imports the vault file back with the same passphrase
    Then EncryptedVault should decrypt the preset configuration and enforce RBAC role metadata

  Scenario: Registering and switching active multi-account profiles in Setup workspace
    Given a mounted NotebookBridgeUniversalApp on the "Setup & Presets" workspace
    When the user registers "personal" and "work" account profiles and switches the active profile to "work"
    Then CloudSyncGateway should report "work" as the active profile

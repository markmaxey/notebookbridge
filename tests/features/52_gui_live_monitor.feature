Feature: 18 Desktop GUI Non-Technical Wizard & System Tray Live Monitor

  Scenario: Non-technical visual setup wizard configures test environments
    Given a SetupWizardController initialized with default settings
    When the user updates configuration with primary email "user@example.com" and state directory "state_test"
    And the user triggers the 1-click zero-PII config generator action
    Then a zero-PII configuration profile is created with valid paths
    And the setup wizard reports progress bar completion at 100 percent

  Scenario: System tray applet displays live ingestion status
    Given a TrayScheduler and SystemTrayAdapter with a registered sync callback
    When the background scheduler transitions state to RUNNING and executes a sync operation
    Then the system tray adapter updates its tray status icon to "SYNCING"
    And upon completion the tray status icon transitions to "IDLE" with an updated sync counter

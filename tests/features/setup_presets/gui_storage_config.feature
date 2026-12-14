Feature: Desktop GUI Configurable Storage Workspace
  As a non-technical desktop GUI user
  I want to select custom directories for state data and downloaded files
  So that application state and downloaded media are stored in my preferred locations

  Scenario: Selecting custom state data and media download directories in Setup Wizard
    Given a SetupWizardController instance at state storage configuration step
    When configuring state directory "/tmp/custom_state" and download directory "/tmp/custom_downloads"
    Then the wizard should accept both directory paths and update configuration settings

  Scenario: Validating directory write permissions during desktop GUI setup
    Given a SetupWizardController instance with configured state and download directories
    When validating state storage step
    Then write permissions for state directory and download directory should be verified successfully

  Scenario: Persisting configured state and download paths across application restarts
    Given a completed WizardConfiguration with state file path "/tmp/custom_state/state.json" and workspace directory "/tmp/custom_downloads"
    When exporting configuration settings
    Then state file path and download directory settings should match the configured paths

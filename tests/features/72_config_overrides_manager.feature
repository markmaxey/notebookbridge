Feature: 24.3 Universal Configuration Manager & Default Overrides Editor

  Scenario: Updating user settings overrides pipeline default parameters
    Given a NotebookBridgeUniversalApp instance
    When the user overrides the "max_words" setting to 250000
    And the user overrides the "state_dir" setting to "/custom/state/path"
    Then the active configuration should return "max_words" as 250000
    And the active configuration should return "state_dir" as "/custom/state/path"

  Scenario: Resetting configuration settings restores default parameters
    Given a NotebookBridgeUniversalApp instance with custom settings overrides
    When the user clicks "Reset to Defaults"
    Then the active configuration should match system default parameters

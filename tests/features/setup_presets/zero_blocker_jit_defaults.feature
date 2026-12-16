Feature: Zero-Blocker Default Directories and True JIT Prompts
  As a user opening NotebookBridge
  I want the app to launch directly into useful work using OS-standard directories without setup blockers
  So that I only enter credentials or custom paths when an action strictly requires them

  Scenario: Launch directly into Update Notebook using auto-initialized platformdirs storage without setup blocker
    Given an initial application launch with no prior configuration file
    When the application initializes
    Then standard workspace, state, and download directories are auto-created using platformdirs
    And the user lands directly on Update Notebook without encountering a blocking setup modal

  Scenario: Prompt only for the specific missing credential or path at the moment an action needs it
    Given auto-initialized configuration without optional credentials or vault paths configured
    When the user triggers an action requiring a specific missing credential or destination path
    Then an inline prompt requests only that required parameter in context
    And non-dependent workflows remain accessible without full configuration completion

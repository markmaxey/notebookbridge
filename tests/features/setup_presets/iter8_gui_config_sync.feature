Feature: Iteration 8 GUI config persistence and state directory sync invariants

  Scenario: Overriding state_dir syncs ingestion state and watchlist entries
    Given a NotebookBridgeUniversalApp initialized with an initial state directory
    And a target state directory containing saved ingestion state and watchlist entries
    When the user overrides "state_dir" to the target state directory
    Then workspace_state.state_dir resolves to the target state directory
    And workspace_state.ingestion_state contains the target source
    And workspace_state.watchlist_entries contains the target watchlist entry

  Scenario: Overriding state_dir with blank whitespace or None keeps current state_dir
    Given a NotebookBridgeUniversalApp initialized with an initial state directory
    When the user overrides "state_dir" with blank whitespace and then None
    Then workspace_state.state_dir remains unchanged at the initial directory

  Scenario: Resetting config to defaults preserves the resolved default state_dir
    Given a NotebookBridgeUniversalApp initialized with a resolved storage root
    When the user overrides "state_dir" to a temporary directory and clicks reset
    Then workspace_state.state_dir returns to the initial resolved default directory

  Scenario: AppConfigStore load raises StateError when config_path is a directory
    Given an AppConfigStore pointing at an existing directory
    When AppConfigStore load is called
    Then a StateError is raised indicating config_path is a directory

  Scenario: AppConfigStore load raises StateError on deeply nested JSON
    Given an AppConfigStore with a deeply nested JSON payload exceeding recursion limit
    When AppConfigStore load is called
    Then a StateError is raised for the corrupted config

  Scenario: AppConfigStore load raises StateError on non-UTF-8 bytes
    Given an AppConfigStore with invalid non-UTF-8 binary content
    When AppConfigStore load is called
    Then a StateError is raised for the corrupted config

  Scenario: AppConfigStore load succeeds for UTF-8 BOM config files
    Given an AppConfigStore with a UTF-8 BOM prefixed JSON config
    When AppConfigStore load is called
    Then the persisted profile_name and theme_mode are returned

  Scenario: AppConfigStore load logs a warning and falls back on JSON array root
    Given an AppConfigStore with a JSON array root payload
    When AppConfigStore load is called with warning capture
    Then a default AppConfig is returned and a warning is logged

  Scenario: AppConfig from_dict rejects non-string values for secret and enum fields
    Given a config dictionary with non-string gemini_api_key and enum fields
    When AppConfig.from_dict parses the dictionary
    Then gemini_api_key is empty and enum fields use defaults

  Scenario: AppConfigStore rejects writable regular file as a configured directory
    Given an AppConfigStore whose workspace_dir points to an existing regular file
    When are_configured_paths_writable is called
    Then it returns False

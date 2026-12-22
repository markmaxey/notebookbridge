Feature: Iteration 6 Config, Env-Var Precedence, Schema Migration, Presets, Recommender, and State Matrix
  As a NotebookBridge user and operator
  I want configuration loading, environment overrides, presets, recommendations, and GUI state
  To handle malformed inputs, schema versions, and isolation boundaries safely

  Scenario: NOTEBOOKBRIDGE_CONFIG_PATH overrides platformdirs while blank and whitespace fall back
    Given an isolated fake home directory and platformdirs root
    When default_config_path is evaluated with explicit, empty, and whitespace NOTEBOOKBRIDGE_CONFIG_PATH values
    Then explicit env var wins and empty or whitespace values fall back to platformdirs

  Scenario: Legacy ~/.notebookbridge takes precedence over platformdirs when marker exists
    Given an isolated fake home directory containing a legacy config marker
    When default_config_path and resolve_default_storage_roots are evaluated without env override
    Then both resolve under the legacy ~/.notebookbridge directory

  Scenario: AppConfig.from_dict migrates and sanitizes the full schema_version matrix
    Given a matrix of schema_version values including older, newer, null, bool, negative, float, NaN, and Infinity
    When AppConfig.from_dict parses each entry
    Then valid positive integer and numeric-string versions are preserved and invalid versions fall back to 2

  Scenario: AppConfig.from_dict sanitizes None, wrong-typed, whitespace, and unknown extra keys
    Given an AppConfig dict with None strings, wrong-typed dirs, whitespace dirs, invalid enums, and extra keys
    When AppConfig.from_dict constructs the config
    Then string fields avoid literal None, dir fields fall back to defaults, invalid enums normalize, and extra keys are ignored

  Scenario: AppConfigStore handles corrupt JSON, non-dict JSON, atomic save, and non-destructive reset
    Given an isolated AppConfigStore backed by a temporary directory
    When corrupt JSON, non-dict JSON, round-trip save, and reset_non_destructive are exercised
    Then corrupt JSON raises StateError, non-dict JSON returns defaults, atomic save leaves no temp files, and reset preserves directories

  Scenario: PresetLibrary rejects corrupt JSON, non-string names, and path-traversal names
    Given a fresh PresetLibrary and temporary preset directory
    When importing corrupt JSON, non-object JSON, non-string names, whitespace names, and path-traversal names
    Then invalid presets raise ValueError and valid names round-trip cleanly

  Scenario: PresetLibrary isolates nested mutations and exports JSON atomically
    Given a PresetLibrary with a custom preset containing nested mutable data
    When the caller mutates input and retrieved dicts and exports the preset to disk
    Then internal library state remains unchanged and export leaves no temporary files

  Scenario: ResourceRecommendationEngine handles NaN, Infinity, out-of-range scores, and malformed candidates
    Given a ResourceRecommendationEngine with a search adapter returning non-finite scores and malformed items
    When recommend_resources runs with a similarity threshold
    Then NaN and Infinity scores fall back cleanly, out-of-range scores clamp to unit interval, and malformed items do not crash

  Scenario: GuiWorkspaceState isolates mutable state across instances and notebooks
    Given two fresh GuiWorkspaceState instances in isolated temp directories
    When mutable containers, notebooks, candidates, and state directories are updated
    Then instances do not leak mutations and candidate merges deduplicate without mutating input dicts

  Scenario: FriendlyErrorTranslator sanitizes PII and marker tags from exception reports
    Given an exception containing an email address, path, and status marker tags
    When FriendlyErrorTranslator translates the exception
    Then the resulting report removes marker tags and scrubs PII

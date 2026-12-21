@planned @capability:42 @feature:42.1 @td:TD-004 @td:TD-033
Feature: Domain State Coverage and Validation Probe Hygiene
  As a NotebookBridge maintainer
  I want IngestionState and state coercion helpers fully exercised by BDD scenarios
  So that domain state line coverage meets and exceeds the 80% repository threshold

  Scenario: Coerce an existing ContentHash instance without re-hashing
    Given a validated ContentHash value object
    When _coerce_content_hash is called with that ContentHash instance
    Then the exact same ContentHash instance is returned unchanged

  Scenario: Report is_synced as False for an unregistered source identifier
    Given an empty IngestionState aggregate
    When is_synced is checked for an unregistered source identifier
    Then the result is False

  Scenario: Check source membership using the Python in operator
    Given an IngestionState aggregate with a registered Windows-style source path
    When membership is checked via the in operator using normalized POSIX slashes
    Then the membership check returns True
    And checking an unregistered source identifier via the in operator returns False

  Scenario: Clean up transient directories created by _probe_writable_paths
    Given workspace, state, and downloads paths that do not exist prior to health checking
    When PreflightValidator._probe_writable_paths runs its write probe
    Then any empty directories newly created solely for probing are removed afterward
    And pre-existing directories remain intact

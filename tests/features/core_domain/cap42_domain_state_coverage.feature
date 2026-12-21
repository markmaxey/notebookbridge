@planned @capability:42 @feature:42.1 @td:TD-004
Feature: Domain State Coverage Gate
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

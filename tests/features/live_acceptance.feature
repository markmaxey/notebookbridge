Feature: Live Acceptance Test Suite
  As a QA engineer
  I want live acceptance tests for NotebookBridge
  So that end-to-end target workflows can be verified live with zero PII leaks

  Scenario: Execute zero-PII live acceptance workflow
    Given a valid test configuration environment
    When executing live ingestion pipeline
    Then the operation completes without exposing PII credentials in state logs

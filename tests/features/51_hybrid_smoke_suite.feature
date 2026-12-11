Feature: 17.1 Hybrid Dual-Mode E2E Smoke Test Suite
  As a QA engineer and developer
  I want a hybrid smoke testing suite combining offline CLI process tests with an opt-in live Google NotebookLM canary probe
  So that real-world reliability for non-technical users is guaranteed across nominal, edge, and exceptional inputs

  Scenario: Execute offline CLI smoke suite across nominal, edge, and exceptional input matrix
    Given a local smoke test fixture suite containing nominal, edge, and exceptional input files
    When running the command-line ingestion engine in offline smoke mode
    Then all nominal inputs are parsed and consolidated into state bundles
    And edge inputs with special characters and duplicates are handled cleanly
    And exceptional inputs are quarantined in error logs without crashing the process

  Scenario: Execute live Google NotebookLM canary probe with small data payload
    Given an opt-in live test environment with valid session credentials
    When executing the live Google NotebookLM canary probe using a single tiny document and static URL
    Then the probe successfully authenticates, creates a notebook, and attaches sources

  Scenario: Capture scrubbed diagnostic bundle on live probe failure
    Given a failing live canary probe execution
    When the live probe encounters a DOM drift error or authentication failure
    Then a PII-scrubbed diagnostic bundle and screenshot are captured automatically

Feature: Playwright NotebookLM Gateway Adapter

  Scenario: Authenticating session and selecting a notebook
    Given a PlaywrightNotebookLMGateway initialized with a mock browser context
    When selecting notebook titled "Kingdom Investing"
    Then the gateway should return a valid remote notebook identifier

  Scenario: Uploading a source document via Playwright gateway
    Given a PlaywrightNotebookLMGateway initialized with a mock browser context
    When uploading a SourceDocument titled "Test Research Paper" to notebook "nb_123"
    Then the gateway should return a valid remote source identifier

  Scenario: Deleting a source document via Playwright gateway
    Given a PlaywrightNotebookLMGateway initialized with a mock browser context
    When requesting deletion of remote source "src_999" from notebook "nb_123"
    Then the gateway should confirm successful deletion

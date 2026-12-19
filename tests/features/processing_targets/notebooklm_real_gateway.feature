Feature: 36.4 Real Playwright NotebookLM Gateway
  As a NotebookBridge operator
  I want PlaywrightNotebookLMGateway to perform real browser DOM operations
  So that listing, creating, uploading, deleting, and verifying NotebookLM sources works reliably without stub hashes

  Scenario: List, create, upload bundles, and verify remote NotebookLM sources without stub hashes
    Given a PlaywrightNotebookLMGateway connected to a stateful Playwright page factory
    When the gateway lists notebooks, creates a new notebook, selects it, and uploads a bundle
    Then it executes real locator, click, fill, and set_input_files DOM calls instead of deterministic stub hashes
    And upload_source waits for and returns the verified remote source ID from list_sources
    And fetch_source_content and delete_source interact with the remote source list and confirmation modal

  Scenario: Upload source into a notebook with existing sources avoids strict mode wait violation
    Given a PlaywrightNotebookLMGateway connected to a notebook containing existing sources
    When uploading a new source document into the notebook
    Then the wait condition targets the first element without strict mode error
    And the new source is verified in the remote source list

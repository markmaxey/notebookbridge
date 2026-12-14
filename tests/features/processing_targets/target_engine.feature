Feature: Target Engine and Registry
  As a system service
  I want to register target providers and auto-create notebooks before upload
  So that sources are uploaded seamlessly to any target backend

  Scenario: Register and resolve NotebookLM target provider
    Given a TargetProviderRegistry with a NotebookLMTargetProvider
    When requesting target provider "notebooklm"
    Then the registry returns the NotebookLMTargetProvider instance

  Scenario: Auto-create notebook and upload document
    Given a TargetProviderRegistry with a mock target provider
    When auto-creating notebook "Research Notes" and uploading document "doc-1"
    Then the notebook is created and the document remote ID is returned

  Scenario: Requesting unregistered target provider
    Given an empty TargetProviderRegistry
    When requesting target provider "nonexistent"
    Then a KeyError is raised

  Scenario: NotebookLM target provider method delegation
    Given a NotebookLMTargetProvider wrapping a gateway
    When invoking target provider methods
    Then the methods delegate correctly to the underlying gateway

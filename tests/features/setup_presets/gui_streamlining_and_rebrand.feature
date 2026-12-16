Feature: GUI Workflow Rebrand and Legacy Surface Removal
  As a NotebookBridge user
  I want a streamlined interface focused on primary workflows without jargon or deprecated clutter
  So that navigation is intuitive, plain-language, and free of legacy experimental features

  Scenario: Rebrand Import Process and Export to Update Notebook and purge UC labels from GUI
    Given the NotebookBridge universal application shell is launched
    When inspecting navigation items, view headers, and button labels
    Then the primary ingestion workflow is titled Update Notebook
    And all UC and ST identifier labels and jargon prefixes are purged from the user interface

  Scenario: Remove Quick Ingest, Team Vault, RBAC, Preset Sharing, and Default Export Target from GUI
    Given the desktop and web user interface renders
    When browsing the navigation destinations, sidebar controls, and Preferences forms
    Then Quick Ingest, Team Vault, RBAC, Preset Sharing, and Default Export Target controls are completely absent
    And only the five primary destinations and simplified preferences are accessible

Feature: Just-In-Time Destination Selection and Inline Creation
  As a user configuring export destinations
  I want to create missing destinations inline during export without upfront setup friction
  So that I can target new NotebookLM notebooks, local folders, or cloud storage seamlessly

  Scenario: Create a missing NotebookLM notebook, local/Obsidian folder, workspace, or cloud folder inline during export
    Given the user is on Step 3 Export in Update Notebook
    When the user chooses inline creation for a missing destination target
    Then the system validates the destination name and path preventing traversal or empty names
    And the new target is created, immediately pre-selected in the export checklist, and persisted to configuration

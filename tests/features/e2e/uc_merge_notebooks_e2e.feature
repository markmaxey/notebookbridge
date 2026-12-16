Feature: UC-3 End-to-End Merge Notebooks Workflows
  As a NotebookBridge user
  I want to extract multiple existing notebooks onto disk, deduplicate them, and write a unified notebook or local export end-to-end
  So that related notebooks consolidate safely without losing unextractable sources silently

  Scenario: End-to-end Merge multiple existing source notebooks into a newly created destination notebook
    Given two or more existing source notebooks in the inventory
    When the user selects those source notebooks, reviews any unextractable-source warning, enters a new destination notebook name, and runs Merge
    Then extractable sources are pulled onto disk, deduplicated, re-packed, and uploaded to the new destination notebook leaving originals intact

  Scenario: End-to-end Merge notebooks into an existing destination notebook requiring explicit overwrite confirmation
    Given two source notebooks and an existing destination notebook name
    When the user runs Merge and confirms the overwrite warning prompt
    Then sources are extracted onto disk, deduplicated, and consolidated cleanly into the existing destination notebook

  Scenario: End-to-end Merge notebooks and export simultaneously to Obsidian Vault and Cloud Storage Backup
    Given two source notebooks with overlapping documents
    When the user runs Merge and selects destination notebook plus Obsidian Vault and Cloud Storage Backup outputs
    Then overlapping content is deduplicated on disk, written to the target notebook, formatted into the Obsidian vault, and mirrored to cloud backup

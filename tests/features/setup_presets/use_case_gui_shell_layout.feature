Feature: 32.2 Use-Case Sidebar, Per-Notebook Disk Isolation, Unified Status Bar, and Settings Menu
  As a NotebookBridge user
  I want three primary use cases in a persistent sidebar, strict per-notebook disk isolation, and safe compaction choices
  So that workflows stay clear, notebooks never co-mingle on disk, and remote sources are never silently replaced

  Scenario: Display three primary use cases in persistent sidebar separated from Settings and Tools menu
    Given the desktop GUI window renders on launch
    When inspecting the persistent sidebar NavigationRail and footer
    Then "Import, Process & Export", "Compact a Notebook", and "Merge Notebooks" appear as the three primary use cases separated from the "Settings & Tools" menu and active-profile footer badge

  Scenario: Replace nested tabs and scattered status text with progressive cards and unified status bar
    Given the user is inside "Import, Process & Export"
    When stepping through Step 1 Import, Step 2 Process, and Step 3 Export
    Then each step renders as a progressive card paired with one unified bottom Status & Activity Bar instead of nested sub-tabs or scattered status labels

  Scenario: Support confirmed in-place replacement or new-notebook compaction with unextractable warnings
    Given an existing NotebookLM notebook containing extractable sources and unextractable items
    When the user previews dry-run compaction savings and selects either in-place replacement or creating a new notebook
    Then in-place replacement requires explicit user confirmation and a local backup, while creating a new notebook warns explicitly about every unextractable item remaining only in the original notebook

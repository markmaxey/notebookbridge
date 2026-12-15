Feature: 31.1 Live NotebookLM Discovery, Single-Target Update and Multi-Notebook Merge

  Scenario: Refreshing and listing all existing NotebookLM notebooks in the GUI
    Given an authenticated gateway returning multiple existing NotebookLM notebooks
    When the user clicks Refresh Notebooks in the GUI
    Then all existing notebooks appear in the live inventory for single or multi-selection

  Scenario: Targeting a single existing notebook for source additions and compaction with metrics feedback
    Given a live notebook selected from the GUI inventory or CLI consolidate workflow
    When the user adds, updates, or deletes sources and triggers compaction on that notebook
    Then existing extractable sources and new sources are compacted and synced to that target notebook while CLI and GUI report before/after compaction totals, add/update/delete counts, and each source's size and capacity usage

  Scenario: Merging multiple selected notebooks with compaction into a unique new notebook
    Given two existing notebooks selected in the GUI merge list
    When the user merges them into a new destination notebook name
    Then their extractable sources are compacted into the new notebook while source notebooks stay intact and name collisions are guarded

  Scenario: Preserving unextractable remote sources untouched during live compaction
    Given a live notebook containing both text sources and an unextractable PDF or media source
    When live compaction executes
    Then the unextractable source is preserved untouched and reported as skipped_unextractable

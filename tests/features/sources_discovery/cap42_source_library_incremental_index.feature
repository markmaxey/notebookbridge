@planned @capability:42 @feature:42.4 @td:TD-037 @td:TD-031
Feature: Incremental Source Library Index and Off-Thread GUI Refresh
  As a NotebookBridge user managing a large Markdown workspace
  I want SourceLibraryService to cache unchanged file metadata and the GUI to always index off-thread
  So that workspaces with 10000 or more Markdown files stay responsive

  Scenario: Reuse cached SourceLibraryEntry metadata when mtime_ns and size are unchanged
    Given a workspace containing Markdown source documents indexed once by SourceLibraryService
    When index_workspace is invoked a second time without modifying those files
    Then unchanged files are served from the mtime_ns and size cache without re-reading disk content
    And linked_notebooks metadata is still enriched freshly from the provided ledger

  Scenario: Invalidate cached metadata when a file changes and prune deleted files
    Given a workspace indexed once by SourceLibraryService
    When one Markdown file is modified and another is deleted before re-indexing
    Then the modified file is re-parsed from disk
    And the deleted file is evicted from the index cache and omitted from returned entries

  Scenario: Always dispatch GUI SourceLibraryView refresh off the UI thread
    Given a SourceLibraryView whose app has no coordinator attached
    When the user triggers Refresh in Source Library
    Then index_workspace runs on a background worker thread rather than synchronously on the UI thread

  Scenario: Compare ISO-8601 date boundaries using datetime.fromisoformat
    Given SourceLibraryEntry timestamps with mixed precision or timezone offsets
    When SourceLibraryService filters entries by start and end date bounds
    Then _is_before and _is_after compare parsed datetime values rather than prefix string slices

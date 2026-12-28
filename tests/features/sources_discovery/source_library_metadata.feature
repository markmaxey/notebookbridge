Feature: Source Library Metadata Filtering and Sorting
  As a knowledge worker managing local uncompacted sources
  I want to search, filter, and sort sources by timestamps, location, content type, and linked notebooks
  So that I can curate precise subsets for export and reuse across multiple notebooks without reprocessing

  Scenario: Filter local sources by original timestamp range, processed timestamp range, location, and content type
    Given a local Source Library with uncompacted Markdown documents containing YAML frontmatter and sidecar metadata
    When the user applies metadata filters for original timestamp range, processed timestamp range, folder location, and content type
    Then only sources satisfying all active filter criteria are displayed in the Source Library view
    And selection totals for file count and word count update dynamically

  Scenario: Sort matching source subset by metadata columns and reuse items linked to other notebooks
    Given a filtered subset of local sources linked to existing notebooks in the sync ledger
    When the user sorts the table by metadata columns including title, timestamps, word count, and content type
    And the user selects sources and triggers Add to Notebook(s)
    Then the selected items are staged directly into Update Notebook export readiness without redundant disk reprocessing
    And existing linked notebook relationships remain intact in the sync ledger

  Scenario: Source Library indexer excludes hostile filesystem junk and symlink escapes
    Given a Source Library workspace populated with a hostile filesystem corpus
    When SourceLibraryService indexes the workspace and lists library folders and directory entries
    Then __MACOSX, AppleDouble files, and external symlinks are excluded while valid control documents are indexed

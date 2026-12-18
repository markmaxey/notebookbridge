Feature: 37.2 Interactive Cloud Drive Browser
  As a NotebookBridge user
  I want to browse Google Drive, Dropbox, and OneDrive folders interactively and select nested folders
  So that I can ingest cloud files without hunting for raw public URLs

  Scenario: Browse Google Drive, Dropbox, or OneDrive and recursively ingest selected folder
    Given an authenticated CloudDriveBrowserService for Google Drive, Dropbox, or OneDrive
    When the user navigates into nested folders and initiates a recursive folder scan
    Then CloudDriveBrowserService lists folders and files cleanly and prioritizes mounted local sync folders when present
    And scan_folder_recursive reports live file counts, supports cancellation, and downloads selected SourceDocuments
    And empty folders display "No supported files found in '<folder>'" instead of failing silently

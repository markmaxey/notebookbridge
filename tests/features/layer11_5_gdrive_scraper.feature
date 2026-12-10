Feature: Google Drive Cloud Storage Scraper
  As a document ingestion service
  I want to parse Google Drive file and folder shared URLs
  So that I can extract source documents with metadata for NotebookLM

  Scenario: Parsing a single Google Drive file URL
    Given a GoogleDriveScraper initialized with a mock content fetcher
    When extracting sources from Google Drive URL "https://drive.google.com/file/d/gdrive_file_123/view"
    Then it should return 1 SourceDocument entity
    And the extracted document title should be "Project Proposal.docx"
    And the document content should contain "Project Proposal Overview"
    And the document metadata should contain source URL "https://drive.google.com/file/d/gdrive_file_123/view"

  Scenario: Parsing a Google Drive shared folder URL
    Given a GoogleDriveScraper initialized with a mock folder fetcher
    When extracting sources from Google Drive folder URL "https://drive.google.com/drive/folders/folder_xyz_123"
    Then it should return 3 SourceDocument entities
    And all extracted documents should have breadcrumbs containing "Google Drive" and "Shared Folder"

  Scenario: Extracting content for Google Docs, Sheets, and Slides
    Given a GoogleDriveScraper configured for Google Docs, Sheets, and Slides
    When extracting sources from Google Doc URL "https://docs.google.com/document/d/doc_123/edit"
    Then the extracted document title should be "Quarterly Report"
    And the document content should contain "Q3 Financial Summary"

  Scenario: Handling invalid or inaccessible Google Drive URL
    Given a GoogleDriveScraper with default policy
    When attempting to extract sources from invalid URL "https://drive.google.com/invalid/path/spec"
    Then a ValidationError should be raised

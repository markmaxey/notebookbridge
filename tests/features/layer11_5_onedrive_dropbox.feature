Feature: OneDrive and Dropbox Scrapers with CloudStorageFactory
  As a document ingestion service
  I want to parse OneDrive, SharePoint, and Dropbox URLs using unified factory routing
  So that I can extract source documents across multiple cloud storage platforms

  Scenario: Parsing OneDrive shared URL
    Given a CloudStorageFactory routing a URL "https://1drv.ms/b/s!Am3X9"
    When extracting sources using the routed scraper
    Then it should return 1 SourceDocument entity
    And the extracted document title should be "OneDrive Spec.pdf"
    And the document content should contain "OneDrive cloud content"

  Scenario: Parsing Dropbox shared folder URL
    Given a CloudStorageFactory routing a URL "https://www.dropbox.com/sh/abc123xyz/folder"
    When extracting sources using the routed scraper
    Then it should return 2 SourceDocument entities
    And all extracted documents should have breadcrumbs containing "Dropbox" and "Shared"

  Scenario: Factory routes unknown or invalid URL to ValidationError
    Given an uninitialized factory context
    When requesting a scraper for unsupported URL "https://unsupported-storage.com/file"
    Then a ValidationError should be raised for factory

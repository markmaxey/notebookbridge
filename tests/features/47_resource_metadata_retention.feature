Feature: Enriched Resource Metadata Retention & Header Injection
  As a document consolidation engine
  I want to retain all scrape timestamps, creation/modification dates, and origin URLs/paths in ContextMetadata
  So that every ingested document preserves complete lineage and resource origin headers

  Scenario: Preserving scrape timestamp, dates, and origin URL/path in ContextMetadata
    Given a scraped web resource with URL "https://example.com/article" and creation date "2026-01-15"
    When ContextMetadata is populated during extraction
    Then it should record scraped_at timestamp, creation_date, modification_date, and resource location URL

  Scenario: Formatting ContextMetadata as YAML header in consolidated Markdown documents
    Given a SourceDocument with populated ContextMetadata including dates, author, and location
    When rendering the source document into Markdown format
    Then it should prepend a YAML frontmatter metadata header containing all metadata attributes

  Scenario: Extracting resource creation and modification dates from web and local files
    Given a local file path "/tmp/documents/report.pdf" with filesystem timestamps
    When extracting file metadata for ContextMetadata
    Then it should populate creation_date and modification_date from filesystem metadata

  Scenario: Retaining extended duration and format fields on ContextMetadata domain model
    Given extended ContextMetadata attributes including duration and format
    When constructing the ContextMetadata domain model instance
    Then all extended fields including duration_seconds and file_format should be preserved

  Scenario: Extracting file metadata populates filename, size, local flag, and POSIX location
    Given an existing local text file "sample.txt" with content "Hello World"
    When extract_file_metadata inspects the existing local file
    Then the metadata should record filename, positive file_size, timestamps, is_local True, and POSIX resource_location

  Scenario: Formatting consolidation Markdown ends with heading and body after YAML frontmatter
    Given a SourceDocument with Sample Item ContextMetadata and Body text
    When ConsolidationService formats the document Markdown
    Then the formatted Markdown should include YAML frontmatter fields and end with the Sample Item body

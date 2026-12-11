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

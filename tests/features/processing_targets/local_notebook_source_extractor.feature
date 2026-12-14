Feature: 58.1 Local Notebook Source Extractor & Offline Compaction Exporter

  Scenario: Extracting all notebook sources to local disk Markdown files with YAML frontmatter
    Given a target NotebookLM notebook containing multiple remote sources
    When running the local notebook source extractor to a target local directory
    Then it should download and save each source document as a structured Markdown file with YAML frontmatter

  Scenario: Exporting notebook sources with inline paragraph deduplication and compaction
    Given a target notebook with repetitive paragraph content across sources
    When running local notebook source extraction with the compact option enabled
    Then it should deduplicate paragraphs and write compacted Markdown bundles to local disk

  Scenario: Handling missing or empty notebook during local source extraction
    Given a notebook ID that contains no sources or does not exist
    When attempting local notebook source extraction
    Then it should raise an appropriate validation exception or handle empty extraction gracefully

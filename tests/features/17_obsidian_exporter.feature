Feature: Obsidian Vault Compatible Exporter
  Scenario: Exporting a SourceDocument into an Obsidian Markdown note with YAML front matter
    Given a SourceDocument with title "AI & Safety / Alignment", author "Alice", URL "https://example.com/doc", and tags "ai, safety"
    When exported using ObsidianExporter to a vault directory
    Then the created Markdown file should contain valid YAML front matter and sanitized filename "ai_safety_alignment.md"

  Scenario: Converting document references and breadcrumbs into Obsidian wikilinks
    Given a SourceDocument containing text referencing "See Chapter 1" and breadcrumb "Section A > Topic B"
    When formatted with ObsidianExporter wikilink conversion enabled
    Then internal references should be transformed into Obsidian "[[Chapter 1]]" wikilinks

  Scenario: Exporting a batch of documents generates a valid vault index file
    Given a collection of 3 SourceDocument objects with distinct titles
    When exported as a vault with index generation enabled
    Then the vault directory should contain an "_Vault_Index.md" file linking all exported documents

  Scenario: Filename collisions on distinct notebooks generate unique filenames
    Given two documents titled "AI Safety & Alignment" and "AI Safety / Alignment"
    When sanitizing filenames with hash disambiguation
    Then the resulting filenames should be distinct and contain content hash prefixes

@e2e @iter7 @fault_injection
Feature: Iteration 7 cross-module pipeline fault injection and recovery
  As a NotebookBridge user
  I want the ingestion, compaction, deduplication, library, and Obsidian export pipeline
  To recover gracefully from malformed inputs, HTTP/redirect faults, filename collisions, and disk-write failures without leaving temp files behind

  Scenario: End-to-end crawler through Obsidian export recovers from HTTP and redirect faults
    Given a crawler target graph with partial HTTP errors, blocked redirects, redirect loops, cycles, and depth limits
    When the documents flow through HTML cleaning, streaming compaction, bundle optimization, deduplication, source library, and Obsidian export
    Then valid pages are exported cleanly with zero leftover temp files and all unsafe redirects are blocked

  Scenario: HTML cleaner handles empty, malformed, binary, deeply nested, and script-edge payloads
    Given a collection of malformed, empty, binary-noise, deeply nested, and unclosed script or style HTML payloads
    When each payload is cleaned to Markdown and scanned for RSS feeds
    Then every payload completes without raising and strips unsafe script and style tags

  Scenario: Crawler stops cleanly when fetch is cancelled mid-crawl
    Given a multi-page crawl graph and a cancellation event triggered after the first page
    When crawl_with_report executes
    Then the outcome is marked cancelled with partial results and no exceptions

  Scenario: Streaming compactor and bundle optimizer handle zero-byte, giant, duplicate, and emoji titles
    Given documents containing zero-byte content, a giant document exceeding the word budget, duplicate titles, and emoji YAML-injection titles
    When the documents are processed by StreamingCompactor and BundleOptimizer
    Then boundary integrity is preserved and the giant document is isolated in its own bundle

  Scenario: Local backup prevents collision overwrites, truncates long IDs, and cleans up on OSError
    Given source documents with colliding IDs and an oversized UTF-8 ID
    When SingleNotebookCompactionEngine creates a local backup and also encounters a mid-backup OSError
    Then distinct files are preserved without overwrite, long IDs fit filesystem limits, and failed backups leave zero partial directories or temp files

  Scenario: LocalNotebookExporter prevents collision overwrites, truncates long IDs, and writes atomically
    Given source documents with colliding IDs and an oversized UTF-8 ID
    When LocalNotebookExporter exports sources and also encounters a mid-export OSError
    Then all exported documents preserve distinct content and failed exports leave zero temp files

  Scenario: ObsidianExporter sanitizes unsafe collision suffixes, handles YAML injection, and writes atomically
    Given colliding documents with unsafe URL or traversal IDs, forbidden filename characters, long emoji titles, and YAML injection characters
    When ObsidianExporter exports the vault and also encounters a mid-export OSError
    Then all files stay inside the vault with valid YAML frontmatter, existing content is preserved on failure, and zero temp files remain

@cap-discovery @iter5-fuzz
Feature: Deterministic fuzzing and adversarial boundary testing for extractors and formatters
  As a NotebookBridge maintainer
  I want extractors, parsers, cleaners, and bundle formatters to handle adversarial inputs safely
  So that malformed web pages, media payloads, and extreme titles never crash ingestion

  Scenario: Empty, whitespace, null-byte, and control-char inputs across text and HTML helpers
    Given a set of degenerate empty, whitespace, null-byte, and control-char payloads
    When I pass every payload through parsers, cleaners, table extraction, and obsidian helpers
    Then every call succeeds without unhandled exceptions and preserves sanitized output invariants

  Scenario: Deeply nested HTML, unclosed tags, malformed entities, and script payloads
    Given deeply nested HTML documents with 250 divs and tables plus malformed markup
    When I clean HTML, strip boilerplate, discover feeds, and extract tables
    Then extraction terminates without recursion errors and omits script and style payloads

  Scenario: Malformed and ragged HTML and Markdown tables
    Given ragged HTML tables with uneven rows, empty headers, pipes, newlines, and span attributes
    When I convert them with MarkdownTableConverter
    Then every emitted Markdown table has consistent column counts and escaped cell separators

  Scenario: Adversarial URLs in recursive_url_crawler and media ID extractors
    Given a list of adversarial URLs including malformed IPv6, schemes, fragments, and long paths
    When I canonicalize URLs, extract anchor links, and parse YouTube and Vimeo IDs
    Then no URL helper raises unexpected exceptions and unsafe schemes are rejected

  Scenario: Malformed and non-finite timestamps in media caption parsers
    Given VTT, SRT, timedtext XML, and Podcasting 2.0 JSON payloads with NaN, Inf, and bool times
    When I parse each caption payload with timestamps enabled
    Then no caption parser raises ValueError or OverflowError

  Scenario: BundleOptimizer, StreamingCompactor, and RedundancyPruningService boundaries
    Given boundary document lists with empty input, huge items, duplicates, unicode, and YAML chars
    When I run bundling, streaming compaction, and redundancy pruning
    Then outputs satisfy word, boundary, valid YAML frontmatter, and deduplication invariants

  Scenario: Obsidian filename, frontmatter, wikilink, and duplicate-title edge cases
    Given Obsidian documents with empty, reserved, multiline, duplicate, and overlong titles
    When I sanitize filenames, format documents, and export a vault to a temporary directory
    Then all filenames are filesystem-safe, under 255 bytes, valid YAML, and collision-free

  Scenario: Deterministic seeded fuzz campaign across extractors and formatters
    Given a deterministic random generator seeded with 20261221
    When I execute 80 randomized fuzz iterations across HTML, tables, URLs, captions, and Obsidian
    Then zero unexpected exceptions or broken invariants occur

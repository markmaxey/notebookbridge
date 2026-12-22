Feature: Hostile Inputs, URL Spoofing, JSON Scalars, CRLF, and Temporal Boundary Matrix

  Scenario: YouTube extractor rejects spoofed subdomains, prefixes, query redirects, userinfo, and IPv6 hosts
    Given a list of spoofed YouTube URLs using subdomains, prefixes, redirects, userinfo, and IPv6 literals
    When MediaTranscriptExtractor extracts YouTube IDs from the spoofed URLs
    Then every spoofed URL should return None

  Scenario: YouTube extractor accepts uppercase scheme and host on valid URLs
    Given valid YouTube URLs with uppercase schemes and hostnames
    When MediaTranscriptExtractor extracts YouTube IDs from the valid uppercase URLs
    Then every valid uppercase URL should return the expected video ID

  Scenario: YouTube extractor ignores embedded spoofed IDs inside query parameters on valid hosts
    Given valid YouTube URLs carrying embedded spoofed IDs in secondary query parameters
    When MediaTranscriptExtractor extracts YouTube IDs from those URLs
    Then every extracted ID should match the real video ID rather than the spoofed ID

  Scenario: Vimeo extractor rejects spoofed hosts and accepts uppercase valid Vimeo URLs
    Given a Vimeo caption map with a real transcript and spoofed plus uppercase Vimeo URLs
    When MediaTranscriptExtractor extracts Vimeo captions for each URL
    Then spoofed Vimeo URLs should not return the real transcript
    And uppercase valid Vimeo URLs should return the real transcript

  Scenario: DynamicWebScraper URL validation rejects non-HTTP schemes and empty hosts
    Given hostile URLs with javascript, file, and missing-host patterns
    When DynamicWebScraper validates each URL
    Then every hostile URL should raise ValidationError

  Scenario: EventEmitRequest rejects non-object JSON roots, wrong payload types, and blank event types
    Given a WebDashboard test client
    When hostile scalar and non-object JSON payloads are posted to the events emit endpoint
    Then every invalid payload should return HTTP 422

  Scenario: EventEmitRequest rejects NaN and Infinity JSON scalars without returning HTTP 500
    Given a WebDashboard test client
    When raw JSON payloads containing NaN, Infinity, or -Infinity are posted to the events emit endpoint
    Then no request should return HTTP 500

  Scenario: EventEmitRequest handles deeply nested dicts and unicode control characters safely
    Given a WebDashboard test client
    When a deeply nested dict payload and unicode control character payloads are posted to the events emit endpoint
    Then the endpoint should handle them without HTTP 500 errors

  Scenario: RedundancyPruningService deduplicate_paragraphs normalizes mixed line endings and BOM
    Given a document containing CRLF, bare CR, Unicode line separators, and a leading BOM duplicate paragraph
    When RedundancyPruningService deduplicates paragraphs within the document
    Then duplicate paragraphs should be collapsed and no CR or Unicode line separator or BOM should remain

  Scenario: RedundancyPruningService deduplicate_paragraphs_across_documents normalizes mixed line endings and BOM
    Given two documents sharing a paragraph with differing CRLF, bare CR, and leading BOM prefixes
    When RedundancyPruningService deduplicates paragraphs across both documents
    Then the duplicate paragraph should be removed from the second document and no CR or BOM should remain

  Scenario: BundleOptimizer normalizes mixed CRLF and bare CR line endings in consolidated bundles
    Given source documents containing CRLF, bare CR, and Unicode line separators
    When BundleOptimizer creates consolidated bundles
    Then no bundle content should contain CR or Unicode line separator characters

  Scenario: SingleNotebookCompactionEngine strip_boilerplate normalizes mixed line endings and BOM-prefixed boilerplate
    Given raw text containing CRLF, bare CR, Unicode line separators, and BOM-prefixed boilerplate lines
    When SingleNotebookCompactionEngine strips boilerplate from the text
    Then the cleaned output should exclude the boilerplate and contain no CR or Unicode line separator or BOM

  Scenario: Source library date range validation compares date-only and datetime boundaries accurately
    Given date-only and datetime filter boundary pairs for the source library
    When SourceLibraryService validates and filters against those boundaries
    Then same-day boundaries should pass and strictly inverted boundaries should raise ValidationError

  Scenario: Source library handles opposite UTC offsets and DST transitions when filtering and sorting
    Given source library entries with opposite UTC offsets and DST transition timestamps
    When SourceLibraryService filters and sorts those entries by original_timestamp
    Then filtering and descending sort order should reflect true UTC instants

  Scenario: Source library temporal parser accepts valid leap-day and rejects invalid leap-day safely
    Given valid leap-day 2024-02-29 and invalid leap-day 2026-02-29 strings
    When the source library parses and filters against leap-day boundaries
    Then 2024-02-29 should parse and match while 2026-02-29 should fail parsing without crashing

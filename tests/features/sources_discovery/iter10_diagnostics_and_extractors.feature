@sources_discovery @iter10 @diagnostics @extractors
Feature: Iteration 10 Diagnostics and Extractor Bug Fixes
  As a NotebookBridge user
  I want bounded memory reads, Content-Type guards, and accurate media parsing
  So that large logs, binary URLs, and edge-case transcripts are handled safely

  Scenario: DiagnosticExporter tails oversized log files without reading whole file
    Given a log file larger than MAX_LOG_BYTES with numbered lines
    When DiagnosticExporter exports the diagnostic bundle
    Then errors.log contains only the trailing lines within MAX_LOG_LINES and MAX_LOG_BYTES
    And the partial first line from byte truncation is dropped

  Scenario: DiagnosticExporter strips UTF-8 BOM on small logs and handles invalid bytes
    Given a small log file starting with a UTF-8 BOM and containing invalid bytes
    When DiagnosticExporter exports the diagnostic bundle
    Then errors.log does not begin with a UTF-8 BOM
    And invalid bytes are replaced cleanly without raising

  Scenario: DiagnosticExporter handles empty log files cleanly
    Given an empty log file
    When DiagnosticExporter exports the diagnostic bundle
    Then errors.log is empty inside the bundle

  Scenario: RecursiveUrlCrawler skips non-text Content-Type responses without reading text
    Given a crawler receiving HTTP 200 with a binary Content-Type header
    When the crawler fetches the URL with _default_fetch_with_error
    Then no document is returned and a transport CrawlErrorRecord is recorded
    And response.text is never accessed

  Scenario: RecursiveUrlCrawler accepts textual and missing Content-Type headers
    Given a crawler receiving HTTP 200 with allowed text or missing Content-Type headers
    When the crawler fetches each URL with _default_fetch_with_error
    Then every allowed Content-Type returns a SourceDocument without error

  Scenario: MediaTranscriptExtractor bounds urllib response read size
    Given a urllib response returning more bytes than the caption cap
    When _fetch_url_text fetches the caption URL
    Then response.read is called with _MAX_CAPTION_RESPONSE_BYTES

  Scenario: parse_selection_indices accepts spaces around range hyphens
    When parse_selection_indices parses "1 - 3, 5" for 6 items
    Then it returns zero-based indices 0, 1, 2, 4

  Scenario: Podcast JSON transcript containing arrow marker parses as JSON
    Given a JSON podcast transcript containing "-->" in a segment body without MIME type
    When _parse_podcast_transcript_payload parses the payload
    Then the extracted transcript contains the speaker and segment text

  Scenario: Media expand helpers do not mutate caller ItemSelectionFilter
    Given an ItemSelectionFilter with max_items set to None
    When expand_youtube_playlist, expand_apple_podcast_show, and expand_vimeo_showcase run with max_episodes
    Then the caller ItemSelectionFilter still has max_items equal to None
    And each expand call respects its own max_episodes limit

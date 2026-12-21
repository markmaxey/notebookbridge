Feature: Iteration 8 Web Routers, Dashboard, and Extractors Audit
  Boundary, fault, NaN/Inf, malformed-input, Unicode, and resource-leak regression tests
  for web routers, web dashboard, table extractor, document parsers, and media extractor.

  Scenario: Metrics REST endpoint sanitizes non-finite float values
    Given a SystemMetricsCollector reporting NaN CPU and Infinity RAM
    When a client requests GET /api/v1/metrics
    Then the response status is 200 and non-finite metrics are sanitized to 0.0

  Scenario: Metrics WebSocket sanitizes non-finite float values
    Given a SystemMetricsCollector reporting -Infinity CPU and NaN RAM
    When a client connects to /ws/metrics and receives one frame
    Then the WebSocket frame contains finite zero values for CPU and RAM

  Scenario: Status WebSocket unsubscribes on disconnect
    Given a WebDashboard app with an EventHub
    When a client connects to /ws/status receives an event and disconnects
    Then the EventHub subscriber count returns to 0

  Scenario: EventEmitRequest rejects non-finite floats nested inside tuples
    Given an EventEmitRequest payload containing a NaN float inside a tuple
    When EventEmitRequest validation runs
    Then validation raises a ValueError about non-finite floats

  Scenario: Validation error handler safely serializes bytes and set inputs as HTTP 422
    Given a validation error payload containing bytes, sets, and non-finite floats
    When _sanitize_validation_errors processes the payload
    Then the resulting payload is strictly JSON-serializable

  Scenario: RemoteIngestRequest rejects non-positive max_words
    Given a WebDashboard FastAPI test client
    When a client posts /api/v1/jobs/ingest with max_words 0 and -10
    Then both requests return HTTP 422

  Scenario: Dashboard HTML guards metrics rendering and WebSocket JSON parsing
    Given a WebDashboard FastAPI test client
    When a client fetches the root dashboard HTML
    Then the HTML uses Number.isFinite for metrics and try/catch around JSON.parse

  Scenario: MarkdownTableConverter handles empty rows, pipes, newlines, and nested tables
    Given HTML containing a table with a nested table, pipe characters, and multiline cells
    When MarkdownTableConverter extracts tables from the HTML
    Then outer and nested tables are extracted cleanly without leaking nested rows

  Scenario: Binary stream helper raises DocumentCorruptedError for non-latin-1 strings
    Given a document parser receiving a string with non-latin-1 Unicode characters
    When the parser attempts to parse the string directly
    Then it raises DocumentCorruptedError instead of UnicodeEncodeError

  Scenario: XlsxParser closes loaded workbooks after parsing
    Given a valid minimal XLSX workbook in bytes
    When XlsxParser parses the workbook
    Then both data-only and formula workbooks are closed

  Scenario: parse_selection_indices clamps huge ranges without hanging
    Given a selection string "1-999999999" and max_count 5
    When parse_selection_indices runs
    Then it returns [0, 1, 2, 3, 4] immediately

  Scenario: ItemSelectionFilter wraps malformed ISO date_after errors consistently
    Given an ItemSelectionFilter with date_after "2025-13-45T99:00:00"
    When get_parsed_date_after is called
    Then it raises ValueError with the expected format hint

  Scenario: Timedtext XML parser ignores NaN duration without poisoning paragraph breaks
    Given YouTube timedtext XML where a cue has dur="nan" followed by a gap cue
    When _parse_timedtext_xml parses the XML
    Then parsing succeeds without crashing or emitting NaN

  Scenario: Apple podcast helpers handle malformed bracketed IPv6 URLs gracefully
    Given a malformed URL "http://[invalid"
    When extract_apple_podcast and expand_apple_podcast_show are called
    Then both return fallback metadata without raising ValueError

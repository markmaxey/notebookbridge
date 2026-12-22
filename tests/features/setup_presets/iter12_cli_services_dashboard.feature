Feature: CLI, Services, and Web Dashboard Iteration 12 Bug Fixes

  Scenario: _validate_writable_dir returns None for paths containing embedded null bytes
    When _validate_writable_dir is called with a path containing a null byte
    Then it returns None without raising ValueError

  Scenario: _load_documents_from_file raises ValidationError for null-byte paths
    When _load_documents_from_file is called with a json path containing a null byte
    Then a ValidationError is raised for the json path
    When _load_documents_from_file is called with a markdown path containing a null byte
    Then a ValidationError is raised for the markdown path

  Scenario: _format_browser_url brackets IPv6 literals and maps unspecified addresses
    When _format_browser_url formats host "0.0.0.0" and port 8000
    Then the browser URL is "http://127.0.0.1:8000"
    When _format_browser_url formats host "::" and port 8000
    Then the browser URL is "http://[::1]:8000"
    When _format_browser_url formats host "::1" and port 8080
    Then the browser URL is "http://[::1]:8080"
    When _format_browser_url formats host "127.0.0.1" and port 9000
    Then the browser URL is "http://127.0.0.1:9000"
    When _format_browser_url formats host "localhost" and port 8000
    Then the browser URL is "http://localhost:8000"

  Scenario: RedundancyPruningService rejects non-finite, boolean, and out-of-range thresholds
    Given two distinct sample documents for redundancy pruning
    When RedundancyPruningService is initialized with invalid thresholds
    Then each invalid initialization raises ValidationError
    When prune_near_duplicates is called with invalid override thresholds
    Then each invalid override raises ValidationError

  Scenario: ConsolidationService._is_local_or_cached strips leading whitespace before scheme checks
    Given a document whose URL has leading whitespace before "https://"
    When _is_local_or_cached evaluates the document
    Then it returns False

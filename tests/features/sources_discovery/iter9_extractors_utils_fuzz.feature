Feature: Iteration 9 extractor and utility boundary fuzzing

  Scenario: RSS feed discovery accepts MIME types with charset parameters
    Given raw HTML containing alternate feed links with charset parameters
    When RSS feeds are discovered against "https://example.com"
    Then the discovered feeds include "https://example.com/feed.json" and "https://example.com/feed.xml"

  Scenario: HTML cleaner handles malformed URLs null bytes and nested unsafe tags
    Given malformed HTML payloads with null bytes and nested script tags
    When each payload is cleaned to markdown
    Then no exceptions are raised and script text is absent

  Scenario: Boilerplate filter safely handles nested noise classes and tags
    Given HTML with nested cookie banners and nested nav script tags
    When the boilerplate filter cleans the HTML
    Then the main paragraph text is preserved without errors

  Scenario: Crawler SSRF guard blocks non-canonical IPv4 literals
    Given crawl target URLs using decimal hex octal and shortened IPv4 forms
    When each URL is validated by the crawl SSRF guard
    Then every non-canonical private or loopback URL is rejected

  Scenario: Crawler SSRF guard allows public non-private IPv4 and domain URLs
    Given public crawl target URLs including a dotted public IPv4 address
    When each URL is validated by the crawl SSRF guard
    Then every public URL is allowed

  Scenario: Crawler canonicalization normalizes dot segments and strips unsafe schemes
    Given URLs with dot segments duplicate slashes fragments and unsafe schemes
    When each URL is canonicalized
    Then dot segments are collapsed and unsafe schemes return empty strings

  Scenario: Crawler title extraction parses title tags with attributes
    Given HTML containing a title element with a lang attribute
    When the document title is extracted
    Then the extracted title is "Attributed Title"

  Scenario: Cloud placeholder precheck handles PermissionError from is_file
    Given a file path whose is_file check raises PermissionError
    When hydrate_cloud_placeholder_result is called
    Then it returns a non-hydrated result with status "error"

  Scenario: Diagnostics sanitizer redacts Basic authorization headers alongside Bearer tokens
    Given a log line containing both Basic and Bearer authorization headers
    When sanitize_pii scrubs the log line
    Then neither credential value remains in the sanitized output

  Scenario: DiagnosticExporter handles a directory or unreadable log path gracefully
    Given a directory path passed as the diagnostic log file
    When export_bundle creates the diagnostic archive
    Then the archive succeeds and contains the fallback errors.log entry

  Scenario: File metadata extraction handles empty paths without statting cwd
    Given an empty string and a whitespace-only string as file paths
    When extract_file_metadata is called on each
    Then file_size is 0 timestamps are empty and resource_location is empty

  Scenario: File metadata extraction handles embedded null bytes without raising ValueError
    Given a file path containing an embedded null byte
    When extract_file_metadata is called
    Then it returns fallback metadata with file_size 0 and no exception is raised

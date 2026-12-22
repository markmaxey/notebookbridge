Feature: Iteration 10 adapter edge cases and resilience
  As a NotebookBridge maintainer
  I want adapter edge cases in OCR, Gmail, dynamic scraping, web clipping, and target providers handled safely
  So that malformed inputs, partial failures, and API quirks do not crash or leak resources

  Scenario: OCR preprocesses palette and 1-bit images without grayscale
    Given palette and 1-bit PNG image bytes
    When OCR preprocessing runs with grayscale disabled and contrast enabled
    Then both preprocessed outputs are valid PNG bytes

  Scenario: OCR extract_to_source_document emits a valid file URI for a Path
    Given a temporary PNG file on disk
    When extract_to_source_document runs without metadata for the file path
    Then the resulting source_url matches the resolved file as_uri value

  Scenario: Gmail parser falls back to msg when Message-ID header is blank
    Given a raw email with a whitespace-only Message-ID header
    When the raw email is parsed by GmailAttachmentScraper
    Then the body document id uses the fallback msg identifier

  Scenario: DynamicWebScraper rejects malformed IPv6 URLs with ValidationError
    Given a DynamicWebScraper with a fake page factory
    When scrape_url is called with a malformed IPv6 URL
    Then a ValidationError is raised

  Scenario: DynamicWebScraper normalizes equivalent host forms for crawl delay
    Given a DynamicWebScraper with a 5 second crawl delay and fake clock
    When scraping example.com followed by explicit port 443 and trailing dot forms
    Then the waiter is invoked for both subsequent requests on the same host

  Scenario: DynamicWebScraper stops Playwright if Chromium launch fails
    Given a DynamicWebScraper whose Playwright launch raises RuntimeError
    When scrape_url is called
    Then Playwright stop is invoked to prevent resource leaks

  Scenario: WebClipper rejects malformed IPv6 and empty-host URLs
    Given a WebClipperEndpoint without authentication
    When clip requests are sent with malformed IPv6 or empty-host URLs
    Then each request raises ValueError

  Scenario: WebClipper rejects non-ASCII auth tokens with PermissionError
    Given a WebClipperEndpoint configured with an auth token
    When a clip request supplies a non-ASCII auth token
    Then a PermissionError is raised instead of TypeError

  Scenario: NotebookLMTargetProvider respects boolean false extractable from fetch
    Given a NotebookLMTargetProvider whose fetch_source_content returns extractable False
    When pull_sources runs for the notebook
    Then the source is skipped with an unextractable warning

  Scenario: AnythingLLMProvider list_notebooks handles null documents and null fields
    Given an AnythingLLMProvider returning null documents and null slug fields
    When list_notebooks is called
    Then no TypeError occurs and None strings are not emitted

  Scenario: Target providers coerce integer IDs to strings and preserve zero counts
    Given AnythingLLM and LocalRAG providers returning integer IDs and zero document counts
    When workspaces collections and documents are created uploaded and listed
    Then returned identifiers are strings and zero counts are preserved

Feature: Iteration 11 media, web clipper CSRF, OCR, and PDF extractor hardening

  Scenario: WebClipper rejects untrusted Origin and opaque null Origin on POST
    Given a running WebClipperEndpoint without authentication
    When POST requests are sent to /api/clip with untrusted or null Origin headers
    Then each rejected response has HTTP status 403

  Scenario: WebClipper rejects cross-site Sec-Fetch-Site on POST unless from extension
    Given a running WebClipperEndpoint without authentication
    When POST requests are sent to /api/clip with Sec-Fetch-Site cross-site
    Then a browser cross-site POST is rejected with 403 and an extension POST succeeds

  Scenario: WebClipper rejects untrusted or malformed Host headers on GET and POST
    Given a running WebClipperEndpoint without authentication
    When GET /api/health and POST /api/clip are sent with untrusted or malformed Host headers
    Then each rejected response has HTTP status 403

  Scenario: WebClipper allows omitted Origin and loopback or extension origins on POST
    Given a running WebClipperEndpoint without authentication
    When valid POST requests are sent with no Origin, loopback Origin, and extension Origin
    Then each allowed response has HTTP status 200 and status success

  Scenario: MediaTranscriptExtractor parses escaped captionTracks with nested quotes and backslashes
    Given escaped YouTube watch HTML containing nested quotes, backslashes, and brackets
    When extracting caption tracks via MediaTranscriptExtractor
    Then the decoded track baseUrl and name match the exact expected values

  Scenario: MediaTranscriptExtractor raises ValueError on malformed title_pattern regex
    Given a MediaTranscriptExtractor and sample media items
    When filtering items with an unclosed regex title_pattern
    Then filter_items raises ValueError mentioning title_pattern

  Scenario: OCREngineAdapter warns and returns valid PNG when deskew option is enabled
    Given an OCREngineAdapter and sample RGB PNG bytes
    When preprocess_image is called with deskew enabled
    Then a warning is logged about deskew being unsupported and valid PNG bytes are returned

  Scenario: PDF value decoder handles UTF-16BE and UTF-16LE BOM byte strings
    Given UTF-16BE, UTF-16LE, and UTF-8 PDF metadata byte strings
    When decoding them with _decode_pdf_value
    Then all three decode cleanly without replacement characters

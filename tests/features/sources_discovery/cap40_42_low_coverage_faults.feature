Feature: CAP-40 to CAP-42 Low-Coverage Adapter and Service Fault Edge Cases
  As a NotebookBridge maintainer
  I want malformed external payloads, corrupt metadata, empty responses, and I/O errors
  to be handled safely across media discovery, Gmail scraping, media extraction, and AST security scanning
  So that public methods never leak unhandled KeyError, AttributeError, TypeError, LookupError, or OSError exceptions

  # --- MediaDiscoveryService ---

  Scenario: Media discovery ignores blank queries and non-positive limits
    Given a MediaDiscoveryService with a recording fetcher
    When searching public media with blank query or non-positive max_results
    Then no HTTP fetch is attempted and an empty list is returned

  Scenario: YouTube search falls back to anchor extraction on corrupt ytInitialData JSON
    Given a MediaDiscoveryService with a fetcher returning corrupt ytInitialData and valid watch links
    When searching public media on "youtube" for "python"
    Then valid YouTube video items are extracted via anchor fallback

  Scenario: YouTube renderer parsing skips missing videoId and tolerates malformed nested metadata
    Given a MediaDiscoveryService with ytInitialData containing malformed and valid videoRenderers
    When searching public media on "youtube" for "ml"
    Then only the valid videoRenderer is returned with fallback metadata

  Scenario: Vimeo search tolerates corrupt JSON, invalid JSON-LD, and extracts fallback anchor links
    Given a MediaDiscoveryService with malformed Vimeo JSON and HTML containing broken JSON-LD plus valid links
    When searching public media on "vimeo" for "design"
    Then valid Vimeo items are recovered without raising exceptions

  Scenario: iTunes podcast search skips corrupt JSON and malformed result entries
    Given a MediaDiscoveryService with corrupt and partially malformed iTunes podcast JSON payloads
    When searching public media on "podcast" for "history"
    Then only well-formed podcast feed entries are returned

  Scenario: Podcast RSS expansion handles empty XML, malformed XML, missing channel, and sparse items
    Given a MediaDiscoveryService receiving empty, malformed, channelless, and sparse RSS XML feeds
    When expanding playlist or feed URLs across those RSS payloads
    Then empty or safely defaulted podcast items are returned without crashing

  Scenario: Media discovery isolates HTTP, OS timeout, and ValueError failures across platforms
    Given a MediaDiscoveryService whose fetcher fails for YouTube and Vimeo but succeeds for podcasts
    When searching public media on "all" for "ai"
    Then podcast results are still returned despite errors on other platforms

  Scenario: Expand playlist or feed handles blank URL, non-positive cap, inline XML, and collection routing
    Given a MediaDiscoveryService with collection fixtures for YouTube, Vimeo, and inline RSS XML
    When expanding blank, capped, inline XML, YouTube playlist, and Vimeo showcase inputs
    Then each input routes correctly and honors max_items truncation

  # --- GmailAttachmentScraper ---

  Scenario: Gmail scraper wraps IMAP and socket failures into domain exceptions
    Given GmailAttachmentScraper instances configured with failing IMAP connect and login clients
    When connecting to each failing IMAP configuration
    Then GmailConnectionError and GmailAuthenticationError are raised appropriately

  Scenario: Gmail scraper disconnect suppresses client errors and clears client handle
    Given a GmailAttachmentScraper whose IMAP client raises on close and logout
    When disconnecting from the server
    Then no exception escapes and the internal client reference is cleared

  Scenario: Gmail scraper select_folder auto-connects and retries unquoted folder name
    Given a GmailAttachmentScraper that rejects quoted folder names but accepts unquoted names
    When selecting a folder and also selecting a nonexistent folder
    Then the retry succeeds for the valid folder and returns False for the invalid folder

  Scenario: Gmail scraper fetch_attachments skips malformed fetch tuples and respects limit
    Given a GmailAttachmentScraper with failing, empty, malformed, and valid IMAP fetch responses
    When fetching attachments with a message limit
    Then only valid messages up to the limit are parsed and returned

  Scenario: Gmail scraper parse_raw_email handles headerless MIME and HTML-only include_body false
    Given raw MIME emails containing no headers and an HTML-only body with an attachment
    When parsing those raw emails with default and include_body false options
    Then safe default metadata is populated and body is omitted when requested

  Scenario: Gmail scraper parse_raw_email survives unknown charset declarations
    Given a raw multipart email with unknown charset names in text/plain and text/html parts
    When parsing the raw email
    Then no LookupError is raised and decoded text documents are returned

  Scenario: Gmail scraper parse_raw_email handles capitalized Attachment disposition and bad UTF-8 bytes
    Given a raw email with uppercase Attachment disposition and invalid UTF-8 text attachment bytes
    When parsing the raw email
    Then the attachment document is captured with replacement characters

  # --- MediaTranscriptExtractor ---

  Scenario: YouTube ID extraction validates short URLs and parses mobile and youtu.be variants
    Given a MediaTranscriptExtractor instance
    When extracting YouTube IDs from valid and invalid URL formats
    Then only valid 11-character IDs are returned

  Scenario: YouTube transcript extraction handles escaped captionTracks, ASR warnings, corrupt XML, and errors
    Given a MediaTranscriptExtractor with mocked YouTube HTML and caption payloads
    When extracting transcripts for invalid URL, escaped ASR tracks, corrupt XML, and fetcher errors
    Then provenance metadata, fidelity warnings, and fallback messages are returned strictly

  Scenario: Podcast RSS extraction handles corrupt XML, failing transcript links, and inline transcripts
    Given a MediaTranscriptExtractor with RSS feeds containing corrupt XML, inline transcripts, and broken transcript links
    When extracting podcast RSS transcripts
    Then inline transcripts parse cleanly and failed links fall back to show notes with warnings

  Scenario: Caption payload parser tolerates corrupt JSON, invalid cue timestamps, and non-dict segments
    Given a MediaTranscriptExtractor instance
    When parsing corrupt JSON, invalid VTT/SRT timestamps, and malformed segment lists
    Then empty or clean transcript text is returned without raising exceptions

  Scenario: ItemSelectionFilter date_after parser handles valid formats and rejects malformed values
    Given ItemSelectionFilter instances with blank, ISO, YYYY-MM-DD, and invalid date_after values
    When parsing date_after on each filter
    Then valid dates parse cleanly and invalid formats raise ValueError

  Scenario: Media filter_items tolerates malformed pub_date strings including T-containing and invalid calendar dates
    Given a MediaTranscriptExtractor with episodes having invalid pub_date values
    When filtering items by date_after
    Then no ValueError is raised and items with unparseable dates are preserved

  Scenario: Media filter_items with title_pattern tolerates None or missing titles
    Given a MediaTranscriptExtractor with episodes having None, missing, and matching titles
    When filtering items by title_pattern
    Then no TypeError is raised and only matching items are returned

  Scenario: Interactive selection parsing handles out-of-range inputs, EOFError, and empty selections
    Given a MediaTranscriptExtractor item list for interactive selection
    When running parse_selection_indices and prompt_item_selection with malformed input and EOFError
    Then valid indices are selected and errors or empty choices fall back safely to all items

  Scenario: Vimeo caption and showcase extractors handle missing keys and default placeholders
    Given a MediaTranscriptExtractor instance
    When extracting Vimeo captions and showcases with missing keys and default maps
    Then clear unavailable messages and showcase placeholders are returned

  # --- ASTSecurityService ---

  Scenario: ASTSecurityService handles blank code and syntax errors cleanly
    Given an ASTSecurityService instance
    When analyzing blank code and syntactically invalid Python code
    Then blank code yields zero findings and invalid syntax yields a SYNTAX_ERROR finding

  Scenario: ASTSecurityService respects blanket and rule-specific nosec suppressions
    Given an ASTSecurityService instance
    When analyzing code with blanket, S-prefixed, B-prefixed, and non-matching nosec comments
    Then only matching findings are suppressed

  Scenario: ASTSecurityService detects security findings and ignores safe or incomplete call shapes
    Given an ASTSecurityService instance
    When analyzing vulnerable calls alongside incomplete chmod and non-truthy subprocess calls
    Then only true security findings are reported

  Scenario: ASTSecurityService handles nonexistent file paths safely
    Given an ASTSecurityService instance
    When calling analyze_file and auto_fix_file on a missing file path
    Then empty reports are returned without raising FileNotFoundError

  Scenario: ASTSecurityService run_remediation handles long code strings and null bytes safely
    Given an ASTSecurityService instance
    When calling run_remediation with a code string longer than 255 characters and a string containing null bytes
    Then no OSError or ValueError escapes and findings are returned accurately

  Scenario: ASTSecurityService run_remediation supports directory and dict targets with auto_fix
    Given an ASTSecurityService instance with a temporary directory and an in-memory code dict
    When running remediation in analyze and auto_fix modes
    Then remediable findings are detected and repaired across both target types

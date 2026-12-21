@cap40 @edge_fault_matrix
Feature: Cap 40 Edge and Fault Matrix
  As a NotebookBridge maintainer
  I want targeted fault-injection and edge-case coverage across parsers, local folder scanning, browser runtime resolution, and cloud placeholder detection
  So that missing paths, malformed inputs, filesystem hazards, corrupt OS metadata, and cloud-hydration failures are handled strictly and predictably

  @td007 @parsers
  Scenario: Missing string paths raise FileNotFoundError across text and binary parsers
    Given missing file paths for txt, md, pdf, docx, pptx, and xlsx formats
    When each parser and format-hinted parse_document receives its missing path
    Then every call raises FileNotFoundError

  @td008 @parsers
  Scenario: Markdown table formatting escapes pipes and normalizes CRLF and LF newlines
    Given table rows with pipes, LF and CRLF newlines, empty cells, and ragged widths
    When _format_markdown_table formats the edge-case rows
    Then pipes are escaped, no CR remains, and column counts match the widest row

  @parsers @malformed
  Scenario: Malformed, empty, and truncated binary inputs raise expected parser errors
    Given zero-byte, random-byte, and truncated magic-header payloads
    When DocxParser, PptxParser, XlsxParser, and PDFParser parse each payload
    Then malformed payloads raise DocumentCorruptedError and OLE2 DOCX raises LegacyDocumentFormatError

  @td024 @universal_app
  Scenario: Recursive folder scan respects max_depth and returns sorted relative paths
    Given a nested directory tree spanning three levels with text files at each depth
    When the app collects local files with max_depth values 0, 1, 2, and 3
    Then each scan returns only the files within that depth in sorted relative order

  @td024 @universal_app
  Scenario: Folder scan guards against symlink cycles and skips symlinks
    Given a directory with a real file, a file symlink, and a cyclic directory symlink
    When the app collects local files recursively with max_depth 5
    Then the scan terminates without looping and returns only the real file

  @td024 @universal_app
  Scenario: Folder scan skips unreadable directories without aborting remaining scan
    Given a root directory with an unreadable subdirectory and a readable subdirectory
    When the app collects local files recursively with max_depth 2
    Then the scan skips the unreadable subdirectory and returns readable files

  @td024 @universal_app
  Scenario: Mixed local scan isolates legacy doc and placeholders with low-yield PDF warnings
    Given a folder with valid text, legacy doc, placeholder, and low-yield PDF files
    When the app loads candidate sources from the folder
    Then legacy doc and placeholder are skipped while text and low-yield PDF load

  @browser_runtime
  Scenario: Default browser detection handles corrupt Windows UserChoice ProgIds
    Given unexpected, corrupt, and valid UserChoice ProgIds and bad preferences
    When detect_os_default_browser resolves the channel ordering
    Then MSEdgeHTM selects msedge first and unknown or corrupt values pick chrome first

  @browser_runtime
  Scenario: BrowserRuntimeResolver falls back across channels and cached Chromium
    Given win32 and linux hosts with varying Edge, Chrome, and cached Chromium states
    When detect_available_runtime probes each host configuration
    Then win32 prefers msedge then chrome then cache and linux prefers chrome first

  @browser_runtime
  Scenario: Launch persistent context raises when missing and falls back to cache
    Given resolvers with missing runtime, failing channel with cache, and no cache
    When launch_persistent_context is invoked on each resolver
    Then missing raises BrowserRuntimeMissingError, cache retries, and uncached re-raises

  @browser_runtime
  Scenario: Browser runtime install raises on failure and ignores MEIPASS path
    Given PLAYWRIGHT_BROWSERS_PATH inside sys._MEIPASS and a failing command runner
    When resolve_browsers_dir and install_playwright_chromium are called
    Then MEIPASS is ignored and non-zero install raises BrowserRuntimeMissingError

  @cloud_placeholders
  Scenario: Placeholder detection covers Win32 flags, BSD flag, suffix, and errors
    Given suffix, Win32, BSD, stat OSError, missing, and regular file paths
    When is_cloud_only_placeholder inspects each path
    Then only suffix and cloud-flagged paths return True

  @cloud_placeholders
  Scenario: Hydration prechecks handle cancel, deadline, missing, regular, and suffix
    Given cancel, expired deadline, missing, regular, and suffix placeholder inputs
    When hydrate_cloud_placeholder_result runs on each input
    Then each returns the expected HydrationResult status and boolean value

  @cloud_placeholders
  Scenario: Hydration read and verification handle timeout, OSError, and incomplete files
    Given cloud paths simulating timeout, OSError, empty, cancel, and success paths
    When hydrate_cloud_placeholder_result runs with raise_on_error False and True
    Then every failure and success path yields the expected status or OSError

  @cloud_placeholders
  Scenario: Local folder and path scanning filter extensions and skip stat errors
    Given a missing folder, nested files, placeholder, hydration mock, and stat error
    When scan_local_folder and scan_local_paths run with recursive and extension options
    Then missing returns empty, placeholders are handled, and stat errors are skipped

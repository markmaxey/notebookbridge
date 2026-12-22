Feature: Windows and Encoding Edge Cases (Iteration 5 WS-3)
  Cross-platform verification of CRLF/LF/mixed line endings, UTF-8 BOM,
  Unicode/emoji/spaces in filenames, mocked strict cp1252 stdio streams,
  Windows drive-letter/UNC paths, key normalization, and PII path scrubbing.

  Scenario: JsonStateRepository loads UTF-8 BOM state file without error
    Given a JsonStateRepository state file encoded with UTF-8 BOM and CRLF line endings
    When loading the state with JsonStateRepository
    Then the loaded state should contain the expected BOM entry

  Scenario: AtomicJsonStateRepository loads UTF-8 BOM state file without error
    Given an AtomicJsonStateRepository state file encoded with UTF-8 BOM and mixed line endings
    When loading the state with AtomicJsonStateRepository
    Then the loaded state should contain the expected BOM entry

  Scenario: SessionRecoveryEngine loads UTF-8 BOM checkpoint without purging it
    Given a SessionRecoveryEngine checkpoint file encoded with UTF-8 BOM and CRLF line endings
    When loading the checkpoint with SessionRecoveryEngine
    Then the checkpoint should be loaded intact and remain on disk

  Scenario: DiagnosticExporter strips UTF-8 BOM when reading log file
    Given a diagnostic log file encoded with UTF-8 BOM and CRLF line endings
    When exporting a diagnostic bundle from the log file
    Then errors.log inside the bundle should not start with a UTF-8 BOM

  Scenario: JsonStateRepository normalizes Windows backslash keys on load and save
    Given a JsonStateRepository state file with a Windows backslash source ID key
    When loading the state with JsonStateRepository
    Then checking is_synced with the forward-slash equivalent should return True

  Scenario: AtomicJsonStateRepository handles Unicode, emoji, and space keys in round-trip
    Given an AtomicJsonStateRepository with Unicode, CJK, emoji, and space path keys
    When saving and reloading the state with AtomicJsonStateRepository
    Then all Unicode state entries should round-trip identically

  Scenario: ConsolidationService uncompact handles CRLF bundle framing without error
    Given a lossless bundle whose framing newlines were converted to CRLF
    When uncompacting the CRLF-framed bundle
    Then the original document content should be restored verbatim

  Scenario: ConsolidationService lossless split preserves CRLF and mixed line endings verbatim
    Given a document containing CRLF, LF, and mixed line endings exceeding the word cap
    When consolidating losslessly and uncompacting the resulting bundles
    Then the restored document content should match the original byte-for-byte

  Scenario: ConsolidationService handles Unicode, CJK, accented, emoji, and space titles
    Given documents with Unicode, CJK, accented, emoji, and space titles and bodies
    When consolidating losslessly and uncompacting the bundles
    Then all Unicode titles, ids, and bodies should round-trip cleanly

  Scenario: Cloud placeholder scanner handles Unicode, CJK, emoji, and spaces in paths
    Given a folder containing Unicode, CJK, accented, emoji, and space filenames and a placeholder
    When scanning the folder with scan_local_folder
    Then regular Unicode files should be candidates and the placeholder should be skipped

  Scenario: Metadata extraction parses Windows drive-letter and UNC path strings accurately
    Given Windows drive-letter, forward-slash drive, and UNC path strings
    When extracting metadata for each path string
    Then each metadata object should have the expected basename, posix path, and suffix

  Scenario: Metadata extraction handles Unicode, accented, emoji, and space filenames
    Given a local file with Unicode, CJK, accented, emoji, and spaces in its path
    When extracting metadata for the local file
    Then the metadata should preserve the exact Unicode filename and non-zero size

  Scenario: Owned modules emit no UnicodeEncodeError under strict cp1252 stdout and stderr
    Given stdout and stderr are mocked with strict cp1252 encoding
    When exercising packaging, diagnostics, metadata, json state, checkpoint, and consolidation with Unicode data
    Then no UnicodeEncodeError should be raised

  Scenario: Diagnostics sanitize_pii scrubs Windows backslash and forward-slash user paths
    Given raw diagnostics text containing backslash and forward-slash Windows user paths
    When sanitizing the diagnostics text
    Then neither Windows user path should remain in the sanitized output

  Scenario: Diagnostics sanitize_pii scrubs Windows user paths matching getpass username
    Given raw diagnostics text containing a forward-slash Windows path with the current username
    When sanitizing the diagnostics text
    Then the sanitized output should replace the full Windows path with "[REDACTED_PATH]"

  Scenario: Diagnostics sanitize_pii scrubs Windows user paths with Unicode accented usernames
    Given raw diagnostics text containing a Windows path with an accented username
    When sanitizing the diagnostics text
    Then the accented Windows user path should not remain in the sanitized output

  Scenario: Packaging spec generation handles Unicode directory names with spaces
    Given a target spec path inside a Unicode directory containing spaces
    When generating the PyInstaller spec file
    Then the spec file should be written cleanly as valid UTF-8 text

  Scenario: CheckpointService skips already-synced Windows backslash vs forward-slash paths
    Given a JsonStateRepository state file containing a Windows backslash source ID
    When CheckpointService processes the same document with a forward-slash source ID
    Then CheckpointService should skip the document without re-syncing it

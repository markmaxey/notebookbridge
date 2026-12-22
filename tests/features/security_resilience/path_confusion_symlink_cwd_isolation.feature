Feature: WS-D String-vs-Path Confusion, Binary Corruption, Symlink Escape & CWD Isolation

  Scenario: Missing POSIX, Windows, UNC, and relative path strings raise FileNotFoundError in TextParser
    Given a TextParser instance
    When TextParser parses missing POSIX, Windows, UNC, UNC-with-space, and relative path strings
    Then every missing path-like string raises FileNotFoundError

  Scenario: Missing path-like strings raise FileNotFoundError in PDFParser and CompositeDocumentParser
    Given PDFParser and CompositeDocumentParser instances
    When binary parsers parse missing POSIX, Windows, UNC, and relative path strings
    Then every missing binary path string raises FileNotFoundError

  Scenario: Overlong path strings exceeding MAX_PATH and PATH_MAX do not leak OSError in parsers
    Given a TextParser and PDFParser instance
    When parsers receive a 265-char filename and a 4100-char string
    Then the 265-char filename raises FileNotFoundError and the 4100-char string avoids OSError

  Scenario: Embedded null byte, trailing spaces, trailing dot, and blank strings are handled safely in parsers
    Given a TextParser instance
    When TextParser parses null-byte, trailing-space, trailing-dot, empty, and whitespace-only strings
    Then no unhandled ValueError or OSError escapes the parser

  Scenario: ASTSecurityService handles blank, null-byte, missing, and overlong paths without crashing or scanning CWD
    Given an ASTSecurityService instance
    When analyze_file, auto_fix_file, and run_remediation receive blank, whitespace, null-byte, missing, and overlong paths
    Then each call returns an empty ASTSecurityReport without scanning the current directory

  Scenario: Binary corruption matrix raises typed ParserError across docx, pptx, xlsx, and pdf parsers
    Given in-memory corrupted payloads for empty, truncated magic, OLE2, bad PDF xref, and malformed ZIP XML
    When each payload is parsed by DocxParser, PptxParser, XlsxParser, and PDFParser
    Then every combination raises DocumentCorruptedError or LegacyDocumentFormatError

  Scenario: ASTSecurityService ignores broken symlinks, directory cycles, and workspace-escaping symlinks
    Given a workspace directory with a clean file, a broken symlink, a directory symlink cycle, and a symlink escaping outside the workspace
    When ASTSecurityService runs remediation in read-only and auto-fix modes on the workspace
    Then the run terminates cleanly without findings from outside the workspace and leaves the external file untouched

  Scenario: Parsers reject broken symlinks with FileNotFoundError instead of crashing
    Given a broken symlink inside a temporary workspace
    When TextParser and CompositeDocumentParser parse the broken symlink path string
    Then each parser raises FileNotFoundError

  Scenario: NotebookSyncCoordinator delete and remove operations do not create directories in sentinel CWD
    Given a NotebookSyncCoordinator wired to an isolated workspace directory inside a sentinel CWD
    When delete_local_sources and reconcile_pending_deletes run from the sentinel CWD
    Then no unexpected directories are created inside the sentinel CWD

  Scenario: NotebookSyncCoordinator execute_compaction defaults archive output to CWD archives when archive_dir is omitted
    Given a NotebookSyncCoordinator wired to an isolated workspace inside a sentinel CWD
    When execute_compaction runs without an explicit archive_dir
    Then an archives directory is created inside the sentinel CWD documenting the default behavior

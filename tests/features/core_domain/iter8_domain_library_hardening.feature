Feature: Iteration 8 domain model and source library hardening
  As a NotebookBridge maintainer
  I want ContentHash normalization, YAML frontmatter parsing, and library path handling to reject edge-case corruption and traversal
  So that document hashing, indexing, and CAS storage stay deterministic and safe

  Scenario: Logical content hash strips leading UTF-8 BOM and normalizes Unicode line separators
    Given text variants differing only by leading UTF-8 BOM and U+2028 or U+2029 line separators
    When ContentHash.from_logical_payload hashes each variant
    Then all variants produce the identical logical SHA-256 hash

  Scenario: Notebook slug sanitizes control characters and resolve_notebook_dir rejects null bytes
    Given notebook names containing null bytes and ASCII control characters
    When sanitize_notebook_slug and resolve_notebook_dir process those names
    Then sanitize_notebook_slug removes control characters and resolve_notebook_dir raises ValidationError for null bytes

  Scenario: Frontmatter splitter preserves quoted and indented block scalars containing delimiter lines
    Given markdown documents with YAML double-quoted, single-quoted, and indented block scalars containing "---" or "..." lines
    When SourceLibraryService.split_frontmatter parses each scalar document
    Then the full frontmatter dictionary is preserved and only the markdown body follows

  Scenario: Frontmatter splitter handles BOM-prefixed, empty, non-dict, and malformed blocks safely
    Given markdown documents with BOM-prefixed frontmatter, empty frontmatter, list YAML, and invalid YAML
    When SourceLibraryService.split_frontmatter parses each document
    Then BOM-prefixed frontmatter is parsed and empty, list, or invalid blocks return an empty dict with clean body text

  Scenario: write_source rejects unsafe metadata filenames with traversal, separators, null bytes, or forbidden characters
    Given a temporary workspace and documents with unsafe metadata filenames
    When SourceLibraryService.write_source attempts to save each document
    Then every unsafe filename raises ValidationError and writes nothing outside the workspace

  Scenario: index_workspace and list_library_folders reject a regular file passed as workspace directory
    Given a regular file path and a non-existent directory path
    When index_workspace and list_library_folders are called on each path
    Then the regular file path raises ValidationError and the non-existent path returns an empty list

  Scenario: resolve_blob_document rejects traversal hashes and _extract_int rejects booleans and non-ASCII digits
    Given a workspace containing a file outside the blobs directory and non-integer scalar inputs
    When resolve_blob_document and _extract_int are called with those inputs
    Then resolve_blob_document returns None and _extract_int returns 0

  Scenario: YAML null metadata fields never coerce to the literal string None during parse or rewrite
    Given a markdown file with explicit YAML null values for title, author, origin_provider, and origin_uri
    When SourceLibraryService indexes and rewrites the source document
    Then title falls back to stem or source_id and optional string fields remain empty strings

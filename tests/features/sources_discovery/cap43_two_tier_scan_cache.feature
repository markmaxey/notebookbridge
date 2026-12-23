@planned
Feature: Persisted Two-Tier Scan Cache for Source Library
  As a NotebookBridge user scanning large or messy workspaces
  I want SourceLibraryService to persist a two-tier scan cache keyed by normalized path
  So that restarts skip re-hashing unchanged files while remaining resilient and accurate

  Scenario: Reuse persisted scan cache entry when mtime_ns and size are unchanged
    Given a workspace containing deterministic Markdown and metadata fixtures from the messy corpus
    And an initial workspace scan has persisted scan_cache.json with schema_version, mtime_ns, size, sha256, and metadata
    When a new SourceLibraryService instance scans the workspace with force_rescan disabled
    Then unchanged files return cached metadata and sha256 without recomputing file hashes
    And each reused entry reports a cache hit status

  Scenario: Recompute SHA-256 and metadata when force_rescan bypasses same-timestamp overwrite
    Given a workspace file whose initial scan is stored in scan_cache.json
    And the file bytes are overwritten while preserving the exact same mtime_ns and byte size
    When SourceLibraryService scans the workspace with force_rescan enabled
    Then the fast-path is bypassed and a fresh SHA-256 digest and metadata payload are computed
    And scan_cache.json is updated with the new digest

  Scenario: Degrade cleanly to fresh scan on corrupt JSON or mismatched cache schema version
    Given a workspace whose scan_cache.json contains corrupt JSON or an outdated schema_version
    When SourceLibraryService scans the workspace
    Then a warning is logged without crashing startup or raising an unhandled exception
    And a fresh scan succeeds and persists a valid scan_cache.json using the current schema_version

  Scenario: Prune deleted files and handle missing symlinks and Unicode filenames safely
    Given a workspace with a previously cached deleted file, a dangling symlink, and a Unicode filename with spaces
    When SourceLibraryService scans the workspace
    Then the deleted file key is pruned from scan_cache.json
    And the dangling symlink is skipped without error
    And the Unicode filename is indexed and cached accurately under its normalized path

  Scenario: Persist scan cache atomically across restarts without leaving partial temp files
    Given a workspace undergoing a scan that updates scan_cache.json
    When the atomic write completes or encounters a simulated write failure before replacement
    Then the cache directory contains no leftover .tmp partial files
    And a subsequent SourceLibraryService restart reads either the complete previous or complete updated scan_cache.json

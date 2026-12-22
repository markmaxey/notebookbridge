@sources_discovery
Feature: External Golden Corpus manifest, fetcher safety, and parser format invariants
  As a NotebookBridge maintainer
  I want a license-safe External Golden Corpus manifest and opt-in parser suite
  So that real-world documents validate format invariants without bloating git

  Scenario: External Golden Corpus manifest enforces schema, licensing, and safety invariants
    Given the External Golden Corpus manifest file at tests/fixtures/external_corpus/manifest.json
    When the manifest schema, licensing, and safety invariants are checked
    Then schema_version is 1 with zero_large_binaries enabled and size limits enforced
    And every entry has a unique id, valid category, license, https URL, safe relative filename, and valid sha256
    And the manifest contains at least one nominal, edge, and exceptional entry

  Scenario: Fetcher validates cached file checksums and rejects path traversal
    Given the external corpus fetcher script loaded from scripts/fetch_external_corpus.py
    When a cached file is verified with matching and tampered sha256 checksums
    And manifest entries with path traversal filenames or non-https URLs are validated
    Then the matching file passes checksum verification and the tampered file fails
    And validate_manifest rejects traversal filenames and non-https URLs

  @external_corpus
  Scenario: Cached External Golden Corpus entries satisfy format invariants without crashing
    Given the External Golden Corpus cache directory and manifest entries
    When each cached corpus entry is parsed with CompositeDocumentParser or checked for graceful handling
    Then every cached entry satisfies its declared parse error, min_chars, warning, and truncation invariants

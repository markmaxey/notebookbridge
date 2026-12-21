@planned @cap41 @feature_41_2 @sources_discovery
Feature: Shared Fault-Injection Fixture Library and GUI-CLI Parity Corpus
  As a NotebookBridge developer
  I want reusable deterministic fault fixtures and shared GUI-CLI parity inputs
  So that parsers, CLI commands, and GUI E2E tests verify identical persisted outputs offline

  Scenario: Build deterministic fault fixtures for corrupted, empty, non-UTF8, and low-yield inputs
    Given the shared fault fixture library in tests/fixtures/
    When tests request corrupted PDF, 0-byte DOCX, legacy OLE2 .doc, non-UTF8 text, scanned low-yield PDF, or OneDrive placeholder stub fixtures
    Then each fixture is generated deterministically offline without opaque oversized binaries in git
    And HTTP 429/500, expired auth, missing Edge/Chromium runtime, and read-only destination stubs are injectable cleanly

  Scenario: Verify NotebookLM-parity extraction fidelity across golden PDF, DOCX, PPTX, XLSX, podcast, and video fixtures
    Given the shared golden fidelity fixture library in tests/fixtures/fidelity/
    When parsers and media extractors process golden PDF, DOCX, PPTX, XLSX, podcast RSS, and video caption fixtures
    Then embedded tables remain valid Markdown tables with zero silent truncation
    And DOCX headers/footers/footnotes, PPTX speaker notes, XLSX comments, and podcast:transcript content are all retained
    And media transcripts preserve speaker labels and paragraph structure without collapsing into a single line
    And degraded or low-yield extractions emit explicit extraction_quality and fidelity_warnings metadata

  Scenario: Verify identical persisted state between CLI and GUI parity corpus journeys
    Given shared fixture inputs including spaces, Unicode characters, and long Windows-style paths
    When overlapping parity journeys execute via CLI and GUI
    Then persisted config.json, sync_ledger.json, full extracted content, fidelity metadata, and compacted Markdown outputs match exactly

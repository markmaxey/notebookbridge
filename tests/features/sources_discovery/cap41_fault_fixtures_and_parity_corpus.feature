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

  Scenario: Verify identical persisted state between CLI and GUI parity corpus journeys
    Given shared fixture inputs including spaces, Unicode characters, and long Windows-style paths
    When overlapping parity journeys execute via CLI and GUI
    Then persisted config.json, sync_ledger.json, and compacted Markdown outputs match exactly

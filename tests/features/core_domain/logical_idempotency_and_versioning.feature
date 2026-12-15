Feature: 30.1 Logical Idempotency, Versioned Replacement and State URL Persistence

  Scenario: Skipping re-upload when only whitespace or line endings change
    Given an already synced source document with raw content and CRLF line endings
    When the same document is re-ingested with LF line endings and extra spaces outside code fences
    Then DeduplicationService classifies the document as UNCHANGED via logical_hash

  Scenario: Preserving semantic differences inside fenced code blocks and case changes
    Given an already synced Markdown document containing a fenced Python code block
    When the indentation inside the fenced code block or text casing changes
    Then DeduplicationService produces a distinct logical_hash and classifies the document as MODIFIED

  Scenario: Replacing an older versioned document locally and remotely when a newer version arrives
    Given a synced non-periodic document "Architecture_Spec_v1.md" with a remote NotebookLM ID
    When "Architecture_Spec_v2.md" is ingested
    Then DeduplicationService marks it as VERSION_UPGRADE replacing "Architecture_Spec_v1.md" locally and queuing remote deletion after upload

  Scenario: Preserving annual, quarterly, monthly, weekly, and daily reports without cross-period version replacement
    Given synced periodic reports "Q1_2026_Earnings.pdf", "Annual_Report_FY2025.pdf", "Monthly_Summary_2026-01.pdf", "Weekly_Status_W02_2026.md", and "Daily_Brief_2026-01-15.md"
    When "Q2_2026_Earnings.pdf", "Annual_Report_FY2026.pdf", "Monthly_Summary_2026-02.pdf", "Weekly_Status_W03_2026.md", and "Daily_Brief_2026-01-16.md" are ingested
    Then all periodic reports remain preserved independently without version replacement

  Scenario: Persisting StateEntry url and backfilling logical_hash across state.json round-trips
    Given a legacy state.json entry missing logical_hash and a new StateEntry with a source URL
    When AtomicJsonStateRepository loads and re-saves state.json
    Then StateEntry.url survives round-trip persistence and legacy entries backfill logical_hash cleanly

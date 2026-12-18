Feature: 36.3 Pre-Update Metadata Audit Gate
  As a NotebookBridge operator
  I want every candidate document and ledger entry audited before any destination update
  So that stale hashes or missing metadata are surfaced and never silently corrupt targets

  Scenario: Pre-update audit detects stale hashes or target mismatches and offers interactive repair
    Given candidate SourceDocuments where one document has a stale content_hash and missing metadata
    When MetadataAuditService runs prior to updating a destination target
    Then MetadataAuditReport surfaces exact field discrepancies, severity, and auto-fixable counts
    And blocking errors disable "Sync Anyway" until the user confirms "Fix & Continue" or cancels
    And apply_audit_fixes updates repairable document metadata and sync_ledger.json only after confirmation

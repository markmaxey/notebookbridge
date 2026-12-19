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

  Scenario: CLI consolidate and merge reject blocking metadata audit errors
    Given CLI input documents containing unfixable or unrepaired blocking metadata audit errors
    When notebookbridge consolidate or merge runs with and without --auto-fix-metadata
    Then unfixable or unrepaired blocking errors fail with an error message and exit code 1 while auto-fixed valid documents succeed

Feature: 37.3 Bidirectional Target Pull
  As a NotebookBridge user
  I want to pull collections from NotebookLM, Obsidian, AnythingLLM, and Local RAG into my local Source Library
  So that my local library stays synchronized with external edits and existing notebooks

  Scenario: Pull NotebookLM notebook into Source Library with automatic bundle uncompaction
    Given a remote Google NotebookLM notebook containing both framed NotebookBridge bundles and unframed user sources
    When TargetPullService previews and executes a pull into the local Source Library
    Then framed bundles are uncompacted into individual SourceDocuments with original provenance
    And extractable unframed remote sources are imported as individual SourceDocuments while unextractable media emit warnings
    And sync_ledger.json records sync_direction "pull" without duplicating identical content hashes

  Scenario: Pull Obsidian vault, AnythingLLM workspace, or Local RAG collection non-destructively
    Given external sources in Obsidian, AnythingLLM, or Local RAG and an active local Source Library with sync_ledger.json
    When TargetPullService runs 3-way conflict detection across remote_hash, ledger_hash, and local_hash
    Then clean remote updates fast-forward locally, unpushed local edits are flagged as "local_ahead", and concurrent edits prompt Keep Both, Overwrite Local, or Skip
    And accepted pulled documents pass MetadataAuditService and save into the chosen Library Folder

  Scenario: Round-trip pull and re-push NotebookLM sources created both with and without NotebookBridge
    Given a remote NotebookLM notebook containing one framed NotebookBridge bundle and one unframed user-uploaded source with remote title, kind, and source_url
    When TargetPullService pulls both sources into the local Source Library, passes MetadataAuditService, re-compacts and pushes back to NotebookLM, and pulls again
    Then the NotebookBridge-created source retains its exact original source_id, provenance, and content across the full round-trip
    And the unframed NotebookLM source synthesizes valid internal ContextMetadata and YAML frontmatter from NotebookLM metadata and survives re-compaction and re-pull without duplication or audit failures

  Scenario: CLI pull handles httpx network errors cleanly with exit code 1
    Given an AnythingLLM workspace pull whose HTTP transport raises an httpx.HTTPError
    When notebookbridge pull runs against that AnythingLLM endpoint
    Then CLI pull prints an error message to stderr and returns exit code 1 without crashing

  Scenario: Second same-day KEEP_BOTH pull produces distinct source_id and ledger entry
    Given a source that has already completed one same-day KEEP_BOTH concurrent-conflict pull
    When a second same-day KEEP_BOTH concurrent-conflict pull occurs for the same source
    Then the second pulled copy receives a distinct filename and source_id in sync_ledger.json without overwriting the first pulled entry

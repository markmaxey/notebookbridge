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

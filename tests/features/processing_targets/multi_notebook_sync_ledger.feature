Feature: Multi-Notebook Compaction and Sync Mapping Ledger
  As a user synchronizing sources to multiple notebooks
  I want local disk sources kept uncompacted while generating target-specific compaction bundles
  So that independent Google NotebookLM notebooks receive optimized bundles tracked in an atomic bipartite ledger

  Scenario: Keep local disk sources uncompacted while packing bundles per NotebookLM target on sync
    Given uncompacted local sources in the workspace with content-addressed blobs and metadata sidecars
    When the user initiates synchronization to a Google NotebookLM notebook target
    Then local disk files remain uncompacted with full YAML frontmatter
    And target-specific composite bundles are dynamically packed respecting notebook slot limits and word count caps

  Scenario: Update multiple NotebookLM notebooks from one subset and record bipartite ledger mappings
    Given a selected subset of local sources and multiple destination NotebookLM notebooks
    When export executes across the selected notebook targets
    Then each target receives independently packed bundles and ledger entries commit per target
    And sync_ledger.json records bipartite source-to-bundle and notebook mappings with ledger_audit.jsonl transactions

  Scenario: Exporting colliding document titles to cloud backup preserves every document without overwriting
    Given documents whose titles sanitize to the same cloud backup filename
    When NotebookSyncCoordinator exports those documents to a cloud backup directory
    Then every document is written to a distinct Markdown file without overwriting earlier documents

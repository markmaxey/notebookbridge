Feature: Cross-module integration, partial-failure rollback, idempotency, and restart recovery

  Scenario: PipelineCoordinator run_ingestion persists state.json and reloads cleanly after restart
    Given a fresh workspace and fake target provider for PipelineCoordinator
    When run_ingestion executes for two source documents
    Then state.json exists, the session checkpoint is purged, and a restarted GuiWorkspaceState loads the persisted bundle entries

  Scenario: Repeated PipelineCoordinator run_ingestion runs are idempotent on persisted state
    Given a fresh workspace and fake target provider for PipelineCoordinator
    When run_ingestion executes twice for the same source documents
    Then persisted state.json contains no duplicate bundle entries

  Scenario: PipelineCoordinator run_ingestion does not leave partial state in memory or on disk when upload fails mid-batch
    Given a fresh workspace with max_words set to force multiple bundles and a provider that fails on the second upload
    When run_ingestion attempts to upload the multi-bundle batch
    Then run_ingestion raises a RuntimeError, state.json is not persisted, the checkpoint remains on disk, and in-memory ingestion_state has no partial entries

  Scenario: NotebookSyncCoordinator execute_export persists library blobs and ledger across restart
    Given a fresh sync coordinator workspace with two source documents and a fake target provider
    When execute_export commits the sources to the target notebook
    Then a restarted NotebookSyncCoordinator sees the committed ledger entries, bundle manifest, and linked notebook

  Scenario: Repeated NotebookSyncCoordinator execute_export runs are idempotent on the ledger
    Given a fresh sync coordinator workspace with two source documents and a fake target provider
    When execute_export runs twice for the same sources and target notebook
    Then sync_ledger.json contains no duplicate entries or bundle manifests

  Scenario: Multi-target execute_export isolates partial target failure and skips committing the failed target
    Given a fresh sync coordinator workspace with a succeeding target and a failing target
    When execute_export runs across both targets
    Then only the succeeding target is committed to the ledger and the failing target is reported in failed_targets

  Scenario: Two-phase remove_sources_from_notebook failure leaves pending_delete and recovers on restart
    Given a composite bundle exported with two local sibling sources
    When remove_sources_from_notebook fails during remote phase 2 delete_source
    Then the obsolete bundle stays marked pending_delete and a restarted coordinator reconciles and clears it

  Scenario: Corrupt state.json and sync_ledger.json fail closed with StateError without clobbering files
    Given a workspace with malformed JSON in both state.json and sync_ledger.json
    When GuiWorkspaceState sync_state_dir and SyncLedgerService load_ledger are called
    Then both raise StateError and leave the original corrupt files intact

  Scenario: NotebookSyncCoordinator execute_merge deduplicates across notebooks and dry_run leaves remote untouched
    Given two notebooks sharing a duplicate paragraph and a fake target provider
    When execute_merge runs first as dry_run and then live
    Then dry_run performs no remote mutations while live merge uploads deduplicated bundles

  Scenario: delete_local_sources with remove_remote prunes linked remote sources and ledger entries
    Given a local markdown source file exported through NotebookSyncCoordinator
    When delete_local_sources executes with remove_remote enabled
    Then the local file is removed, the remote source is deleted, and a restarted coordinator reports no linked notebooks

  Scenario: GuiWorkspaceState persists state and watchlist entries across restart and deduplicates candidates
    Given a fresh GuiWorkspaceState directory
    When state entries, watchlist entries, and duplicate candidate items are recorded
    Then a fresh GuiWorkspaceState reloading the directory recovers identical entries and removing a watchlist entry deletes it from disk

  Scenario: MultiNotebookConsolidationEngine rejects destination name collision without overwrite
    Given a source notebook named Research and a fake target provider
    When consolidate_multi_notebooks targets the existing notebook name without allow_overwrite
    Then ConsolidationError is raised and no remote notebook or document is created

Feature: 36.1 Target-Agnostic Source Library and Generalized Sync Ledger
  As a NotebookBridge user
  I want sources saved directly into my chosen Library Folder with full origin and multi-target tracking
  So that switching destinations never duplicates or hides my local source library

  Scenario: Persist sources into user Library Folder without per-notebook disk folders
    Given a clean Source Library workspace directory
    When a user saves extracted documents with an optional Library Folder "research/ai" or blank root
    Then SourceLibraryService writes the Markdown files directly under the chosen Library Folder
    And no "notebooks/<slug>" directory is created on disk
    And invalid folder characters raise ValidationError with a plain-English path message

  Scenario: Track origin provenance and multi-target usage across NotebookLM, Obsidian, AnythingLLM, and Local RAG
    Given a SourceDocument ingested with origin_provider "gdrive" and origin_uri "https://drive.google.com/file/d/123"
    When the source is synced to Google NotebookLM, Obsidian, AnythingLLM, and Local RAG
    Then SyncLedgerService persists schema_version 2 entries in sync_ledger.json
    And get_linked_targets returns all four active target destinations with origin provenance and sync_direction

  Scenario: Migrate legacy per-notebook directories to target-agnostic folders on first run
    Given a workspace containing legacy files under "notebooks/bible-study/notes.md"
    When SourceLibraryService runs migrate_legacy_notebook_dirs with SyncLedgerService
    Then the Markdown source is moved safely under "imported/bible-study/" without duplicating identical hashes
    And sync_ledger.json records the migrated target linkage and returns the migrated file count

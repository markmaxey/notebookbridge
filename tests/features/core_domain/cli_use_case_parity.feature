Feature: 32.4 CLI Use-Case Parity across Setup, Recommend, Merge, Backup, and Chained Consolidate
  As a NotebookBridge CLI and automation user
  I want standalone CLI verbs and chained consolidate destination flags matching every GUI use case
  So that headless pipelines and terminal scripts have full functional parity with the desktop app

  Scenario: Initialize, inspect, reset, and configure zero-PII setup via notebookbridge setup
    Given the notebookbridge CLI entrypoint
    When the user runs "notebookbridge setup" with "--zero-pii", "--show", "--workspace-dir", "--default-target", or "--reset"
    Then config.json is initialized, displayed safely, updated with validated writable directories, or non-destructively reset while preserving state.json

  Scenario: Chain consolidate destination flags and run recommend, merge, and backup CLI commands
    Given local source documents, browser bookmarks, and existing notebook directories
    When the user runs "notebookbridge consolidate" with "--bookmarks", "--to-disk", "--to-obsidian", and "--backup-dir", or runs "recommend", "merge", and "backup"
    Then every command enforces per-notebook isolation under notebooks/<notebook_slug>/, executes the requested pipeline targets, and exits non-zero on missing inputs

  Scenario: Safely handle malformed config, traversal payloads, and non-ASCII inputs
    Given malformed config.json, non-UTF-8 --source-file, traversal notebook name, or non-ASCII recommend titles
    When the user invokes affected CLI commands
    Then the CLI exits cleanly with exit code 1, prints ASCII-safe [ERROR] to stderr, and raises zero unhandled exceptions

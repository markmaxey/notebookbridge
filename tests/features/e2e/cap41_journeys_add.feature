@cap41 @feature_41_3a @e2e @gui_e2e
Feature: Cap 41 Add & Sync Sources GUI User Journeys and Input-Preview-Output Matrix
  As a NotebookBridge desktop user
  I want full offline Playwright E2E verification of all 12 ADD journeys plus every Step 1 input, preview, audit, and Step 3 output
  So that every happy path, edge case, exception, recovery path, and persisted artifact stays regression-free

  @journey:ADD-H1
  Scenario: ADD-H1 Local folder scan, full preview, bundle build and disk sync
    Given a live Flet Add & Sync Sources session with deterministic local fixtures
    When the user scans a valid mixed local folder in Step 1 via real keyboard input
    And the user opens Source Preview and verifies full content exceeds 280 characters
    And the user builds lossless bundles, opens the Multi-Bundle Reader, and advances to Step 3
    And the user runs the Pre-Update Metadata Audit and syncs to the Source Library
    Then persisted Markdown bundles and sync_ledger.json exist on disk without browser errors

  @journey:ADD-H2
  Scenario: ADD-H2 Multi-target sync to Source Library, Obsidian Vault, and Local RAG
    Given a live Flet Add & Sync Sources session with deterministic local fixtures
    When the user stages local sources, builds bundles, and advances to Step 3
    And the user selects Source Library, Obsidian Vault, and Local RAG and executes Sync to Targets
    Then Source Library files, Obsidian Vault notes, Local RAG files, and sync_ledger.json are persisted

  @journey:ADD-H3
  Scenario: ADD-H3 Web URL crawl, Bookmarks checklist, and Discover Similar
    Given a live Flet Add & Sync Sources session with local HTTP and discovery mocks
    When the user crawls a Depth-0 local HTTP URL, loads a bookmark HTML checklist, and runs Discover Similar
    Then crawled, bookmarked, and discovered candidates are staged in Step 1 without browser errors

  @journey:ADD-H4
  Scenario: ADD-H4 Connected Apps pull, YouTube/Podcast, and IMAP import matrix
    Given a live Flet Add & Sync Sources session with adapter contract mocks
    When the user stages sources from YouTube & Podcasts, IMAP Email, and Connected Apps pull
    Then all three adapter source types appear in the staged candidate list without browser errors

  @journey:ADD-E1
  Scenario: ADD-E1 Empty directory scan shows empty guidance and blocks Next
    Given a live Flet Add & Sync Sources session with an empty local directory
    When the user scans the empty directory in Step 1
    Then zero candidates are staged and advancing to Step 2 remains disabled with empty guidance

  @journey:ADD-E2
  Scenario: ADD-E2 Large candidate volume, spaces, Unicode, and long Windows-style paths
    Given a live Flet Add & Sync Sources session with Unicode long paths and 1000+ staged candidates
    When the user filters the candidate list and preserves search focus across updates
    Then the Unicode long-path document builds a deterministic bundle and filter focus persists

  @journey:ADD-E3
  Scenario: ADD-E3 Upstream change invalidates Step 2 bundles and resets ProgressBar
    Given a live Flet Add & Sync Sources session with verified Step 2 bundles
    When the user returns to Step 1 and modifies an upstream staged candidate selection
    Then Step 2 bundles are invalidated, Next to Step 3 is disabled, and ProgressBar resets to hidden 0.0

  @journey:ADD-X1
  Scenario: ADD-X1 Non-UTF8 text, 0-byte DOCX, and malformed URL validation
    Given a live Flet Add & Sync Sources session with fault fixtures for non-UTF8 text and 0-byte DOCX
    When the user scans the fault folder and submits an empty or malformed Web URL
    Then invalid inputs surface plain-English validation feedback without crashing the session

  @journey:ADD-X2
  Scenario: ADD-X2 HTTP 429/500 crawl failure and mid-crawl Cancel cleanup
    Given a live Flet Add & Sync Sources session with a local HTTP 429/500 fault server
    When the user triggers a Web URL crawl that fails and exercises Cancel cleanup
    Then no partial sync_ledger.json is written, ProgressBar resets to hidden 0.0, and errors display cleanly

  @journey:ADD-X3
  Scenario: ADD-X3 Read-only destination directory and partial multi-target failure
    Given a live Flet Add & Sync Sources session with a failing multi-target export configuration
    When the user executes Sync to Targets with an unconfigured Obsidian path and failing target
    Then the UI surfaces a partial export warning banner instead of reporting green success

  @journey:ADD-R1 @issue:16
  Scenario: ADD-R1 Legacy OLE2 .doc routing and OneDrive placeholder hydration
    Given a live Flet Add & Sync Sources session with a legacy OLE2 .doc and a OneDrive placeholder stub
    When the user scans the folder and expands the skipped files card to trigger Retry OneDrive downloads
    Then the .doc file does not crash the app and the OneDrive placeholder triggers off-thread retry

  @issue:16
  Scenario: Legacy OLE2 .doc-only folder hides Retry OneDrive downloads and shows .doc skip reason
    Given a live Flet Add & Sync Sources session with only a legacy OLE2 .doc and a valid Markdown file
    When the user scans the .doc-only folder and expands the skipped files card
    Then the .doc skip reason is visible and Retry OneDrive downloads is absent

  @journey:ADD-R2 @issue:18
  Scenario: ADD-R2 Full extracted Source Preview (>280 chars) and low-yield PDF raw toggle
    Given a live Flet Add & Sync Sources session with a multi-paragraph PDF (>280 chars) and a low-yield PDF
    When the user opens Source Preview in Step 1 and toggles Upload original PDF directly
    Then Source Preview renders full content beyond 280 characters and sets raw_pdf_passthrough true

  Scenario Outline: Input to Preview and Audit matrix across all 8 Step 1 source inputs
    Given a live Flet Add & Sync Sources session configured for input "<input_key>"
    When the user activates Step 1 chip "<chip_label>" and ingests via "<input_key>"
    And the user opens Source Preview, builds Step 2 bundles, opens Multi-Bundle Reader, and runs Step 3 Metadata Audit
    Then the preview content, metadata contract, bundle reader, and metadata audit succeed for "<input_key>"

    Examples:
      | input_key          | chip_label                                        |
      | local_files        | Local Files & Folders                             |
      | web_url            | URL                                               |
      | browser_bookmarks  | Browser Bookmarks                                 |
      | cloud_drives       | Cloud Drives                                      |
      | youtube_podcasts   | YouTube & Podcasts                                |
      | imap_email         | IMAP Email                                        |
      | discover_similar   | Discover Similar                                  |
      | connected_apps     | Import from NotebookLM, Obsidian & Connected Apps |

  Scenario Outline: End-to-end export matrix across all 6 Step 3 output destinations
    Given a live Flet Add & Sync Sources session staged with verified bundles for output "<output_key>"
    When the user selects Step 3 destination "<output_label>" and clicks Sync to Targets
    Then the destination "<output_key>" persists or invokes its mocked contract cleanly with zero browser errors

    Examples:
      | output_key           | output_label         |
      | source_library       | Source Library       |
      | google_notebooklm    | Google NotebookLM    |
      | obsidian_vault       | Obsidian Vault       |
      | anythingllm          | AnythingLLM          |
      | local_rag            | Local RAG            |
      | cloud_storage_backup | Cloud Storage Backup |

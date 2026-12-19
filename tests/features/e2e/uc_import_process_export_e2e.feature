Feature: UC-1 End-to-End Import, Process, and Export Workflows
  As a NotebookBridge user
  I want every imported resource to be accounted for, processed into an isolated per-notebook disk workspace, and exported to zero, one, or multiple destinations
  So that no source is silently lost and different notebooks never co-mingle on disk

  Scenario: End-to-end Import local files, folders, URLs, and crawls, Process on disk, and Export to NotebookLM
    Given minimal global setup is saved in config.json and target NotebookLM authentication is active
    When the user completes Step 1 Import with local files, directories, single URLs, and recursive crawl seeds, runs Step 2 Process to clean and deduplicate onto isolated per-notebook disk storage, and chooses Google NotebookLM in Step 3 Export
    Then 100% of imported items are accounted for (cleaned or reported as deduplicated), persisted under notebooks/<notebook_slug>/, uploaded to NotebookLM, and confirmed in the unified status bar

  Scenario: End-to-end Import browser bookmarks via checklist, Process on disk, and Export keeping files on disk only
    Given minimal global setup is saved in config.json and a Netscape HTML or Chrome JSON bookmark export file exists
    When the user imports bookmarks in Step 1 using Select All, Deselect All, and per-item toggles, runs Step 2 Process, and selects zero external targets ("Keep on Disk Only") in Step 3 Export
    Then every checked bookmark URL is processed and persisted as Markdown bundles under notebooks/<notebook_slug>/ with zero remote uploads attempted

  Scenario: End-to-end Enforce strict per-notebook disk and state isolation when processing two notebooks before exporting later
    Given Notebook A and Notebook B are each processed into Step 2 local disk storage with zero remote targets
    When the user later opens Step 3 Export for Notebook A to push to Google NotebookLM and Obsidian
    Then Notebook A exports 100% of Notebook A's processed resources from notebooks/notebook_a/ and zero files or state entries from Notebook B

  Scenario: End-to-end Import cloud folders, YouTube playlists, and podcast shows, Process transcripts, and Export to Obsidian
    Given minimal global setup is complete and cloud storage folders (Google Drive, OneDrive, Dropbox) plus media or RSS URLs are provided
    When the user selects cloud items and media feeds in Step 1 Import, processes all transcripts and deduplication in Step 2 Process, and chooses Obsidian Vault in Step 3 Export (providing the vault folder Just-In-Time)
    Then every processed cloud file and media transcript is written cleanly into notebooks/<notebook_slug>/ and the Obsidian vault subfolder <vault>/<notebook_slug>/

  Scenario: End-to-end Discover Similar Resources, Process selections, and Export to multiple targets simultaneously
    Given minimal global setup is complete and active targets exist
    When the user discovers similar resources by topic or existing notebook content in Step 1 Import, selects candidate URLs via checklist, runs Step 2 Process, and exports to both NotebookLM and Cloud Storage Backup in Step 3 Export (resolving JIT cloud folder prompt)
    Then 100% of selected resources are processed on disk, uploaded to NotebookLM, and mirrored to the selected Google Drive, Dropbox, or OneDrive folder

  Scenario: End-to-end Import IMAP email with Just-In-Time credentials, Process attachments, and Export to AnythingLLM or LocalRAG
    Given minimal global setup is complete while IMAP credentials and target API settings are unconfigured
    When the user selects IMAP email in Step 1 Import (entering credentials Just-In-Time), processes messages and attachments in Step 2 Process, and exports to AnythingLLM or LocalRAG in Step 3 Export (entering endpoint/API key Just-In-Time)
    Then every matching email and attachment is cleaned under notebooks/<notebook_slug>/ and synced to the configured target endpoint

  Scenario: End-to-end Aggregate one or more existing NotebookLM notebooks with new files and links, Process on disk, and Export to a combined destination
    Given one or more existing NotebookLM notebooks alongside local files, cloud folders, or media URLs
    When the user selects the existing notebooks and external sources together in Step 1 Import (seeing any unextractable-source warning), deduplicates and consolidates them in Step 2 Process, and exports to a target notebook or Obsidian in Step 3 Export
    Then every extractable notebook source and external source is unified under the target notebook's isolated disk folder and exported cleanly to every chosen destination

  Scenario: End-to-end Just-In-Time target authentication prompt during Step 3 Export after Import and Process
    Given minimal global setup is complete without active remote NotebookLM authentication
    When the user imports local files in Step 1, processes them onto isolated disk storage in Step 2, and selects Google NotebookLM in Step 3 Export
    Then the app prompts Just-In-Time for authentication before completing the remote export without losing any processed local files

  Scenario: End-to-end Scheduled Auto-Update executes Import diff check, Process, and Export via OS Scheduler
    Given a monitored source and destination configuration registered under Auto-Update Schedule in Import, Process, and Export
    When the OS background schedule triggers after an upstream content change
    Then changed sources are re-imported, re-processed under notebooks/<notebook_slug>/, and exported to all configured destinations

  Scenario: End-to-end Export to both NotebookLM and AnythingLLM simultaneously
    Given minimal global setup is saved in config.json and target NotebookLM authentication is active
    When the user stages sources and checks both NotebookLM and AnythingLLM in Step 3 Export
    Then MetadataAuditService audits both targets and execute_export uploads and commits sync_ledger.json entries for both NotebookLM and AnythingLLM

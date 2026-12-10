Feature: Advanced Source Inspector and Sync History Dashboard
  As a user of the NotebookLM CLI/GUI application
  I want to inspect detailed source content, token estimates, view sync history logs, and retry failed sync items
  So that I can monitor sync status and audit document ingestion accurately.

  Scenario: Detailed source content inspection and token estimation
    Given a dashboard loaded with a source "doc_inspect_1" having content "Hello world, this is a test document for content preview and token estimation." and file type "markdown"
    When requesting detailed source inspection for "doc_inspect_1"
    Then the inspection result should contain source ID "doc_inspect_1", word count 13, estimated tokens 19, and file type "markdown"

  Scenario: Sync audit timeline log retrieval
    Given a dashboard with recorded sync events for entry "doc_1" with status "SUCCESS" and entry "doc_2" with status "FAILED"
    When retrieving the sync history log
    Then the history log should contain 2 events with matching status and timestamps

  Scenario: Retrying a single failed source entry
    Given a failed source entry "doc_failed_1" with error message "Network timeout" and 1 sync attempt
    When retrying sync for entry "doc_failed_1"
    Then the single retry should succeed, sync attempts should be 2, and status should become synced

  Scenario: Batch retrying all failed source entries
    Given 3 source entries where 2 entries "doc_fail_a" and "doc_fail_b" are failed and 1 entry "doc_ok" is synced
    When batch retrying all failed sources
    Then 2 failed sources should be retried and all sources in the dashboard should become synced

  Scenario: Exporting sync history log to formatted JSON
    Given a dashboard with recorded sync events for "doc_export_1" with status "SUCCESS"
    When exporting the sync history to JSON
    Then the exported string should be valid JSON containing history log entries

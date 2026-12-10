Feature: Source Inspector and Sync History Dashboard
  Scenario: Loading IngestionState into dashboard calculates total, synced, and pending source stats
    Given an IngestionState containing 2 synced sources and 1 unsynced source
    When loaded into SourceInspectorDashboard
    Then get_stats should return 3 total sources, 2 synced, and 1 pending

  Scenario: Filtering sources by sync status and search query
    Given a SourceInspectorDashboard loaded with sources titled "Research Report 2026", "Bible Notes", and "Kingdom Finance"
    When filtering sources with status "SYNCED" and search query "Research"
    Then it should return only the matching "Research Report 2026" SourceItemViewModel

  Scenario: Inspecting source metadata details returns formatted dictionary
    Given a dashboard loaded with a source having remote NotebookLM ID "remote_doc_99"
    When inspecting source details for that source ID
    Then the details dictionary should include remote ID, content hash, and timestamp

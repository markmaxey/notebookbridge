@cap41 @feature_41_3 @e2e @gui_e2e
Feature: Source Library Per-Click Playwright Journeys (LIB)
  As a NotebookBridge desktop user
  I want end-to-end Playwright and persistence verification for all Source Library journeys
  So that filtering, staging, deletion, empty states, validation, and recovery never regress

  @journey:LIB-H1
  Scenario: Search, filter by type, date, and notebook, and stage into Add & Sync Sources
    Given a live Flet desktop server with a seeded Source Library workspace and sync ledger
    When the user refreshes Source Library, searches with focus preserved, filters by type, date, and notebook, and stages the matching source
    Then the Add & Sync Sources wizard displays the staged source with matching CLI library list parity

  @journey:LIB-H2
  Scenario: Safely delete a local source with CAS blob vacuuming and persisted sync ledger
    Given a live Flet desktop server with linked and shared CAS-backed Source Library documents
    When the user selects a source, confirms Delete Locally with the remote option toggled, and refreshes
    Then the local file and unreferenced CAS blob are removed, the shared blob stays intact, and sync_ledger.json records locally_deleted

  @journey:LIB-E1
  Scenario: Display empty Source Library state and recover to Add & Sync Sources
    Given a live Flet desktop server configured with an empty Source Library workspace
    When the user navigates to Source Library and refreshes
    Then the empty state and Reset Filters action render, CLI library list returns empty JSON, and Add & Sync Sources opens cleanly

  @journey:LIB-E2
  Scenario: Preserve search focus, paginate 55 sources at page size 50, and reset filters
    Given a live Flet desktop server seeded with 55 local Markdown sources
    When the user refreshes Source Library, filters to the 55th source, verifies search focus, and clicks Reset Filters
    Then the initial render bounds results to 50 rows, search locates source 55 with focus retained, and Reset Filters clears all criteria

  @journey:LIB-X1
  Scenario: Validate invalid ISO date filters inline and warn on corrupt sync_ledger.json
    Given a live Flet desktop server with a seeded Source Library workspace and sync ledger
    When the user enters invalid and reversed ISO dates and then refreshes against a corrupt sync_ledger.json
    Then inline date validation messages appear and clear on reset, and the corrupt ledger triggers a plain-English warning with CLI non-zero exit

  @journey:LIB-X2
  Scenario: Surface read-only blob directory error and reconcile interrupted pending deletion
    Given a live Flet desktop server with a read-only CAS blobs directory and an interrupted pending_delete bundle
    When the user attempts Delete Locally against the read-only blob store and runs CLI library reconcile after restoring permissions
    Then the GUI surfaces a contextual error without claiming success, and reconcile clears pending_delete in sync_ledger.json

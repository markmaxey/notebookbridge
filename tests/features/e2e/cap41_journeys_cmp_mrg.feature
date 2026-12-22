@cap41 @feature_41_3 @e2e @gui_e2e
Feature: Compact and Merge Notebooks Per-Click Playwright E2E Journeys
  As a NotebookBridge desktop user
  I want per-click browser verification of Compact a Notebook (CMP) and Merge Notebooks (MRG) workflows
  So that previews, backups, safety resets, collision guards, fault rollbacks, and mutation locks never regress

  @journey:CMP-H1
  Scenario: Dry-Run Preview and create new compacted notebook
    Given a live NotebookLM session seeded with compactable notebooks
    When the user opens Compact a Notebook, selects a notebook, enters a new compacted name, previews savings, and confirms creation
    Then the preview displays bundle and word reductions without mutating the remote notebook before confirmation
    And confirming creates the new compacted notebook with uploaded bundles and leaves the original notebook untouched

  @journey:CMP-H2
  Scenario: Confirmed in-place replace with timestamped local backup
    Given a live NotebookLM session seeded with compactable notebooks
    When the user switches to Replace in Place, runs preview, tries confirming without consent, checks the confirmation box, and confirms
    Then confirming without consent is blocked with a plain-English error and zero remote mutations
    And confirming with consent saves a timestamped local backup under archives and uploads compacted bundles to the existing notebook

  @journey:CMP-E1
  Scenario: Target notebook switch resets destructive checkboxes and clears preview
    Given a live NotebookLM session seeded with compactable notebooks
    When the user previews Replace in Place, checks destructive confirmation and force-prune checkboxes, and switches to another target notebook
    Then the preview panel hides, preview text clears, destructive checkboxes reset to unchecked, and progress returns to idle

  @journey:CMP-E2
  Scenario: Unextractable items warning and case-insensitive target name guard
    Given a live NotebookLM session seeded with a notebook containing unextractable sources
    When the user selects that notebook in Compact a Notebook, runs Dry-Run Preview, and enters an existing notebook name in different casing
    Then the unextractable source warning banner lists the skipped source in both selection and preview
    And the case-insensitive target name guard warns or blocks overwriting an existing notebook name

  @journey:CMP-X1
  Scenario: Remote HTTP 500 during compaction and cancel rollback before mutation
    Given a live NotebookLM session seeded with compactable notebooks and a local HTTP 500 fault server
    When the user previews compaction and cancels before confirmation, then previews again and confirms while remote upload fails with HTTP 500
    Then cancelling preview leaves the remote notebook completely untouched
    And during active compaction Cancel is disabled while HTTP 500 surfaces a plain-English error banner and keeps the original notebook intact

  @journey:MRG-H1
  Scenario: Select two or more notebooks, deduplicate, Preview and Confirm, export merged output
    Given a live NotebookLM session seeded with multiple mergeable notebooks containing duplicate paragraphs
    When the user opens Merge Notebooks, selects two source notebooks, enters a new destination name, previews the merge plan, and confirms merge
    Then the preview shows deduplicated bundle savings before any remote write occurs
    And confirming uploads merged bundles to the new destination notebook and writes Markdown files to disk

  @journey:MRG-E1
  Scenario: Case-insensitive destination collision guard and overwrite confirmation
    Given a live NotebookLM session seeded with multiple mergeable notebooks and an existing archive notebook
    When the user enters a selected source name in different casing, then enters an existing non-selected notebook name in different casing, previews, tries confirming without consent, checks overwrite confirmation, and confirms
    Then colliding with a selected source displays a collision warning and disables Preview Merge Plan
    And colliding with an existing non-selected notebook requires explicit overwrite confirmation before uploading merged bundles

  @journey:MRG-E2
  Scenario: Fewer than two selected notebooks blocks merge with plain-English guidance
    Given a live NotebookLM session seeded with only one notebook
    When the user opens Merge Notebooks and also tests selecting only one of two notebooks
    Then plain-English guidance explains that at least two notebooks are required and Preview Merge Plan remains disabled

  @journey:MRG-X1
  Scenario: Duplicate run guard, disabled Cancel during remote mutation and error banner
    Given a live NotebookLM session seeded with multiple mergeable notebooks and a slow local HTTP 500 fault server
    When the user previews a merge, clicks Confirm and Merge while the remote upload is held open, attempts duplicate confirmation, and releases the upload to fail with HTTP 500
    Then Confirm and Merge and Cancel are disabled during active mutation and only one upload attempt is started
    And when HTTP 500 completes, a plain-English error banner displays, progress resets to idle, Cancel and Confirm recover, and local backup files remain intact

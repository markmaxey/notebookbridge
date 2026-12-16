Feature: Selective Remote Removal and Safe Local Deletion
  As a user managing multi-notebook knowledge bases
  I want to selectively remove sources from a specific remote notebook or delete them locally with safety guards
  So that remote composite bundles re-pack losslessly without affecting other notebooks or accidentally dropping data

  Scenario: Remove a source subset from one NotebookLM notebook and immediately re-pack affected composite bundles
    Given a source belonging to a composite remote bundle in a specific NotebookLM notebook and also linked to another notebook
    When the user triggers Remove from Notebook for that source in the target notebook
    Then surviving sibling sources are resolved from disk or blob metadata sidecars
    And a replacement bundle is uploaded before the obsolete bundle is deleted
    And untouched bundles and other linked notebooks remain unchanged

  Scenario: Delete local sources with linked-notebook warning and opt-in remote removal checkbox
    Given local source files linked to one or more remote notebooks in the sync ledger
    When the user initiates Delete Locally from the Source Library
    Then a confirmation dialog lists all linked notebooks with an opt-in remote removal checkbox unchecked by default
    And confirming local deletion removes local files while preserving content-addressed blobs until active bundle refcounts reach zero

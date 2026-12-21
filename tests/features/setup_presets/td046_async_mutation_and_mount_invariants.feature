Feature: TD-046 Async Mutation Locks and Initial-Mount Invariants

  Scenario: CompactNotebookView locks cancel and action controls during in-flight compaction confirmation
    Given a CompactNotebookView with a deferred background coordinator
    When confirm compaction is clicked while the task is still in flight
    Then execute, confirm, cancel preview, and refresh buttons should all be disabled
    When the in-flight compaction task completes with an error
    Then execute, cancel preview, and refresh buttons should be unlocked again

  Scenario: SourceLibraryView locks action and reconcile controls during in-flight reconcile
    Given a SourceLibraryView with a deferred background coordinator
    When Reconcile is clicked while the task is still in flight
    Then add, remove, delete, and reconcile buttons should all be disabled
    When the in-flight reconcile task completes
    Then reconcile should be enabled again

  Scenario: CompactNotebookView rejects case-insensitive and whitespace-padded target name collisions
    Given a CompactNotebookView with live notebook "Research Notes"
    When the user enters "  research notes  " in create-new mode
    Then the target name collision banner should be visible and confirm_compact_button disabled
    When the target mode switches to replace in place
    Then the target name collision banner should be hidden and confirm_compact_button enabled

  Scenario: CompactNotebookView initial mount syncs unextractable warning banner for default selected notebook
    Given a CompactNotebookView subclass whose unextractable map reports a PDF for "Alpha Notebook"
    When it mounts with live notebook "Alpha Notebook" and no pre-set active_notebook
    Then the unextractable warning banner should be visible immediately on mount

  Scenario: CompactNotebookView initial mount syncs unextractable warning banner for pre-selected active_notebook
    Given a CompactNotebookView subclass whose unextractable map reports a PDF for "Alpha Notebook"
    When it mounts with live notebook "Alpha Notebook" and active_notebook already set to "Alpha Notebook"
    Then the unextractable warning banner should be visible immediately on mount

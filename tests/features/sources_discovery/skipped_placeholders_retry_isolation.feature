Feature: Mixed-Type Skipped Placeholders Retry Isolation
  As a NotebookBridge desktop user
  I want Retry OneDrive downloads to operate only on cloud-only placeholders
  So that legacy OLE2 .doc files are never passed to cloud hydration and errors stay visible

  Scenario: Mixed folder retries only the OneDrive placeholder and leaves legacy .doc skipped
    Given a local folder containing a legacy OLE2 .doc file, an OneDrive placeholder stub, and a valid Markdown file
    And the wizard scans that local folder into skipped placeholders
    When the user triggers Retry OneDrive downloads with hydration stubbed to record calls
    Then hydrate_cloud_placeholder is called only for the OneDrive placeholder stub
    And hydrate_cloud_placeholder is never called for the legacy .doc file
    And the legacy .doc file remains in the skipped placeholders list

  Scenario: Legacy .doc-only folder does not invoke cloud hydration on retry
    Given a local folder containing only a legacy OLE2 .doc file
    And the wizard scans that local folder into skipped placeholders
    When the user triggers Retry OneDrive downloads with hydration stubbed to record calls
    Then hydrate_cloud_placeholder is never called for any file
    And the retry attempt does not crash or report bogus hydration failures
    And the legacy .doc file remains in the skipped placeholders list

  Scenario: OneDrive placeholder-only folder hydrates and clears skipped placeholders
    Given a local folder containing only an OneDrive placeholder stub
    And the wizard scans that local folder into skipped placeholders
    When the user triggers Retry OneDrive downloads with hydration succeeding and materializing the file
    Then hydrate_cloud_placeholder is called for the OneDrive placeholder stub
    And the skipped placeholders list is cleared
    And the hydrated file is staged as a candidate source

  Scenario: OneDrive hydration OSError retains placeholder and keeps error feedback visible
    Given a local folder containing only an OneDrive placeholder stub
    And the wizard scans that local folder into skipped placeholders
    When the user triggers Retry OneDrive downloads and hydration raises an OSError
    Then the OneDrive placeholder stub remains in the skipped placeholders list
    And clear download error feedback remains visible to the user
    And the hydration in-progress flag is reset

  Scenario: OneDrive hydration RuntimeError retains placeholder and surfaces error feedback
    Given a local folder containing only an OneDrive placeholder stub
    And the wizard scans that local folder into skipped placeholders
    When the user triggers Retry OneDrive downloads and hydration raises a RuntimeError
    Then the OneDrive placeholder stub remains in the skipped placeholders list
    And clear error feedback is recorded on the wizard status control
    And the hydration in-progress flag is reset

  Scenario: Cloud placeholder scanner excludes hostile filesystem junk and retains valid control documents
    Given a hostile filesystem corpus for cloud placeholder scanning
    When scan_local_folder scans the hostile filesystem corpus recursively
    Then valid control documents are returned as candidates and macOS junk is absent from candidates and skipped reasons
    And cloud placeholder and empty stubs are recorded in skipped reasons

  Scenario: Legacy .doc-only folder hides Retry OneDrive downloads button and shows .doc skip reason
    Given a local folder containing only a legacy OLE2 .doc file
    And the wizard scans that local folder into skipped placeholders
    When the wizard syncs the skipped files banner
    Then the skipped files banner lists "legacy_only.doc" with the legacy Word format reason
    And the Retry OneDrive downloads button is absent from the skipped files banner

  Scenario: Mixed folder shows Retry OneDrive downloads enabled when idle and disabled while hydrating
    Given a local folder containing a legacy OLE2 .doc file, an OneDrive placeholder stub, and a valid Markdown file
    And the wizard scans that local folder into skipped placeholders
    When the wizard syncs the skipped files banner
    Then the skipped files banner lists "legacy_notes.doc" with the legacy Word format reason
    And the Retry OneDrive downloads button is visible and enabled in the skipped files banner
    When hydration is in progress and the wizard syncs the skipped files banner
    Then the Retry OneDrive downloads button is visible and disabled in the skipped files banner

  Scenario: Unreadable-only skipped files hide Retry OneDrive downloads button
    Given the wizard has only an unreadable non-placeholder skipped file
    When the wizard syncs the skipped files banner
    Then the Retry OneDrive downloads button is absent from the skipped files banner

  Scenario: Legacy .doc fallback without skipped_reasons shows .doc reason and hides Retry button
    Given the wizard has only a legacy .doc path in skipped placeholders without skipped reasons
    When the wizard syncs the skipped files banner
    Then the skipped files banner lists "fallback_legacy.doc" with the legacy Word format reason
    And the Retry OneDrive downloads button is absent from the skipped files banner

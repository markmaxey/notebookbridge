@planned @cap41 @feature_41_3 @e2e
Feature: Tier 1 GUI User Journeys and Issue Regression Backfill
  As a NotebookBridge desktop user
  I want full offline Playwright click-through and persistence verification across all five Primary Workflows and NAV
  So that happy paths, 5-dimension edge/exception cases, and fixed bugs never regress

  Scenario: Execute Tier 1 happy, edge, and exception journeys with persisted-state assertions
    Given deterministic local HTTP fixtures and fault-injectable contract mocks
    When Tier 1 @journey:* scenarios run across ADD, LIB, CMP, MRG, SET, and NAV
    Then all 5 edge/exception dimensions (boundary, state/nav, input fault, external fault, recovery) pass with persisted-state checks
    And zero console errors, page errors, or unhandled server stderr tracebacks occur

  @journey:ADD-R1 @issue:16
  Scenario: Backfill Issue 16 regression for legacy .doc routing and OneDrive placeholder hydration
    Given a legacy OLE2 .doc file and a simulated OneDrive cloud-only placeholder stub
    When the user scans the folder in Add & Sync Sources
    Then the .doc file appears in an actionable skipped-files card instead of crashing
    And OneDrive hydration runs off the UI thread with inline progress and clean cancellation

  @journey:ADD-R2 @issue:18
  Scenario: Backfill Issue 18 regression for full Source Preview and low-yield PDF toggle
    Given a multi-paragraph PDF exceeding 280 characters and a scanned low-yield PDF
    When the user opens Source Preview in Add & Sync Sources
    Then the full extracted content renders without 280-character truncation
    And the low-yield PDF displays an amber warning with an Upload original PDF directly toggle

  @journey:SET-R1 @issue:19
  Scenario: Backfill Issue 19 regression for Windows Edge browser selection and non-automated sign-in
    Given a simulated Windows UserChoice ProgId pointing to MSEdgeHTM
    When the user triggers Google NotebookLM sign-in in Settings & Tools
    Then the runtime selects Microsoft Edge without Linux sandbox flags or automation banners
    And Cancel terminates the sign-in subprocess cleanly without orphaned locks

Feature: Origin-Tree Preview, Unified Modal/State Polish, Step 2/All-View UX & Help
  As a desktop GUI user working across large source batches and all 5 primary views
  I want collapsible origin-grouped staged sources with preview, reliable modal dismissal, a streamlined Step 2 reader, in-flight guards, and plain-English Help
  So that the interface stays fast, predictable, and free of stuck dialogs or technical jargon

  Scenario: Browse origin-grouped staged tree with content preview, reliable modal Done/Cancel/ESC close, and Step 2 multi-bundle reader
    Given 1,000 staged sources across multiple origin groups in Add & Sync Sources Screen 1
    When the user filters the origin-grouped tree, clicks an item to preview content, opens and dismisses modals via Done, Cancel, and ESC, and inspects Step 2 bundles
    Then the staged tree renders and filters in under 1.0 second with groups collapsed above 20 items and visible vertical scrollbars
    And all modals leave zero remaining overlay layers while Step 2 omits Consolidation Mode and previews Bundles 1..N with a 50-bundle NotebookLM warning

  Scenario: Enforce empty/in-flight button guards, JIT notebook picker, plain-English error recovery, and Help/(i) guidance across all 5 views
    Given a user navigating all 5 primary views in NotebookBridgeUniversalApp
    When the user checks empty selections, triggers in-flight remote actions, selects unauthenticated connected apps, and clicks Help or (i) contextual icons
    Then empty and in-flight buttons remain disabled until ready, errors render plain-English recovery guidance, and Help opens docs/HELP_GUI.md sections

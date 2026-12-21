@planned @cap41 @feature_41_4 @e2e
Feature: Tier 2 Adapter Matrix, Stateful Fuzzing, and Journey-Aware Bug Reporting
  As a NotebookBridge maintainer
  I want secondary adapters covered by parameterized mocks, regressions folded into invariant fuzzing, and journey-aware bug reports
  So that rare failures are caught early and reported with actionable redacted context

  Scenario: Fold every R regression trigger into the stateful GUI invariant fuzzer
    Given the event pool backing gui_state_machine_invariants.feature
    When randomized UI and background sequences include ADD-R1, ADD-R2, and SET-R1 triggers
    Then idle progress bar, destructive reset coupling, and view-controller identity invariants hold at every step

  Scenario: Attach redacted journey context to Create GitHub Issue reports
    Given the user encounters an error inside a Primary Workflow screen or step
    When the user opens Create GitHub Issue
    Then the pre-filled report body includes the active Primary Workflow, current screen/step, last action, and redacted browser/runtime selection
    And no auth tokens, cookies, or personal emails appear in the generated report body

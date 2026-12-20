Feature: Stateful GUI Invariant Fuzzing
  As a NotebookBridge maintainer
  I want a fast offline Hypothesis RuleBasedStateMachine exercising randomized UI and background events
  So that idle progress bars, reset coupling, and view-controller identity invariants never regress

  Scenario: Randomized event sequences across all 5 views preserve idle, reset, and focus invariants
    Given a headless NotebookBridgeUniversalApp mounted with all 5 primary views
    When a Hypothesis RuleBasedStateMachine fires randomized user and background events
    Then every step preserves idle progress bar, reset coupling, and cached view identity invariants

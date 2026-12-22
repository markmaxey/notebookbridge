Feature: Stateful GUI Invariant Fuzzing
  As a NotebookBridge maintainer
  I want a fast offline Hypothesis RuleBasedStateMachine exercising randomized UI and background events
  So that idle progress bars, reset coupling, and view-controller identity invariants never regress

  # Folded Regression Triggers:
  # - ADD-R1: Legacy OLE2 .doc / OneDrive placeholder skip & off-thread retry
  # - ADD-R2: Full extracted Source Preview (>280 chars) & low-yield PDF handling
  # - SET-R1: Missing browser / non-automated sign-in clean cancel

  Scenario: Randomized event sequences across all 5 views preserve idle, reset, and focus invariants
    Given a headless NotebookBridgeUniversalApp mounted with all 5 primary views
    When a Hypothesis RuleBasedStateMachine fires randomized user and background events
    Then every step preserves idle progress bar, reset coupling, and cached view identity invariants

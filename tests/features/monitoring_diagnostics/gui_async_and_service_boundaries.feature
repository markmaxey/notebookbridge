Feature: Thread-Safe Targeted Updates, Busy States, and Thin View Services
  As a GUI user running long operations
  I want background tasks to execute without freezing or crashing the user interface
  So that I have responsive visual feedback and clean separation between UI and core services

  Scenario: Dispatch background refreshes, scans, compactions, and merges without worker-thread UI crashes or double-click races
    Given long-running background tasks for scanning, discovering, compacting, or merging notebooks
    When multiple operations are triggered from the user interface
    Then worker threads perform pure I/O without directly mutating UI controls
    And UI updates are marshaled safely onto the main loop with busy state locks preventing concurrent trigger races
    And progress indicators update smoothly and reset to idle upon completion

  Scenario: Delegate compaction and merge orchestration from views to headless services with isolated notebook fallbacks
    Given view controllers for compacting and merging notebooks
    When compaction or merge operations are executed
    Then all business orchestration is delegated to headless services shared with the CLI
    And state caches are scoped strictly to the targeted notebook preventing cross-notebook data leakage

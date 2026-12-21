Feature: Iteration 7 scheduler, concurrency, and cancellation resilience
  Ensure TrayScheduler, OSSchedulerAdapter, PipelineCoordinator, and
  NotebookSyncCoordinator remain race-free and consistent under concurrent
  lifecycle transitions, malformed inputs, and cancellation.

  Scenario: TrayScheduler trigger_now succeeds when paused right after start
    Given a TrayScheduler with a controllable sync callback
    When pause is called right after start and trigger_now is invoked
    Then trigger_now executes without spurious lock contention

  Scenario: TrayScheduler rejects zero, negative, and NaN intervals
    Given invalid scheduler intervals zero, negative, and NaN
    When a TrayScheduler is constructed with each invalid interval
    Then ValueError is raised for every invalid interval

  Scenario: TrayScheduler re-entrant stop and restart isolates loop generations
    Given a TrayScheduler whose callback calls stop once on the worker thread
    When the scheduler is started, stopped re-entrantly, and restarted
    Then the retired worker generation exits cleanly without overlapping the new loop

  Scenario: TrayScheduler records callback errors and clears them on success
    Given a TrayScheduler whose callback raises once then succeeds
    When trigger_now is called twice
    Then the first call records the error and the second clears it

  Scenario: TrayScheduler handles rapid lifecycle interleavings cleanly
    Given a TrayScheduler with a fast event-signaling callback
    When start, pause, resume, and stop are interleaved rapidly
    Then the scheduler terminates cleanly in STOPPED status with no active worker

  Scenario: TrayScheduler double start and double stop are idempotent
    Given a TrayScheduler with a no-op callback
    When start is called twice and stop is called twice
    Then the scheduler transitions cleanly from RUNNING to STOPPED

  Scenario: OSSchedulerAdapter rejects empty and whitespace-only commands
    Given an OSSchedulerAdapter configured for linux crontab
    When install_schedule is called with empty or whitespace-only commands
    Then ValueError is raised for each blank command

  Scenario: OSSchedulerAdapter escapes percent signs after even backslashes in crontab
    Given an OSSchedulerAdapter with a mocked crontab guard
    When install_schedule is called with a command containing double-backslash percent
    Then the installed crontab entry escapes the percent sign properly

  Scenario: OSSchedulerAdapter reports warning when macOS launchd plist is corrupt
    Given an OSSchedulerAdapter configured for darwin with a corrupt plist file
    When get_status is called on the corrupt plist
    Then the returned status includes a parse failure warning

  Scenario: PipelineCoordinator shutdown is atomic under concurrent calls
    Given a PipelineCoordinator with an attached stoppable scheduler
    When shutdown is invoked concurrently from multiple threads
    Then the scheduler stop method is called exactly once

  Scenario: PipelineCoordinator propagates asyncio CancelledError instead of on_error
    Given a PipelineCoordinator running an async task on a live event loop
    When the scheduled task is cancelled mid-flight
    Then asyncio CancelledError propagates and on_error is not invoked

  Scenario: NotebookSyncCoordinator concurrent removals preserve all ledger updates
    Given a NotebookSyncCoordinator with entries across two notebooks
    When remove_sources_from_notebook runs concurrently for both notebooks
    Then both removals are persisted without lost ledger updates

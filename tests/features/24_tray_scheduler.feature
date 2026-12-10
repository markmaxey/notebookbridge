Feature: System Tray Adapter and Background Scheduler
  Scenario: Scheduler executes background sync callback periodically
    Given a background tray scheduler configured with an interval of 0.05 seconds
    When I start the scheduler
    And I wait for background execution
    Then the sync callback count should be at least 1
    When I pause the scheduler
    Then the scheduler status should be "PAUSED"
    When I resume the scheduler
    Then the scheduler status should be "RUNNING"
    When I stop the scheduler
    Then the scheduler status should be "STOPPED"

  Scenario: System tray notification dispatching with headless fallback
    Given a system tray adapter with a notification handler
    When a notification is dispatched with title "Sync Complete" and message "Synced 5 files"
    Then the notification handler should receive title "Sync Complete" and message "Synced 5 files"
    And the menu actions list should contain "Start/Pause", "Sync Now", "Export Diagnostics", and "Exit"

  Scenario: System tray adapter falls back gracefully when handler is missing or throws error
    Given a system tray adapter without a notification handler
    When a notification is dispatched with title "Sync Alert" and message "Headless run"
    Then no exception should be raised

  Scenario: Trigger now uses execution mutex to prevent concurrent sync callback execution
    Given a background tray scheduler with a sync callback
    When trigger_now is invoked
    Then trigger_now should return true and increment sync count

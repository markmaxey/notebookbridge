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

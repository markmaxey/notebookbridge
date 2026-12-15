Feature: 31.4 Cross-Platform OS Background Scheduling and GUI Schedule Controls

  Scenario: Installing and uninstalling a non-destructive Linux crontab schedule via CLI
    Given a user with existing unrelated crontab entries on Linux
    When the user runs notebookbridge watch --install-schedule --schedule-frequency daily
    Then a marker-scoped NotebookBridge cron job is installed without altering existing entries and can be removed via --uninstall-schedule

  Scenario: Scheduling background sync from the GUI without manual crontab syntax
    Given a user in the Monitor & Extract workspace selecting a target notebook and Daily frequency
    When the user enables Background OS Schedule in the GUI
    Then OSSchedulerAdapter installs the scheduled sync job and displays a human-readable schedule status

  Scenario: Generating OS-native schedules on Windows schtasks, macOS launchd, and WSL
    Given Windows, macOS, and WSL platform environments
    When OSSchedulerAdapter builds or installs a scheduled background sync job
    Then it selects schtasks on Windows, a LaunchAgents plist on macOS, and crontab with daemon-status guidance on WSL

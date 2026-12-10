Feature: Optional Cloud Sync and Multi-Account Profile Gateway
  Scenario: Cloud sync is disabled by default
    Given an account profile "work_acc" with cloud sync disabled
    When I attempt to trigger cloud sync for "work_acc"
    Then the sync result status should be "DISABLED"
    And zero files should be copied

  Scenario: Enabling cloud sync copies local archive files to target directory
    Given an account profile "personal_acc" with cloud sync enabled and target folder set
    And local archive files exist for "personal_acc"
    When I trigger cloud sync for "personal_acc"
    Then the sync result status should be "SUCCESS"
    And the files should exist in the cloud target directory
    And switching active profile to "personal_acc" should update active_profile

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

  Scenario: Cloud sync ignores symlinks and prevents path traversal
    Given an account profile "secure_acc" with cloud sync enabled and target folder set
    And a symlink pointing outside the archive directory exists for "secure_acc"
    When I trigger cloud sync for "secure_acc"
    Then the symlinked external file should not be copied to the cloud target directory

  Scenario: Registering multiple account profiles, listing profiles, and switching active profile
    Given multiple account profiles "profile_1" and "profile_2" are registered
    When I list all registered profiles
    Then all registered profiles should be returned in the list
    When I switch active profile to "profile_2"
    Then active_profile should return "profile_2"

  Scenario: Cloud sync excludes hostile filesystem junk and symlinks while copying valid documents
    Given an account profile "hostile_acc" with cloud sync enabled and target folder set
    And a hostile filesystem corpus exists in the archive directory for "hostile_acc"
    When I trigger cloud sync for "hostile_acc"
    Then the sync result status should be "SUCCESS"
    And __MACOSX, AppleDouble files, and symlinks should not be copied to the cloud target directory
    And valid control documents should exist in the cloud target directory

Feature: Pre-Flight Health & PII Validator
  Scenario: Validating valid PII registration profile
    Given a GatedRegistrationProfile with email "user@example.com"
    When PreflightValidator validates the profile
    Then the validation result should be successful

  Scenario: Failing validation when disk space is below minimum threshold
    Given disk space is less than 1.0 GB free
    When PreflightValidator checks environment health
    Then the validation result should fail with disk space error

  Scenario: Passing environment health check when disk space is sufficient
    Given disk space is at least 1.0 GB free
    When PreflightValidator checks environment health
    Then the validation result should be successful

  Scenario: Validating both environment health and registration profile together
    Given disk space is at least 1.0 GB free
    And a GatedRegistrationProfile with email "user2@example.com"
    When PreflightValidator validates all system components
    Then the validation result should be successful

  Scenario: Rejecting invalid minimum disk space threshold
    Given an invalid minimum disk space threshold -1.0 GB
    When PreflightValidator is initialized with the invalid threshold
    Then a ValidationError should be raised for invalid disk space

  Scenario: Passing environment health check when target directory does not exist yet
    Given a not-yet-created target state directory path
    When PreflightValidator checks environment health for the target directory
    Then the validation result should be successful

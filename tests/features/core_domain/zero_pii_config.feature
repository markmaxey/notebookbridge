Feature: Zero-PII Test Config Automator
  As a developer
  I want an automated script to generate zero-PII test configuration files
  So that I can configure live acceptance testing without risking credential leaks

  Scenario: Generate template test configuration
    Given a target path for ".env.test"
    When running zero-PII config setup script
    Then a scrubbed template configuration file is created
    And the configuration file is verified to be ignored by git

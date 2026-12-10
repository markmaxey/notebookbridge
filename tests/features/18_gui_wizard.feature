Feature: Desktop GUI First-Run Setup Wizard
  Scenario: Step-by-step wizard navigation and email configuration validation
    Given a new SetupWizardController instance
    When setting primary account "user@example.com" and secondary account "user2@example.com"
    Then the current step validation should succeed and allow advancing to state directory setup

  Scenario: Wizard rejects invalid email address in configuration
    Given a SetupWizardController instance at user registration step
    When setting primary account "invalid_email_format"
    Then validating current step should fail with an invalid email error message

  Scenario: Finalizing setup runs environment preflight checks and outputs WizardConfiguration
    Given a fully configured SetupWizardController with valid state path and credentials
    When setup is completed
    Then it should return a valid WizardConfiguration object and report setup finished

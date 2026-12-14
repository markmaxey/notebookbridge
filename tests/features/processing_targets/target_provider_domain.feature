Feature: TargetProvider Domain Protocol
  As a developer
  I want a TargetProvider protocol
  So that alternative target backends can be plugged into NotebookBridge

  Scenario: TargetProvider compliance verification
    Given a mock target provider class implementing TargetProvider
    When checking runtime protocol compliance
    Then it is identified as a valid TargetProvider

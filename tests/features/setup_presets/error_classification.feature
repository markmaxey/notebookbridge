Feature: Shared Recoverable Error Classifier
  As a NotebookBridge maintainer
  I want a single classifier for expected and recoverable user conditions
  So that global bug-report escalation is suppressed consistently across universal_app and add_sync_wizard

  Scenario: Suppress bug-report escalation for known recoverable user conditions
    Given representative recoverable user exceptions for OCR, auth redirect, legacy .doc skip, and cloud placeholders
    When each exception is classified by the shared error classifier
    Then every recoverable condition suppresses bug-report escalation

  Scenario: Escalate unexpected runtime exceptions to bug reporting
    Given an unexpected runtime exception unrelated to recoverable user conditions
    When the exception is classified by the shared error classifier
    Then bug-report escalation is not suppressed

  @issue:85
  Scenario: Suppress bug-report escalation for unsupported formats
    Given representative unsupported format exceptions
    When each exception is classified by the shared error classifier
    Then every recoverable condition suppresses bug-report escalation

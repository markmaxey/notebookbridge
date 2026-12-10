Feature: Subprocess Execution Guard
  As a developer
  I want a thread-safe, timeout-enforced Subprocess Execution Guard
  So that hanging external CLI processes are terminated and low-level process failures are wrapped into domain exceptions

  Scenario: Successfully running a command within timeout limits
    Given a SubprocessGuard instance with a 5 second default timeout
    When running a fast command "echo hello"
    Then the command execution should succeed and return output containing "hello"

  Scenario: Enforcing timeout limits on slow subprocess commands
    Given a SubprocessGuard instance with a 0.1 second default timeout
    When running a command that sleeps for 2 seconds
    Then it should raise a SubprocessTimeoutError indicating the timeout threshold

  Scenario: Translating non-zero exit code failures into SubprocessExecutionError
    Given a SubprocessGuard instance
    When running a command that exits with a non-zero exit status
    Then it should raise a SubprocessExecutionError containing exit status details

  Scenario: Translating missing executable errors into SubprocessExecutionError
    Given a SubprocessGuard instance
    When attempting to execute a non-existent command binary
    Then it should raise a SubprocessExecutionError

  Scenario: OCR engine adapter timeout enforcement using SubprocessGuard
    Given an OCREngineAdapter with a 0.1 second timeout budget
    When extract_text is called on a mock OCR operation that hangs for 1 second
    Then it should raise OCRExtractionError wrapping SubprocessTimeoutError

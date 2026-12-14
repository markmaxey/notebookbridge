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

  Scenario: Rejecting non-positive default_timeout values when constructing SubprocessGuard
    Given invalid default_timeout values of 0 and -5.0
    When constructing SubprocessGuard with non-positive timeouts
    Then ValueError should be raised indicating default_timeout must be positive

  Scenario: Executing a fast callable via run_func returns its result
    Given a SubprocessGuard instance with a 5.0 second timeout
    When invoking run_func with an addition callable
    Then run_func should return the computed sum

  Scenario: Enforcing timeout limits on a slow callable via run_func
    Given a SubprocessGuard instance with a 0.1 second timeout for run_func
    When invoking run_func on a callable that sleeps for 1 second
    Then SubprocessTimeoutError should be raised with timeout 0.1

  Scenario: Translating failing callable OS errors into SubprocessExecutionError
    Given a SubprocessGuard instance with a 5.0 second timeout for failing callables
    When invoking run_func on a callable that raises OSError
    Then SubprocessExecutionError should be raised containing the error message

Feature: Resilient Execution Engine with Retries

  Scenario: Retrying transient errors until success
    Given a resilient execution engine with max attempts 3
    When a function fails 2 times with OSError before succeeding
    Then the resilient execution engine should return the successful result
    And total function invocations should equal 3

  Scenario: Exhausting retries on persistent transient error
    Given a resilient execution engine with max attempts 3
    When a function fails 3 times with TimeoutError
    Then a TimeoutError should be raised
    And total function invocations should equal 3

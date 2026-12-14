Feature: 24.4 Dual-Mode Local/Remote Runtime & Live Progress Notifications

  Scenario: Executing ingestion job streams real-time progress updates and completion notifications
    Given a NotebookBridgeUniversalApp instance
    When an ingestion task is executed with 3 selected candidate sources
    Then the job progress should reach 100 percent
    And the stage status label should display "Ingestion complete"

  Scenario: Switching runtime execution mode between local embedded engine and remote server
    Given a NotebookBridgeUniversalApp instance in "LOCAL_ENGINE" mode
    When the user switches runtime mode to "REMOTE_SERVER" with endpoint "http://192.168.1.50:8000"
    Then the active runtime mode should be "REMOTE_SERVER"
    And the active server endpoint should be "http://192.168.1.50:8000"

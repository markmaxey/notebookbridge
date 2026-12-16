Feature: 28.2 Deterministic Flet Web Session Isolation and Wait Hardening

  Scenario: Separate Flet web client connections receive isolated NotebookBridgeUniversalApp sessions
    Given a Flet web session factory built for NotebookBridgeUniversalApp
    When two sequential client pages connect and the first page mutates active view to Compact a Notebook and disconnects
    Then the second client page should initialize on default UseCaseDestination with an active PipelineCoordinator

  Scenario: Background scheduler and dashboard shutdown verification use condition-based waits
    Given a TrayScheduler and PipelineCoordinator WebDashboard lifecycle
    When background execution completes and coordinator shutdown finishes
    Then condition-based synchronization confirms sync completion and closed server state without fixed sleeps

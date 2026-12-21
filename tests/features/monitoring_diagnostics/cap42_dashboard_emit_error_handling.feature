@planned @capability:42 @feature:42.5 @td:TD-011
Feature: Web Dashboard Event Emit Error Handling
  As a NotebookBridge operator using the FastAPI Web Dashboard
  I want network errors during manual event submission to be caught and displayed clearly
  So that failed submissions never cause unhandled promise rejections

  Scenario: Catch fetch rejections in emit-event-form submit handler
    Given the Web Dashboard HTML template returned by get_dashboard_html
    When the #emit-event-form submit handler invokes fetch for /api/v1/events/emit
    Then the fetch call is wrapped in a try...catch block matching hydrateInitialState
    And network rejections update emitFeedbackEl with a user-visible failure message

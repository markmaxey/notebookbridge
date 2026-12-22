@gui @unit
Feature: Iteration 10 GUI app service registration, source library dialogs, and pipeline events
  As a NotebookBridge desktop user
  I want page services, removal dialogs, ledger error warnings, and remote progress events handled accurately
  So that Flet 1.1.4 integrations and error states behave reliably without spurious UI spam

  Scenario: Registering a page service calls ServiceRegistry.register_service without duplicates
    Given a universal app attached to a page with a ServiceRegistry on services
    When a clipboard service is registered twice on the page
    Then the ServiceRegistry receives the service exactly once via register_service

  Scenario: Registering a page service falls back to page._services when page.services is absent
    Given a universal app attached to a page with a ServiceRegistry only on _services
    When a clipboard service is registered on the page
    Then the internal ServiceRegistry receives the service via register_service

  Scenario: Registering a page service appends to a list-backed services container without duplicates
    Given a universal app attached to a page with a list services container
    When a clipboard service is registered twice on the page
    Then the list services container holds the service exactly once

  Scenario: Remove dialog handles empty target_notebooks without zero-count wording
    Given a source library view with selected unlinked sources
    When the remove dialog is created with an empty target_notebooks mapping
    Then the dialog title avoids "0 Linked Notebooks" and disables Confirm Removal

  Scenario: Remove dialog handles single and multiple linked notebooks cleanly
    Given a source library view with selected unlinked sources
    When the remove dialog is created for 1 notebook and for 2 notebooks
    Then the singular dialog targets that notebook and the plural dialog lists both notebooks

  Scenario: Repeated ledger read failures during table rendering aggregate into one status update
    Given a source library view with 3 entries and a failing sync ledger reader
    When the table rows are rendered
    Then the status text reports the aggregated failure for 3 sources in a single update

  Scenario: Forwarded remote events do not treat boolean progress values as integers
    Given a pipeline coordinator forwarding remote events with a boolean progress payload
    When remote events are fetched and forwarded
    Then the event retains type pipeline_progress with its boolean progress intact

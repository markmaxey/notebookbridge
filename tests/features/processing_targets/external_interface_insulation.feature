Feature: 60.1 External Interface Insulation, Dynamic Fallback Selectors & Automated Probe Monitoring

  Scenario: Falling back to secondary DOM selectors when primary NotebookLM web element changes
    Given a Playwright browser context interacting with Google NotebookLM
    When a primary DOM selector fails to match due to UI changes
    Then it should attempt fallback DOM selector patterns before failing

  Scenario: Raising InterfaceDriftError with diagnostic DOM snapshot when all selector fallbacks fail
    Given an updated Google NotebookLM UI where all configured DOM selectors fail
    When executing Playwright interaction steps
    Then it should raise InterfaceDriftError and capture a scrubbed DOM diagnostic snapshot

  Scenario: Nightly CI probe workflow detects upstream selector drift and dispatches notification
    Given the automated nightly canary probe CI workflow
    When executing live interface probe checks against NotebookLM web UI
    Then it should verify selector validity and trigger alert notifications if selector drift occurs

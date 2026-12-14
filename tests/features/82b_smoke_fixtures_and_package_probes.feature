Feature: 26.2b Smoke Fixtures and Published Package Probe Verification

  Scenario: Local HTTP fixture server exposes expected deterministic smoke test files
    Given a running local HTTP fixture server and fixtures directory
    When verifying required smoke fixture assets on disk and server URL
    Then all smoke fixture files should exist and the server URL should use HTTP

  Scenario: Published package probe succeeds in mock mode for the resolved release tag
    Given the published package verification probe targeting repository "markmaxey/notebookbridge"
    When executing verify_published_assets in mock mode for the resolved release tag
    Then the probe should report status "ok" with matching tag and at least 4 available assets

  Scenario: Published package live probe verifies GitHub release assets when opted in
    Given an opt-in live published package probe environment for repository "markmaxey/notebookbridge"
    When querying published GitHub release assets for the resolved release tag
    Then the live probe should report status "ok" and find at least one published asset

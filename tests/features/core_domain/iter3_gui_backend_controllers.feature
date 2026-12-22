Feature: Iteration 3 GUI Backend Controller Bug Fixes
  Verifies real logic, security, and error-handling fixes across the non-visual
  GUI backend controllers, target provider, installer generator, diagnostics
  adapter, help linker, bookmark parser, and web dashboard.

  Scenario: Pipeline document collection skips HTTP URLs and invalid paths safely
    Given a workspace state with a long HTTP URL source and a null-byte local path source
    When PipelineCoordinator collects candidate documents
    Then both sources are collected safely without filesystem errors

  Scenario: Remote ingest rejects malformed or non-dict JSON 200 responses
    Given a remote ingest endpoint returning HTTP 200 with invalid JSON
    When PipelineCoordinator posts a remote ingest request
    Then a ValidationError is raised for invalid JSON
    And a non-dict JSON 200 response also raises a ValidationError

  Scenario: Remote event forwarding ignores bad JSON and deduplicates rewritten progress events
    Given a remote events endpoint returning malformed JSON
    When PipelineCoordinator forwards remote events
    Then no exception is raised
    And duplicate pipeline_progress events in the same batch are forwarded only once

  Scenario: ObsidianTargetProvider upload_document blocks path traversal
    Given an ObsidianTargetProvider rooted at a temporary vault directory
    When upload_document is called with a traversing or absolute notebook identifier
    Then a ValidationError is raised and no file is written outside the vault

  Scenario: DesktopInstallerGenerator sanitizes desktop shortcut newlines
    Given desktop shortcut fields containing embedded CR and LF characters
    When generate_desktop_shortcut is called
    Then no injected desktop entry key line is produced

  Scenario: DesktopInstallerGenerator escapes XML special characters in WiX spec
    Given WiX MSI fields containing ampersands and quotes
    When generate_wix_msi_spec is called
    Then the resulting WiX specification parses as well-formed XML

  Scenario: Diagnostic GUI export blocks path traversal in output_name
    Given a destination directory for diagnostic export
    When export_diagnostics_gui_action is called with a traversing or absolute output_name
    Then a ValidationError is raised

  Scenario: HelpLinker falls back to HTTPS URL when target markdown file is missing
    Given a HelpLinker whose docs directory exists but lacks the requested markdown file
    When get_documentation_url is called for that topic
    Then an HTTPS GitHub fallback URL is returned

  Scenario: BookmarkImporter falls back to root key when Chrome JSON root name is null
    Given a Chrome JSON bookmark payload whose root name is null
    When parse_json_bookmarks is called
    Then the parsed bookmark uses the root key as its folder name

  Scenario: WebDashboard ingest_job publishes pipeline_error for unexpected exceptions
    Given a WebDashboard whose job_executor raises RuntimeError
    When POST /api/v1/jobs/ingest is invoked
    Then the error propagates and a pipeline_error event is published to EventHub

  Scenario: PipelineCoordinator brackets IPv6 host in dashboard_url
    Given a mocked uvicorn dashboard server bound to IPv6 loopback "::1"
    When PipelineCoordinator starts the dashboard server
    Then the returned dashboard_url brackets the IPv6 host

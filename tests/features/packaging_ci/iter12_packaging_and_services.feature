Feature: Packaging and Services Iteration 12 Bug Fixes
  Verify fixes for SBOM override handling, lockfile extra parsing,
  coordinator session isolation, watchlist fallback notebook IDs,
  and JSON cookie extraction.

  Scenario: generate_spdx_sbom honors explicit default-valued overrides on a custom generator
    Given a custom SPDXSBOMGenerator configured with name "custom-app" and version "9.9.9"
    When generate_spdx_sbom is called with explicit project_name "notebookbridge" and the package version
    Then the generated SBOM document name and root package use "notebookbridge" and the package version

  Scenario: export_sbom_json honors explicit default-valued overrides on a custom generator
    Given a custom SPDXSBOMGenerator configured with name "custom-app" and version "9.9.9"
    When export_sbom_json is called with explicit project_name "notebookbridge" and the package version
    Then the exported JSON file uses "notebookbridge" and the package version

  Scenario: SBOM generator handles non-list extra fields in lockfile dependency entries
    Given a temporary project lockfile containing a dependency entry with a string extra field
    When the dependency entries are extracted and the SBOM is generated
    Then extraction returns an empty extras tuple and SBOM generation succeeds

  Scenario: NotebookSyncCoordinator handles workspace_state with sessions set to None
    Given a NotebookSyncCoordinator and a workspace_state whose sessions attribute is None
    When _resolve_isolated_sources is called for notebook "alpha"
    Then it returns an empty list without raising TypeError

  Scenario: WatchlistMonitorService preserves fallback notebook ID when select_notebook returns empty
    Given a WatchlistMonitorService with a gateway whose select_notebook returns whitespace
    When summarize_and_notify runs for a modified watchlist outcome
    Then the artifact and gateway receive a non-empty fallback notebook ID starting with "nb_"

  Scenario: _extract_cookies_from_json skips blank and null cookie entries
    Given a Chromium profile directory with storage_state.json containing valid and invalid cookies
    When _extract_cookies_from_json reads the profile directory
    Then only valid cookies including zero-valued cookies are returned

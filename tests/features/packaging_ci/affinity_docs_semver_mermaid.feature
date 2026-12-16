Feature: 26.5 Affinity Documentation, CLI/GUI Examples, SemVer 2.0.0 & Mermaid Atlas

  Scenario: Verifying CLI and GUI documentation covers all real subcommands and 4 Use Case Destinations with examples
    Given README.md, docs/USER_GUIDE.md, docs/USE_CASES_CLI.md, and docs/USE_CASES_GUI.md
    When auditing documented CLI commands and GUI workspaces against src/notebookbridge/cli/__init__.py and UseCaseDestination
    Then all 13 real CLI subcommands and all 4 GUI UseCaseDestinations should be documented in canonical order with zero phantom commands and zero broken anchors

  Scenario: Verifying HelpLinker topic anchors resolve cleanly to USER_GUIDE.md and USE_CASES_GUI.md sections
    Given HelpLinker configured against the repository docs directory
    When retrieving Markdown content and URLs for every HelpTopic enum member
    Then every HelpTopic should resolve to a non-empty affinity section in docs/USER_GUIDE.md or docs/USE_CASES_GUI.md

  Scenario: Validating all 3rd-party dependencies and consuming target tools are documented accurately
    Given README.md, docs/USER_GUIDE.md, pyproject.toml, and src/notebookbridge/adapters/ocr_engine.py
    When auditing runtime dependencies, OCR preprocessing library references, and consuming target tools
    Then Pillow should be documented accurately without false OpenCV claims and all consuming tools and key dependencies should be listed

  Scenario: Enforcing SemVer 2.0.0 rules and CHANGELOG completeness in sync_version audit
    Given scripts/sync_version.py and CHANGELOG.md
    When running SemVer 2.0.0 validation and historical changelog completeness checks
    Then sync_version.py should accept valid SemVer 2.0.0 strings, reject malformed versions, and verify all release milestones exist in CHANGELOG.md

  Scenario: Validating Capability and Feature affinity Mermaid diagrams with validate-mermaid
    Given docs/architecture/*.md including the Capability-to-Feature affinity Mermaid atlas
    When running validate-mermaid across all architecture Markdown files
    Then every Mermaid diagram should parse with zero syntax errors and zero legacy src/notebooklm references

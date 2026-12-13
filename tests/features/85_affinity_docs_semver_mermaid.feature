Feature: 26.5 Affinity Documentation, CLI/GUI Examples, SemVer 2.0.0 & Mermaid Atlas

  Scenario: Verifying CLI and GUI documentation covers all real subcommands and 6 workspaces with examples
    Given README.md, docs/USER_GUIDE.md, and docs/ACCEPTANCE_TESTING.md
    When auditing documented CLI commands and GUI workspaces against src/notebookbridge/cli/__init__.py and WorkspaceName
    Then all 8 real CLI subcommands and all 6 GUI workspaces should be documented by functional affinity with zero phantom commands

  Scenario: Verifying HelpLinker topic anchors resolve cleanly to USER_GUIDE.md sections
    Given HelpLinker configured against the repository docs directory
    When retrieving Markdown content and URLs for every HelpTopic enum member
    Then every HelpTopic should resolve to a non-empty affinity section in docs/USER_GUIDE.md

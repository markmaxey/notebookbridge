Feature: GUI Documentation & Help Linker
  Scenario: Resolving help topic codes to documentation URLs and Markdown sections
    Given a HelpLinker configured with docs root directory
    When querying documentation URL for topic "SETUP_GATED_AUTH"
    Then it should return a valid file path URL pointing to "docs/USER_GUIDE.md#gated-auth"

  Scenario: Extracting help Markdown content for embedded modal dialogs
    Given a HelpLinker pointing to an existing documentation file
    When reading help Markdown for topic "SYNC_ERRORS"
    Then it should return the section text explaining sync error troubleshooting

  Scenario: Opening help topic triggers system browser launcher function
    Given a HelpLinker with a mock browser opener callback
    When open_help_in_browser is called for topic "OBSIDIAN_EXPORT"
    Then the browser opener callback should be called with the target documentation URL

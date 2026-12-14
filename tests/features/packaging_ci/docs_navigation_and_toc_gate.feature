Feature: 29.1 Folder README Hierarchy, Table of Contents & Third-Party Product Hyperlinks

  Scenario: Every tracked functional directory has a README.md linked from its parent README
    Given the repository workspace root and tracked functional directories excluding IDE metadata
    When running audit_folder_readmes across the repository
    Then every functional directory should contain a README.md file
    And every parent folder README.md should hyperlink to each child folder README.md with a description

  Scenario: Every non-trivial active Markdown document includes a Table of Contents
    Given all active Markdown documents outside docs/archive/ with at least 80 lines or 4 headings
    When running audit_tables_of_contents across the repository
    Then every qualifying active document should include a bulleted Table of Contents section
    And every Table of Contents anchor link should resolve to a heading in that document

  Scenario: First mentions of registered third-party products hyperlink to official homepages
    Given the canonical third-party product homepage registry and active documentation files
    When running audit_third_party_links across active documentation
    Then the first mention of each registered third-party product in an active document should link to its official homepage

  Scenario: Verification script fails cleanly when a folder README, TOC, or relative link is missing
    Given a temporary repository copy missing a folder README.md, missing a TOC on a long document, or containing a broken relative link
    When executing run_all_checks against the temporary repository
    Then the integrity report should fail with descriptive errors identifying each violation

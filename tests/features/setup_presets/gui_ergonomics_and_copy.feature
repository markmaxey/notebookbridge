Feature: Form Ergonomics, Keyboard Submit, Plain-Language Copy, and Safeguards
  As an interactive GUI user
  I want keyboard-friendly form interactions, plain-language error guidance, and safety safeguards
  So that I can operate efficiently with minimal cognitive friction and protected from accidental data loss

  Scenario: Submit forms with Enter, browse Preferences paths, click inline help, and consolidate compaction controls
    Given form views across Update Notebook, Compact a Notebook, Merge Notebooks, and Settings & Tools
    When the user presses Enter in single-line inputs, uses Browse buttons for folders, and opens inline help dialogs
    Then the associated form action executes without requiring mouse clicks
    And path selectors populate valid directories and help dialogs display accessible contextual explanations
    And compaction controls present a streamlined preview and execute interface

  Scenario: Guard invalid merges, undo Clear Staged, confirm Reset Preferences, and show plain-language errors
    Given interactive operations with potential error conditions or destructive effects
    When the user attempts an invalid notebook merge, clears staged sources, resets preferences, or encounters a target failure
    Then merge execution is disabled with clear validation messaging for insufficient sources or name collisions
    And clearing staged items provides a timed Undo notification to restore sources
    And resetting preferences requires confirmation explaining that local notebooks and libraries remain intact
    And errors display plain-language explanations with collapsible technical details

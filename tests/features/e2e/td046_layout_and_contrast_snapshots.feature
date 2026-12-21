Feature: TD-046 Layout and Contrast Snapshot Assertions
  As a NotebookBridge desktop and web user
  I want dark-mode outline contrast, scroll clearance, single error surfaces, path field widths, and Source Library accessibility semantics to remain intact
  So that compact and desktop layouts stay legible, unclipped, and accessible

  Scenario: Dark mode outline and outline_variant meet WCAG contrast and light mode sanity passes
    Given the centralized Material 3 light and dark theme builders and semantic palettes
    When WCAG relative luminance contrast ratios are computed for outline and semantic tokens
    Then dark mode outline meets at least 4.5 to 1 contrast against dark slate surfaces
    And dark mode outline_variant meets at least 3.0 to 1 non-text contrast against dark slate surfaces
    And light mode semantic tokens meet contrast sanity checks with matching scrollbar visibility

  Scenario: Add and Sync Wizard Step 1 and Step 3 provide SPACING_XL bottom scroll clearance
    Given a headless AddSyncWizardView mounted on a desktop Flet session
    When Step 1 and Step 3 screens are built
    Then Step 1 wraps its final candidate list container with SPACING_XL bottom padding inside a scrollable column
    And Step 3 wraps its final Auto-Update Background Schedule card with SPACING_XL bottom padding inside a scrollable column

  Scenario: Add and Sync Wizard renders a single compact error card at 960x640
    Given a headless AddSyncWizardView mounted on a compact 960x640 Flet session
    When a runtime error is recorded through record_error
    Then the wizard displays a single compact error card with zero margin and dense technical details
    And no duplicate error card or secondary error icon surface appears in the wizard tree

  Scenario: Settings and Tools desktop folder path fields are 380px wide and non-wrapping
    Given a headless SettingsToolsView mounted on a desktop Flet session
    When the Setup and Preferences section is inspected across desktop and mobile form factors
    Then desktop folder path fields are 380px wide inside non-wrapping rows
    And switching to mobile resizes folder path fields to 240px and restoring desktop returns them to 380px

  Scenario: Source Library exposes empty-library CTA, pagination controls, and Refresh semantics
    Given a headless SourceLibraryView mounted on a desktop Flet session
    When the library is rendered empty and then populated beyond one page
    Then the empty state shows the Go to Add & Sync Sources button and hides pagination
    And the Refresh Source Library and Reconcile controls are wrapped in Semantics labels
    And populating more than one page reveals pagination controls and advances page indicators accurately

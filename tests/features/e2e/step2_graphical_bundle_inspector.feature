Feature: Step 2 Graphical Two-Column Bundle Inspector

  As a NotebookBridge user reviewing compacted bundles on Step 2
  I want "Inspect Compacted Content" to show the shared two-column BundleInspector
  So that I can browse bundles, file lists, metadata, and file content with Expand/Collapse

  Scenario: Opening Step 2 inspector renders the graphical two-column BundleInspector
    Given the Add & Sync wizard has two compacted bundles built
    When the user opens the Step 2 Compacted Bundle Inspector
    Then the inspector container displays a BundleInspector control with both bundles
    And the inspector shows file metadata and Expand or Collapse support
    And the legacy bundle reader state remains populated

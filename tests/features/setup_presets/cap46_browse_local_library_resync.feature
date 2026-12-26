# Planned — Feature 46.2
@cap46 @feature_46_2 @planned
Feature: Browse Local Library Re-Sync Mode and Metadata Filter Chips

  Background:
    Given the user is on the "Add & Sync Sources" view
    And the "Add New Sources" mode is active by default

  Scenario: Switch between Add New Sources and Browse Local Library modes without losing staged import items
    Given the user has staged 2 new files in "Add New Sources" mode
    When the user switches to the "Browse Local Library" mode
    Then the "Browse Local Library" filter chip bar and shared Bundle Inspector are visible
    And the "Source Library Only (Local Markdown)" checkbox is not shown
    And a read-only note confirms normalized Markdown is already stored in the local Source Library
    When the user switches back to the "Add New Sources" mode
    Then the 2 staged import items remain intact

  Scenario: Filter previously imported bundles by original date range and processed date range chips
    Given the local Source Library contains imported bundles with distinct original and processed timestamps
    When the user switches to the "Browse Local Library" mode
    And the user applies an original date range chip matching earlier documents
    And the user applies a processed date range chip matching recent imports
    Then only bundles matching both the original date range and processed date range are listed
    And the live result count badge reflects the filtered bundle count

  Scenario: Filter previously imported bundles by source origin location and content type chips
    Given the local Source Library contains bundles from "Local Folder", "Web", "Email", "Cloud Drive", and "Media" origins
    And the bundles include "PDF", "Markdown", "Office docs", "Web/HTML", "Audio/Transcripts", and "Mixed Bundle" content types
    When the user switches to the "Browse Local Library" mode
    And the user selects the "Local Folder" and "Web" source origin chips
    And the user narrows the location filter to folder prefix "research/"
    And the user selects the "PDF" and "Markdown" content type chips
    Then only bundles matching origin ("Local Folder" or "Web") and prefix "research/" and content type ("PDF" or "Markdown") are listed
    And the live result count badge matches the visible bundle count

  Scenario: Clear active filter chips and handle empty library vs zero-match empty states
    Given the local Source Library contains no imported bundles
    When the user switches to the "Browse Local Library" mode
    Then a plain-English empty library state is shown with an "Add New Sources" button
    When the user clicks the "Add New Sources" button from the empty state
    Then the view switches to the "Add New Sources" mode
    Given the local Source Library contains 3 imported bundles
    When the user switches to the "Browse Local Library" mode
    And the user selects filter chips that match zero bundles
    Then a plain-English zero-match empty state is shown with a "Clear filters" button
    When the user clicks "Clear filters"
    Then all active filter chips are reset and all 3 bundles are displayed

  Scenario: Select previously imported bundles and re-sync directly to a new destination without re-importing
    Given the local Source Library contains 2 previously imported bundles
    And "AnythingLLM" is configured as an export destination
    When the user switches to the "Browse Local Library" mode
    And the user checks both bundles in the shared Bundle Inspector
    And the user selects "AnythingLLM" as the target destination
    And the user clicks "Sync Selected Bundles"
    Then the selected bundles are routed to the target sync coordinator without re-importing or duplicating local Markdown files
    And the sync completes successfully for the selected bundles

  Scenario: Recover graphically when NotebookLM authentication expires during re-sync with zero CLI hints
    Given the local Source Library contains 1 previously imported bundle
    And the user's "Google NotebookLM" authentication session has expired
    When the user switches to the "Browse Local Library" mode
    And the user checks the bundle in the shared Bundle Inspector
    And the user selects "Google NotebookLM" as the target destination
    And the user clicks "Sync Selected Bundles"
    Then an inline "Sign in to NotebookLM" recovery card is displayed
    And no CLI command hints such as "notebookbridge auth" are shown
    When the user completes sign-in via the recovery card
    Then the pending bundle re-sync resumes automatically and completes successfully

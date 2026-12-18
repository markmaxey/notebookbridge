Feature: 38.1 3-Screen Add and Sync Sources Wizard and Removal of Active Notebook Default
  As a NotebookBridge desktop and web user
  I want a focused 3-screen Add & Sync Sources wizard with no confusing Active Notebook default
  So that I can stage sources, inspect compacted bundles, and pick destinations clearly with Back/Next navigation

  Scenario: Navigate 3-screen Add & Sync Sources wizard with Back/Next and visible scrollbars
    Given the NotebookBridge universal GUI launches onto Add & Sync Sources
    When the user inspects the shell header and steps through Screen 1, Screen 2, and Screen 3 using Back and Next
    Then no "Active Notebook" top bar or "NotebookBridge Sync" default appears anywhere in the shell
    And Screen 1 displays wrapped source-type chips and a sticky bottom footer with live staged count and "Next: Clean & Inspect"
    And Screen 2 gates "Next: Choose Destinations & Sync" behind lossless round-trip verification and displays full inspectable bundle content
    And mutating Screen 1 staged sources invalidates Screen 2 bundles while preserving typed Screen 1 inputs across Back/Next

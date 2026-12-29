@fix @processing_targets @issue_86
Feature: Resilient list_notebooks selectors and plain-English drift warnings
  As a NotebookBridge user exporting to Google NotebookLM
  I want list_notebooks to recognize modern NotebookLM card markup and format drift warnings cleanly
  So that upstream layout updates do not break sync or spam raw selector lists across the UI

  Scenario: list_notebooks resolves modern role-link and data-test-id notebook selectors
    Given PlaywrightNotebookLMGateway pages with role-link, data-test-id, and role-button notebook cards
    When list_notebooks is called on each modern DOM snapshot
    Then each snapshot returns the expected notebook entries without raising InterfaceDriftError

  Scenario: list_notebooks falls back to the active notebook URL when already inside a notebook
    Given a PlaywrightNotebookLMGateway page already open at a notebook detail URL without dashboard cards
    When list_notebooks is called on that active notebook page
    Then it returns the active notebook entry instead of raising InterfaceDriftError

  Scenario: InterfaceDriftError defer reason renders plain English without raw Python list syntax
    Given an InterfaceDriftError for list_notebooks with multiple attempted selectors
    When AddSyncWizardView formats the defer reason for NotebookLM
    Then the message uses plain English and does not contain raw Python selector list syntax

  Scenario: Export warning summary is shown once in the Sync Warning card instead of repeated three times
    Given an AddSyncWizardView configured to export to Disk Only and NotebookLM where NotebookLM raises InterfaceDriftError
    When execute_export runs
    Then the amber Sync Warning card displays the full plain-English warning once while feedback text and status bar show concise pointers

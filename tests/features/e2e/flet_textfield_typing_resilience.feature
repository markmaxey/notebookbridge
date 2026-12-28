@unit @e2e
Feature: Flutter Web Flet TextField Typing Race Resilience
  As a NotebookBridge maintainer running macOS and cross-OS Playwright E2E suites
  I want Flet TextField typing helpers to settle DomTextEditingStrategy, pace keystrokes, and retry on partial drops
  So that slow Flutter Web text channels on macos-15-intel never fail on dropped leading characters

  Scenario: Retry and pace keystrokes when Flutter Web drops leading characters on first attempt
    Given a simulated Flutter Web Page where the first unpaced or unsettled typing attempt drops leading characters
    When the shared Flet TextField typing helper enters "Cloud Arch Compacted E2E" with a custom radio-safe focus callback
    Then keyboard.type uses positive keystroke delay, retries after clearing the partial value, and persists "Cloud Arch Compacted E2E"
    And _type_compact_name_field delegates typing to the shared resilient helper rather than bare single-shot keyboard.type

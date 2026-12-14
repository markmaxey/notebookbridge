Feature: Feature 14.1 Audio Overview Generation & Custom Host Profile Adapter
  As a NotebookBridge user or automated pipeline
  I want to trigger Audio Overview generation with custom host profiles in NotebookLM
  So that I can synthesize consolidated sources into tailored podcast overviews.

  Scenario: Trigger Audio Overview generation with custom host profile parameters
    Given a target notebook "Bible Research" with consolidated sources in NotebookLM
    And a custom podcast host profile with focus prompt "Focus on theological themes" and tone "engaging"
    When the system requests Audio Overview generation using the custom host profile
    Then the Playwright gateway applies the host profile prompt and triggers audio generation
    And the audio generation status is tracked as "in_progress" in session checkpointing
    And the generation completes successfully returning an Audio Overview artifact handle

  Scenario: PlaywrightGateway exposes trigger_audio_overview method
    Given the PlaywrightGateway class
    When checking Audio Overview adapter capabilities
    Then PlaywrightGateway should define trigger_audio_overview

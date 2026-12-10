Feature: NotebookBridge Presets Library & Virality Share Engine

  Scenario: Retrieve built-in presets from library
    Given a PresetLibrary instance
    When requesting all available presets
    Then the preset list should contain "academic_research", "tech_doc_digest", "finance_earnings", "podcast_prep", and "legal_discovery"
    And getting preset "academic_research" should return target provider "notebooklm" and max bundle bytes 10485760

  Scenario: Register a new custom preset in library
    Given a PresetLibrary instance
    When registering a custom preset named "data_science" with max bundle bytes 20971520 and provider "notebooklm"
    Then preset "data_science" should be present in the preset list
    And getting preset "data_science" should return max bundle bytes 20971520

  Scenario: Export and import preset configuration via JSON
    Given a PresetLibrary instance
    And a custom preset named "bio_tech" registered in library
    When exporting preset "bio_tech" to a JSON file
    And importing the preset from the JSON file into a new PresetLibrary instance
    Then the new PresetLibrary instance should contain preset "bio_tech"

  Scenario: Generate and decode share links for virality engine
    Given a ViralityShareEngine instance
    And a preset configuration for "academic_research"
    When generating a share link with base URL "https://notebookbridge.com/share"
    Then the generated share link should start with "https://notebookbridge.com/share?data="
    When decoding the generated share link
    Then the decoded configuration should match preset "academic_research"

  Scenario: Generate custom URI scheme share link and decode
    Given a ViralityShareEngine instance
    And a preset configuration for "podcast_prep"
    When generating a share link with base URL "notebookbridge://preset"
    Then the generated share link should start with "notebookbridge://preset?data="
    When decoding the generated share link
    Then the decoded configuration should match preset "podcast_prep"

  Scenario: Generate social share snippets for a preset
    Given a ViralityShareEngine instance
    When generating social share snippets for preset "tech_doc_digest" with share URL "https://notebookbridge.com/share?data=test"
    Then the social share snippets should include "markdown", "html", "tweet", and "badge"
    And the badge snippet should contain "Powered by NotebookBridge"

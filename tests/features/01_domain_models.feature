Feature: Core Domain Models & Value Objects
  Scenario: Computing SHA-256 ContentHash from payload
    Given a raw document payload "NotebookLM research document payload"
    When the content hash is generated
    Then the hash value should be 64 hexadecimal characters long
    And identical payloads should yield identical content hashes

  Scenario: Validating gated registration profile emails
    Given a profile with name "Mark Maxey" and invalid email "not-an-email"
    When the GatedRegistrationProfile is instantiated
    Then a ValidationError should be raised

  Scenario: Validating gated registration profile with valid email
    Given a profile with name "Mark Maxey" and valid email "markmaxey@verizon.net"
    When the GatedRegistrationProfile is instantiated
    Then the profile name should be "Mark Maxey"
    And the profile email should be "markmaxey@verizon.net"

  Scenario: Creating a SourceDocument with metadata and content hash
    Given a source document titled "Architecture Overview" with content "This document describes the NotebookLM system architecture."
    When the source document is created
    Then it should have a non-empty content hash
    And the word count should be 7

  Scenario: Instantiating ConsolidatedSource and Notebook models
    Given a consolidated source titled "Bundle 1" with content "Hello world from bundle"
    And a notebook titled "Bible" containing that consolidated source
    When the notebook is accessed
    Then the notebook name should be "Bible"
    And the notebook should contain 1 source

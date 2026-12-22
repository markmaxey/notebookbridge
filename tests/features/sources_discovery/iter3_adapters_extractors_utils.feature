Feature: Iteration 3 Adapters, Extractors, and Utils Bug Fixes
  Verify resource cleanup, path traversal rejection, URL scheme validation,
  MIME charset decoding, metadata preservation, and preset JSON validation.

  Scenario: DynamicWebScraper close releases browser and playwright when page close fails
    Given a DynamicWebScraper whose page close raises a runtime error
    When I close the DynamicWebScraper
    Then the browser and playwright resources are still released and cleared

  Scenario: PlaywrightNotebookLMGateway rejects path traversal artifact IDs
    Given a PlaywrightNotebookLMGateway with a traversal artifact ID
    When I attempt to download audio and transcript for the artifact
    Then a ValidationError is raised mentioning invalid artifact_id

  Scenario: GmailAttachmentScraper disconnects newly created client on login failure
    Given a GmailAttachmentScraper whose IMAP server rejects login
    When I attempt to connect to the IMAP server
    Then GmailAuthenticationError is raised and the client is disconnected

  Scenario: GmailAttachmentScraper decodes non-UTF8 text attachments using declared charset
    Given a raw MIME email containing a latin-1 text attachment
    When I parse the raw MIME email
    Then the decoded text attachment preserves the accented character

  Scenario: MediaTranscriptExtractor rejects non-HTTP URL schemes in caption fetch
    When I call MediaTranscriptExtractor fetch with a file scheme URL
    Then a ValueError is raised rejecting the URL scheme

  Scenario: TextParser and HTMLParserStrategy preserve ContextMetadata fields when updating title
    Given a ContextMetadata instance with provenance fields and an empty title
    When I parse markdown and HTML content with that metadata
    Then both parsed documents keep all provenance fields alongside their extracted titles

  Scenario: PresetLibrary rejects non-object JSON when importing a preset
    Given a preset JSON file containing a JSON array
    When I import the preset JSON file
    Then a ValueError is raised indicating a JSON object is required

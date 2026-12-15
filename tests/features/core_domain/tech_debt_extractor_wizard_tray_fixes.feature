Feature: 30.4 Extractor, Zero-PII Wizard and TrayScheduler Hardening

  Scenario: HTMLParserStrategy falls back to BeautifulSoup plain text when markdown cleaning is empty
    Given a short HTML snippet whose boilerplate cleaning returns an empty string
    When HTMLParserStrategy parses the snippet
    Then it returns a non-empty SourceDocument containing the BeautifulSoup extracted plain text

  Scenario: DOCX body paragraphs preceding headings do not populate first_heading metadata
    Given a DOCX document that starts with a normal body paragraph followed by a Heading 1
    When DOCXParserStrategy parses the document
    Then first_heading metadata resolves to the Heading 1 text rather than the body paragraph

  Scenario: Zero-PII wizard config generation explicitly scrubs secondary_email
    Given a SetupWizardController with a populated secondary_email address
    When generate_zero_pii_config is called
    Then secondary_email is scrubbed to empty and omitted from the exported profile

  Scenario: TrayScheduler waits on condition Event with pause awareness instead of polling sleep
    Given a TrayScheduler running with a configured interval
    When the scheduler waits between cycles, pauses, and stops
    Then it blocks on Event.wait without tight polling sleeps and shuts down immediately on stop

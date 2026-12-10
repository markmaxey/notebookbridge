Feature: Base Document Parsing Strategies and Text/HTML Extraction
  Scenario: Parsing a plain text file into a SourceDocument
    Given a plain text file containing Markdown header and article paragraphs
    When parsed with TextParser
    Then the returned SourceDocument should contain the clean text payload and title metadata

  Scenario: Parsing an HTML string into a SourceDocument using HTMLParserStrategy
    Given an HTML document string with article title, body, and script tags
    When parsed with HTMLParserStrategy
    Then the returned SourceDocument should contain extracted article body text without script tags

  Scenario: Attempting to parse with unsupported format hint raises UnsupportedFormatError
    Given a file content buffer with format hint "unsupported_ext_xyz"
    When checking format support on TextParser
    Then it should return False

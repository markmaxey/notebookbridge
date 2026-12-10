Feature: PDF Extraction, Composite Parser Dispatch, and Artifact Sanitization
  Scenario: Parsing a PDF document using PDFParser
    Given a PDF document with multiple pages of text
    When parsed with PDFParser
    Then the resulting SourceDocument should contain text from all pages

  Scenario: Composite document parser auto-detects file format from file path extension
    Given a file path ending in ".docx"
    When parsing via CompositeDocumentParser
    Then it should select DocxParser and parse successfully

  Scenario: Attempting to parse unknown file format via Composite parser raises UnsupportedFormatError
    Given a file buffer with extension ".unknown_format"
    When parsing via CompositeDocumentParser
    Then it should raise UnsupportedFormatError

  Scenario: Parsing text with embedded base64 data URIs and control characters sanitizes content
    Given a raw document containing base64 data URIs "data:image/png;base64,iVBORw0K..." and null control chars
    When parsed through any parser strategy
    Then the returned SourceDocument content should have non-printable control chars and large base64 data URIs stripped

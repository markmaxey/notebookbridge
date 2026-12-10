Feature: Office Document Extraction (DOCX, PPTX, XLSX)
  Scenario: Parsing a Word DOCX document into Markdown headings and paragraphs
    Given a Word document (.docx) containing a title, heading, and body text
    When parsed with DocxParser
    Then the resulting SourceDocument should contain formatted headings and body text

  Scenario: Parsing a PowerPoint PPTX presentation into ordered slide content
    Given a PowerPoint presentation (.pptx) with two slides containing slide titles and bullet points
    When parsed with PptxParser
    Then the resulting SourceDocument content should include slide numbers and slide bullet points

  Scenario: Parsing an Excel XLSX workbook into Markdown tables per worksheet
    Given an Excel workbook (.xlsx) with sheets "Sheet1" and "Summary" containing tabular data
    When parsed with XlsxParser
    Then the resulting SourceDocument content should include Markdown tables with sheet titles

  Scenario: Handling corrupted Office document bytes raises DocumentCorruptedError
    Given corrupted binary content for a DOCX file
    When parsing with DocxParser
    Then it should raise DocumentCorruptedError

  Scenario: Office parsers handle file paths, format hints, corrupted files, and special shapes
    Given office document files saved on disk and corrupted content for PPTX and XLSX
    When parsing file paths, format hints, corrupted streams, and PPTX table shapes
    Then all Office parser operations and exception handling should function correctly

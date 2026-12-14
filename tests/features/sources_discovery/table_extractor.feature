Feature: Markdown Table Converter and HTML Table Extraction
  As a NotebookLM content processor
  I want to convert tabular data matrix to GFM Markdown tables and parse HTML tables
  So that structured tables are clean and readable in markdown

  Scenario: Converting matrix data to GFM Markdown table
    Given headers ["Name", "Role", "Department"] and matrix rows
    When converting matrix to markdown
    Then the formatted output should be a valid GFM Markdown table with headers and rows

  Scenario: Extracting HTML table elements to GFM Markdown strings
    Given an HTML document containing table elements
    When extracting HTML tables
    Then it should return a list of GFM Markdown formatted table strings

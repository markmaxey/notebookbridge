Feature: Git-Optimal Multi-Format Test Corpus
  As a developer and CI engineer
  I want test fixtures generated dynamically in Python rather than committed as large binary blobs in Git
  So that repository clone size stays minimal while full multi-format test coverage is preserved

  Scenario: Deterministic Python builders generate valid PDF, scanned OCR, DOCX, XLSX, and WAV inputs alongside Git text snapshots
    Given lightweight text and DOM snapshots tracked in the Git repository
    When test execution requests binary test corpus inputs
    Then deterministic Python builders synthesize valid PDF, scanned OCR PDF, DOCX, XLSX, and WAV files into temporary directories
    And the generated binary artifacts validate cleanly against parser and OCR test suites across all supported operating systems

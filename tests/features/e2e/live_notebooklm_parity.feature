Feature: Live Google NotebookLM Extraction Parity Suite
  As a QA engineer
  I want to measure extraction parity between NotebookBridge and Google NotebookLM
  So that document parsing fidelity gaps are detected and reported quantitatively

  Scenario: Compute parity metrics and ASCII report table against synthetic text pairs
    Given synthetic NotebookBridge and NotebookLM text pairs covering near-match, partial extraction, empty extraction, and Unicode/Arabic text
    When parity metrics are computed for each pair and formatted into a report table
    Then statuses match PASS, WARN, and FAIL thresholds with missing phrases reported and ASCII-only output

  @live
  Scenario: Compare NotebookBridge extraction parity against live Google NotebookLM on high-ROI corpus files
    Given an opt-in live NotebookLM parity environment with cached external corpus files
    When each high-ROI corpus file is uploaded to a temporary NotebookLM notebook and parsed by NotebookBridge
    Then an ASCII parity metrics table is printed and temporary remote sources are cleaned up

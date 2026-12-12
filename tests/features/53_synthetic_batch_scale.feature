Feature: Synthetic Multi-Format Offline Batch Scale Test Suite
  As a system engineer
  I want to process a high-capacity batch of synthetic multi-format documents offline
  So that I can verify throughput, SHA-256 deduplication, error quarantining, and performance budget compliance without live network dependencies.

  @batch_scale
  Scenario: Processing high-capacity multi-format synthetic document batch
    Given a synthetic batch of 50 multi-format files including PDF, DOCX, XLSX, HTML, and audio stubs
    When the offline batch ingestion pipeline processes all synthetic documents
    Then all valid documents are parsed into source documents
    And SHA-256 deduplication correctly filters duplicate content
    And corrupted files are safely quarantined without crashing the pipeline

  @batch_scale
  Scenario: Enforcing batch performance budget under 5 seconds
    Given a synthetic batch of 50 multi-format files including PDF, DOCX, XLSX, HTML, and audio stubs
    When the offline batch ingestion pipeline processes all synthetic documents
    Then the total execution time is under 5.0 seconds

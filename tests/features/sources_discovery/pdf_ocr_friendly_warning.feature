Feature: Friendly Scanned PDF OCR Fallback Warning Copy

  As a NotebookBridge user importing a scanned PDF without OCR installed
  I want a plain-English warning explaining that I can still sync the raw PDF
  So that I am not confused by opaque OCR fallback jargon

  Scenario: Scanned PDF page without OCR engine emits plain-English guidance
    Given a scanned PDF page with images and no selectable text
    And no OCR engine is available
    When PDF extraction runs on that page
    Then the fidelity warning uses plain-English scanned PDF guidance
    And does not emit opaque "OCR fallback unavailable or failed" wording

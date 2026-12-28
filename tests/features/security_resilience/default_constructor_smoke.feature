Feature: Default Constructor and Missing Binary Smoke Checks
  As a NotebookBridge maintainer
  I want fast smoke tests exercising real default adapter constructors without bypassing them via mocks
  So that unconfigured startup paths and missing optional Windows binaries fail gracefully

  Scenario: Real default PlaywrightNotebookLMGateway handles unauthenticated redirect cleanly
    Given a real PlaywrightNotebookLMGateway constructed with default arguments
    When authenticate encounters a redirected unauthenticated Google login page
    Then authenticate returns False or raises a recoverable auth error without crashing

  Scenario: Real default OCREngineAdapter degrades cleanly when Tesseract binary is unavailable
    Given a real OCREngineAdapter constructed with default arguments where is_available is False
    When extract_text is called on a sample image file
    Then OCREngineUnavailableError is raised and classified as recoverable

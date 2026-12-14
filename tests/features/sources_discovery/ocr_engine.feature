Feature: Bundled Tesseract OCR and OpenCV Engine
  Scenario: Checking OCR engine availability
    Given an OCREngineAdapter instance
    When checking system availability via is_available
    Then it should return a boolean status indicating whether pytesseract binary is reachable

  Scenario: Preprocessing image bytes with grayscale and binarization
    Given a raw image containing sample text image bytes
    When preprocessed through OCREngineAdapter with binarization enabled
    Then it should return cleaned image bytes

  Scenario: Extracting scanned text into a SourceDocument
    Given an image file with readable printed text
    When text is extracted via extract_to_source_document
    Then the resulting SourceDocument should contain the extracted text and image metadata

  Scenario: Attempting OCR extraction when engine is unavailable raises OCREngineUnavailableError
    Given an OCREngineAdapter configured to simulate missing Tesseract binary
    When extract_text is called
    Then it should raise OCREngineUnavailableError

  Scenario: Sanitizing raw OCR text output with non-printable characters
    Given raw text with non-printable characters
    When OCR text is sanitized
    Then non-printable ASCII control codes should be removed

  Scenario: Handling PyTesseract extraction errors as OCRExtractionError
    Given an available OCREngineAdapter with mock PyTesseract throwing an internal error
    When extract_text is executed
    Then it should raise OCRExtractionError

  Scenario: Default metadata generation when extracting to SourceDocument
    Given image bytes and no provided ContextMetadata
    When extract_to_source_document is called without metadata
    Then it should create a SourceDocument with default title and URL

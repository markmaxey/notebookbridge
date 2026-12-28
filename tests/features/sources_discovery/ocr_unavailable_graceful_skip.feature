Feature: Graceful Skip When OCR Engine Is Unavailable
  As a NotebookBridge desktop user
  I want image files to be skipped gracefully when Tesseract OCR is unavailable
  So that scanning folders or images does not trigger an Unexpected Operation Error modal

  Scenario: Scanning a mixed folder with an image when Tesseract OCR is unavailable skips the image gracefully
    Given a local folder containing a valid Markdown document and a PNG image with OCR unavailable
    When the user scans the local folder in Add and Sync Sources
    Then the valid Markdown document is staged as a candidate source
    And no global error banner is recorded on workspace state
    And the Screen 1 skipped files banner displays a plain-English OCR unavailable reason with retry disabled

  Scenario: Mixed browser confirmation on a single image when Tesseract OCR is unavailable surfaces the skipped banner without crashing
    Given a Screen 1 wizard with a JPEG image selected and OCR unavailable
    When the user confirms the JPEG image via the mixed browser callback
    Then no global error banner is recorded on workspace state
    And the Screen 1 skipped files banner displays a plain-English OCR unavailable reason with retry disabled

  Scenario: FriendlyErrorTranslator resolves exception subclasses via MRO instead of Unexpected Operation Error
    Given exception subclasses including OCREngineUnavailableError, OCRExtractionError, WebhookDispatchError, GmailAuthenticationError, and IMAPConnectionError
    When FriendlyErrorTranslator translates each exception subclass
    Then none of the translated reports should fall back to Unexpected Operation Error
    And OCREngineUnavailableError should provide plain-English OCR guidance without CLI hints
    And each adapter subclass should inherit its parent catalog title

  Scenario: Mixed browser confirmation on a folder with supported files, a subfolder, and an un-OCRable image stages all supported files and skips the image
    Given a local folder containing a supported Markdown file, a subfolder with supported documents, and a PNG image with OCR unavailable
    When the user confirms the folder via the mixed browser with Include subfolders enabled
    Then all supported files including those inside the subfolder are staged as candidate sources
    And no global error banner is recorded on workspace state
    And the Screen 1 skipped files banner displays a plain-English OCR unavailable reason with retry disabled

  Scenario: Mixed browser confirmation respects Include subfolders when disabled
    Given a local folder containing a supported Markdown file, a subfolder with supported documents, and a PNG image with OCR unavailable
    When the user confirms the folder via the mixed browser with Include subfolders disabled
    Then only top-level supported files are staged as candidate sources
    And no global error banner is recorded on workspace state

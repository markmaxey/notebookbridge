Feature: Live Playwright Graceful Skip When OCR Engine Is Unavailable
  As a NotebookBridge desktop user
  I want scanning a folder containing images when Tesseract OCR is missing to skip gracefully in the live UI
  So that no Unexpected Operation Error banner appears and sibling files still stage cleanly

  Scenario: Scanning a mixed folder with a PNG image when OCR is unavailable renders the skipped files card in Chromium
    Given a live Flet Add and Sync Sources session with OCR unavailable and a folder containing Markdown and PNG files
    When the user scans the folder path in Chromium and expands the skipped files banner
    Then the Markdown source is staged without any Unexpected Operation Error banner
    And the expanded skipped banner shows the plain-English OCR unavailable reason with retry disabled

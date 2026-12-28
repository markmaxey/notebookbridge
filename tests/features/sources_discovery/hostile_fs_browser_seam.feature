Feature: Hostile Filesystem Browser-to-Wizard Seam Smoke Test
  As a NotebookBridge maintainer
  I want the MixedFilesystemBrowserDialog.confirm() to _on_mixed_browser_confirmed() seam tested against a hostile filesystem corpus
  So that macOS junk files, cloud placeholders, missing OCR binaries, and nested subfolders never crash or break staging

  Scenario: Confirming a hostile filesystem corpus through MixedFilesystemBrowserDialog stages valid files and skips bad ones gracefully
    Given a hostile filesystem folder containing __MACOSX, ._ junk, a OneDrive placeholder, an image without Tesseract, a subfolder note, and a valid markdown file
    And a MixedFilesystemBrowserDialog wired directly to AddSyncWizardView._on_mixed_browser_confirmed
    When the user selects the hostile folder and confirms the browser dialog
    Then the valid files are staged without crashing
    And no __MACOSX or ._ junk files are staged
    And skipped unreadable or placeholder items are reported cleanly without raising

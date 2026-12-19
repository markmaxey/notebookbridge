Feature: Single-Select Source Gathering, OneDrive/OCR Parsing, Bookmarks & Background URL Crawls
  As a researcher on Screen 1 of Add & Sync Sources
  I want a clean single-select source switcher with auto-scanning, OneDrive placeholder detection, OCR fallback, unselected nested bookmarks, and non-blocking URL crawls
  So that I can gather clean sources without clutter, silent 0-byte files, or misleading network OK messages

  Scenario: Switch single-select source panels while staging local files, OneDrive placeholders, and OCR PDFs with progress
    Given the Add & Sync Sources Screen 1 wizard is mounted with zero staged items
    When the user switches between single-select source pills and stages local files including a 0-text scanned PDF and an un-hydrated OneDrive placeholder
    Then only one source panel is expanded at a time while staged items accumulate additively
    And scanned PDFs extract text via automatic OCR fallback while cloud-only placeholders display a clear skip warning and Download & Retry option

  Scenario: Run non-blocking background URL crawls with enforced robots policy and plain-English network error banners
    Given the user selects the URL panel without any robots.txt override toggle
    When the user crawls an unreachable domain, HTTP 403/404/429/500 endpoint, or robots-disallowed URL in the background
    Then the UI shows live fetched page progress and a Cancel button while in flight
    And failed crawls never display an OK banner and instead render a plain-English error with cause and next step

  Scenario: Import nested browser bookmarks unselected by default and crawl staged URLs at Depth 0
    Given a nested Netscape HTML or Chrome JSON bookmark export file
    When the user imports bookmarks in the GUI and toggles a parent folder checkbox
    Then all bookmarks start unselected by default and recursive folder toggling updates child folders cleanly
    And staging selected bookmarks crawls only those bookmarked URLs at Depth 0 unless link-following is enabled

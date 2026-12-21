Feature: TD-046 Live Playwright Geometry Verification
  As a NotebookBridge desktop and web user
  I want rendered bounding-box geometry for TD-046 UI polish fixes to be verified in live Chromium
  So that error cards, scroll clearance, and folder path inputs remain unclipped and usable at 960x640 and 1280x720

  Scenario: Add and Sync Wizard renders a single compact error card inside 960x640 viewport
    Given the live Flet desktop web application is opened at 960x640
    And the user is on the Add and Sync Sources wizard Step 1
    When the user scans a nonexistent local source path to trigger an error state
    Then a single error card with an accessible Technical Details expansion tile is rendered
    And the error card and Technical Details tile have non-zero bounding boxes inside the viewport
    And expanding Technical Details reveals the error detail text inside the viewport

  Scenario: Add and Sync Wizard Step 1 and Step 3 bottom controls have scroll clearance at 960x640
    Given the live Flet desktop web application is opened at 960x640
    And the user is on the Add and Sync Sources wizard Step 1
    When the user scans the sample sources directory on Step 1
    Then scrolling Step 1 brings the bottom candidate controls into view with positive clearance above the sticky footer
    When the user verifies bundles on Step 2 and proceeds to Step 3
    Then scrolling Step 3 brings the Auto-Update Background Schedule button into view with positive clearance above the sticky footer

  Scenario: Settings and Tools folder path fields remain wide and interactive at 1280x720 and 960x640
    Given the live Flet desktop web application is opened at 1280x720
    When the user navigates to Settings and Tools
    Then all three folder path fields render inside the viewport with desktop width at least 300px
    When the viewport is resized to 960x640
    Then all three folder path fields render inside the viewport with width at least 200px
    And the Workspace Folder field remains editable via real keyboard input

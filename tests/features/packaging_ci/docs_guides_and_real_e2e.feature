Feature: 38.4 Real-Input Playwright E2E Gates and Documentation Refresh
  As a NotebookBridge maintainer and user
  I want real Playwright keyboard/bounding-box/screenshot checks and synchronized user and target guides
  So that rendered layout regressions are caught automatically and users have accurate step-by-step push/pull documentation

  Scenario: Verify real-input Playwright screenshots and user/target import-export documentation
    Given the Playwright E2E helper suite, HelpLinker mappings, and repository user documentation
    When E2E tests type real inputs, assert bounding-box containment, capture desktop/mobile screenshots, and verify documentation anchors
    Then flet_helpers bans forced JS click bypasses and verifies real input persistence and viewport containment
    And README.md, docs/USER_GUIDE.md, docs/USE_CASES_GUI.md, and docs/TARGET_IMPORT_EXPORT_GUIDE.md document the 3-screen wizard and push/pull flows for all 4 targets
    And HelpLinker resolves Add & Sync Sources topics and legacy aliases without broken links

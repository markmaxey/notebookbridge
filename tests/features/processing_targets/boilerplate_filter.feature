Feature: Automated Web Boilerplate & Noise Scrubber
  Scenario: Stripping web page layout clutter and preserving core content
    Given a raw web HTML string with navbars, cookie banners, and article text
    When the BoilerplateFilter cleans the HTML payload
    Then the resulting text should contain the core article paragraphs
    And the navigation menus and cookie banners should be completely removed

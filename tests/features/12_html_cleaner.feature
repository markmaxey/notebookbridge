Feature: HTML Content Cleaning and RSS Feed Discovery
  Scenario: Extracting clean markdown text from raw HTML payload
    Given a raw HTML payload containing headers, article text, and footer ads
    When cleaning the HTML to markdown
    Then the resulting text should contain the article body and exclude header nav and ads

  Scenario: Auto-discovering RSS feed URLs from HTML head
    Given an HTML document with RSS and Atom link tags in the head
    When scanning for RSS feeds with base URL "https://example.com/blog/"
    Then it should return a list containing absolute feed URLs

Feature: Dynamic Web Scraper with Ethical Crawl Policy
  Scenario: Scraping a web page allowed by ethical policy
    Given a DynamicWebScraper configured with an EthicalCrawlingPolicy and mock page
    When scraping URL "https://example.com/posts/article-1"
    Then it should return a SourceDocument containing cleaned article text

  Scenario: Rejecting invalid or disallowed URLs
    Given a DynamicWebScraper configured with an EthicalCrawlingPolicy
    When attempting to scrape invalid URL "ftp://invalid-url"
    Then a ValidationError should be raised

  Scenario: Discovering RSS feeds from a web page
    Given a DynamicWebScraper configured with an EthicalCrawlingPolicy and mock page
    When discovering feeds for URL "https://example.com/posts/article-1"
    Then it should return a list of discovered feed URLs

  Scenario: Cleaning up browser resources via context manager or close
    Given a DynamicWebScraper configured with mock page and browser components
    When using the scraper within a context manager block
    Then the page, browser, and playwright resources should be closed

  Scenario: Handling page navigation timeouts or network failures
    Given a DynamicWebScraper configured with a mock page that raises a timeout error on navigation
    When attempting to scrape URL "https://example.com/timeout-page"
    Then a ValidationError should be raised

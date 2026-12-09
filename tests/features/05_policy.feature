Feature: Ethical Crawling & Rate Throttling Policy

  Scenario: Enforcing polite default crawl delay for web targets
    Given an EthicalCrawlingPolicy configured with default delay 2.0 seconds
    When querying the crawl delay for target URL "http://example.com"
    Then the delay returned should be at least 2.0 seconds

  Scenario: Custom User-Agent header generation
    Given an EthicalCrawlingPolicy with user agent "NotebookLM-TestBot/1.0"
    When headers are requested from the policy
    Then the headers should include User-Agent "NotebookLM-TestBot/1.0"

  Scenario: Validation of non-negative crawl delay
    Given an invalid default crawl delay -1.0 seconds
    When an EthicalCrawlingPolicy is initialized with the invalid delay
    Then a ValidationError should be raised for invalid crawl delay

  Scenario: Checking URL fetch permission with robots.txt policy
    Given an EthicalCrawlingPolicy configured with default delay 1.5 seconds
    When checking fetch permission for target URL "http://example.com/allowed-page"
    Then the fetch permission should be true

  Scenario: Handling invalid URL format for crawl delay
    Given an EthicalCrawlingPolicy configured with default delay 2.0 seconds
    When querying the crawl delay for invalid URL "not-a-valid-url"
    Then a ValidationError should be raised for invalid URL

  Scenario: Handling invalid URL format for fetch permission
    Given an EthicalCrawlingPolicy configured with default delay 2.0 seconds
    When checking fetch permission for target URL "not-a-valid-url"
    Then the fetch permission should be false

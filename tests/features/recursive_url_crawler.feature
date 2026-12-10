Feature: 12.1 Recursive Document URL Link Scraper
  As a document ingestion service
  I want to recursively crawl linked web documents with depth and domain limits
  So that connected documents are extracted safely without infinite loops

  Scenario: Recursive crawling within max depth and max pages limits
    Given a network of interlinked document pages
    And a RecursiveUrlCrawler with max_depth 2 and max_pages_per_domain 10
    When crawling starting from seed URL "http://example.com/start"
    Then it should return a list of SourceDocument objects up to depth 2
    And all extracted documents should belong to the crawled pages

  Scenario: Preventing infinite loop cycles when pages link back to each other
    Given a circular link structure where Page A links to Page B and Page B links to Page A
    And a RecursiveUrlCrawler with max_depth 5 and max_pages_per_domain 10
    When crawling starting from seed URL "http://example.com/pageA"
    Then the crawler should terminate without infinite loop
    And exactly 2 unique SourceDocument objects should be returned

  Scenario: Enforcing max pages per domain limit
    Given a domain with 15 interlinked pages
    And a RecursiveUrlCrawler with max_depth 5 and max_pages_per_domain 3
    When crawling starting from seed URL "http://example.com/page1"
    Then no more than 3 SourceDocument objects should be returned for "example.com"

  Scenario: URL normalization and canonicalization during link extraction
    Given raw HTML content containing relative, fragment, and query parameter links
    When normalizing and extracting embedded anchor links for base URL "http://EXAMPLE.com:80/docs/index.html"
    Then all extracted URLs should be canonicalized and deduplicated

  Scenario: Invalid crawler configuration parameters raise validation error
    Given an attempt to initialize RecursiveUrlCrawler with invalid max_depth -1
    Then a ValidationError should be raised

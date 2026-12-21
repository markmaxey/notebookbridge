@planned @capability:42 @feature:42.3 @td:TD-006 @td:TD-013
Feature: Ethical Crawl Delay Throttling
  As a NotebookBridge user scraping dynamic web pages
  I want DynamicWebScraper to enforce per-domain crawl delays from EthicalCrawlingPolicy
  So that consecutive requests respect rate limits without blocking cancellation or slowing tests

  Scenario: Wait the remaining crawl delay before consecutive navigations to the same domain
    Given a DynamicWebScraper configured with a crawl delay of 2.0 seconds and an injectable clock and waiter
    When scrape_url is called twice for URLs on the same domain 0.5 seconds apart
    Then the waiter is invoked for approximately 1.5 seconds before the second navigation

  Scenario: Do not delay consecutive navigations across different domains
    Given a DynamicWebScraper configured with a crawl delay of 2.0 seconds and an injectable clock and waiter
    When scrape_url is called for two URLs on distinct domains back to back
    Then the waiter is not invoked for the second navigation

  Scenario: Enforce crawl delay throttling in discover_feeds before navigating
    Given a DynamicWebScraper configured with a crawl delay of 2.0 seconds and an injectable clock and waiter
    When scrape_url is followed immediately by discover_feeds on the same domain
    Then the waiter is invoked for the remaining delay before discover_feeds navigates

  Scenario: Document EthicalCrawlingPolicy parser cache ownership
    Given the EthicalCrawlingPolicy class docstring and _parser_cache field comment
    When the policy module documentation is inspected
    Then it notes that robots.txt parser caching is populated downstream by web scrapers

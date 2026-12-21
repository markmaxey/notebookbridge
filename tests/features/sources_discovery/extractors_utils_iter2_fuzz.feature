Feature: Iteration 2 Extractor and Utility Fuzz Regressions

  Scenario: BoilerplateFilter preserves legitimate content classes containing ad substring
    Given HTML containing legitimate thread-content, read-more, and lead-paragraph divs alongside an ad-banner div
    When BoilerplateFilter cleans the fuzz HTML payload
    Then the legitimate article text should be preserved and ad-banner text should be removed

  Scenario: BoilerplateFilter honors an explicitly empty noise_tags list
    Given HTML containing a nav element and a paragraph
    When BoilerplateFilter cleans the HTML with noise_tags set to an empty list
    Then the nav element text should be preserved

  Scenario: TableExtractor isolates nested tables from the outer table structure
    Given HTML with an outer table containing a nested inner table
    When TableExtractor extracts HTML tables from the nested HTML
    Then the outer table should keep only its direct headers and rows and the inner table should be extracted separately

  Scenario: canonicalize_url returns empty string for malformed base URL and invalid port
    When canonicalize_url is called with a malformed IPv6 base URL
    Then it should return an empty string
    And canonicalize_url with an out-of-range port should return an empty string

  Scenario: extract_anchor_links ignores whitespace-prefixed fragment links
    Given HTML containing a whitespace-prefixed fragment link and a valid link
    When extract_anchor_links runs with base URL "https://example.com/page"
    Then only the valid link should be returned without leaking the base URL

  Scenario: RecursiveUrlCrawler deduplicates canonicalized seed URLs
    Given a crawler with duplicate canonicalized seed URLs
    When both crawl and crawl_with_report run
    Then each method should fetch the seed URL exactly once and return one document

  Scenario: extract_file_metadata handles out-of-range filesystem timestamps cleanly
    Given a file path whose stat returns an out-of-range year timestamp
    When extract_file_metadata inspects the path with out-of-range timestamps
    Then it should return ContextMetadata with preserved file_size and empty date strings

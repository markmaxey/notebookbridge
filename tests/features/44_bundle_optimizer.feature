Feature: Smart Notebook Bundle & Capacity Optimizer
  Scenario: Packaging multiple small documents into optimal capacity bundles
    Given a list of 10 individual Markdown source documents
    When the BundleOptimizer generates consolidated sources with a 500,000-word limit
    Then all 10 documents should be packaged into a single consolidated source bundle

  Scenario: Splitting documents across multiple capacity bundles when limit is exceeded
    Given a list of 3 large Markdown source documents of 2000 words each
    When the BundleOptimizer generates consolidated sources with a 5000-word limit
    Then the documents should be split into 2 consolidated source bundles

  Scenario: Handling empty document list
    Given an empty list of source documents
    When the BundleOptimizer generates consolidated sources with default word limit
    Then no consolidated source bundles should be returned

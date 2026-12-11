Feature: 16.2 Description & Context-Based Resource Recommender

  Scenario: Suggesting candidate web resources based on notebook topic vector and user description
    Given a target notebook "AI Ethics Vault" containing existing source documents
    And a user description "Focusing on algorithmic bias and fairness in machine learning"
    When the resource recommendation engine executes with max results 10 and similarity threshold 0.65
    Then candidate URLs matching the combined notebook topic vector and user description should be discovered
    And candidates should be ranked by semantic relevance score in an interactive checklist

  Scenario: Filtering candidate recommendations against domain blacklist and ethical crawling policy
    Given a target notebook "Medical Research" and user description "Clinical trial data"
    And a domain blacklist containing "untrusted-spam-site.com"
    When candidate web resources are discovered for recommendation
    Then blacklisted domain URLs and robots.txt disallowed paths should be filtered out from recommendations

  Scenario: Customizing max results and similarity threshold parameters for recommendation engine
    Given a target notebook "History Vault" and user description "Ancient Roman architecture"
    When recommendation engine is configured with max results 5 and similarity threshold 0.80
    Then no more than 5 candidate URLs should be returned
    And all returned candidates must equal or exceed 0.80 similarity threshold

  Scenario: Handling notebook with no existing sources when generating resource suggestions
    Given an empty target notebook "New Concept Vault"
    And a user description "Quantum computing fundamentals"
    When resource recommendation engine is executed
    Then candidate recommendations should be generated relying primarily on the user description prompt

Feature: 21.1 Parallel Worker Pool & Async Extraction Engine

  Scenario: Parallel document parsing across multi-worker process pool
    Given a batch of multi-format document payloads
    When the parallel extraction pool processes the batch concurrently
    Then all document entities are parsed accurately using multi-worker processes
    And total processing time is lower than sequential execution

  Scenario: Async web fetch streaming respecting domain crawl delay policy
    Given target URLs across multiple web domains with robots.txt crawl delays
    When the async fetch engine streams requests concurrently
    Then requests to distinct domains run concurrently while per-domain crawl delays are strictly enforced

  Scenario: Handling worker pool exception isolates failed item without halting batch
    Given a document batch containing a malformed or corrupted document
    When the parallel extraction engine processes the batch
    Then the malformed document error is isolated and quarantined
    And remaining valid documents in the batch complete processing successfully

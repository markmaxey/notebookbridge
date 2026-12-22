Feature: Iteration 13 services branch audit edge-case fixes

  Scenario: SubprocessGuard rejects infinite and boolean default timeouts
    When creating SubprocessGuard with invalid default timeouts
    Then ValueError is raised for each invalid default timeout

  Scenario: SubprocessGuard rejects non-positive, NaN, infinite, and boolean per-call timeouts
    Given a valid SubprocessGuard instance
    When calling run and run_func with invalid per-call timeouts
    Then ValueError is raised for each invalid per-call timeout

  Scenario: ParallelExtractor rejects boolean max_workers
    When creating ParallelExtractor with max_workers set to True
    Then ValidationError is raised for boolean max_workers

  Scenario: default_document_parser rejects infinite and boolean delay values
    When parsing payloads with infinite and boolean delay values
    Then ValueError is raised for each invalid parser delay

  Scenario: ParallelExtractor quarantines URLs with non-finite or boolean crawl delays
    Given a ParallelExtractor configured with a custom policy
    When fetching URLs with infinite, negative-infinite, NaN, and boolean crawl delays
    Then all URLs with invalid crawl delays are quarantined

  Scenario: ResourceRecommendationEngine rejects NaN and boolean similarity thresholds
    Given a ResourceRecommendationEngine with a search adapter
    When recommending resources with NaN and boolean similarity thresholds
    Then ValueError is raised for each invalid similarity threshold

  Scenario: ResourceRecommendationEngine does not let a low-score duplicate URL block a high-score entry
    Given a ResourceRecommendationEngine returning a low-score then high-score duplicate URL
    When recommending resources with a 0.65 similarity threshold
    Then the high-score duplicate entry is included in recommendations

  Scenario: Notebook consolidation skips extractable=0 dict documents and deduplicates skipped warnings
    Given a notebook dict containing a document with extractable set to 0 and duplicate skipped names
    When consolidating the notebook
    Then the unextractable document is omitted and warnings contain no duplicates

  Scenario: Transcription waterfall trims leading and trailing whitespace from Vimeo URLs
    Given a MediaTranscriptionWaterfall with a VTT fetcher
    When transcribing a Vimeo URL with surrounding whitespace
    Then native VTT captions are extracted with the trimmed URL

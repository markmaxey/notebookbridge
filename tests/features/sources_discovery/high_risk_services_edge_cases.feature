@domain:sources_discovery @edge_cases
Feature: High-risk services edge cases and bug regression invariants

  Scenario: Session recovery rejects invalid UTF-8 checkpoint bytes and purges file
    Given a session recovery checkpoint file containing invalid UTF-8 bytes
    When I load the checkpoint
    Then the loaded checkpoint is None and the file is purged

  Scenario: Session recovery rejects corrupt field types and non-finite timestamps
    Given a session recovery engine
    When I load checkpoints with invalid field types or NaN timestamps
    Then every malformed checkpoint is rejected and purged

  Scenario: Session recovery cleans up temporary file when replace fails
    Given a session recovery engine whose file replace always raises OSError
    When I attempt to persist a checkpoint
    Then OSError is raised and no orphan temp files remain

  Scenario: Target pull handles empty remote and sanitizes path traversal filenames
    Given a target pull workspace and a provider returning a traversal filename
    When I derive the filename and pull from an empty remote
    Then the filename is stripped to a safe basename and empty pull returns no documents

  Scenario: Target pull deduplicates identical IDs and avoids colliding keep-both paths
    Given a target pull workspace with a local conflicting file
    When a remote pull returns duplicate identical IDs and multiple conflicting entries
    Then linked source IDs are unique and each keep-both proposal has a distinct path

  Scenario: Watchlist monitor handles naive now datetime without forcing false repoll
    Given a watchlist entry checked 10 seconds ago with a 3600 second interval
    When I check if it should poll using a naive UTC datetime
    Then it returns False

  Scenario: Watchlist monitor handles empty watchlist mixed failures and explicit empty summary
    Given a watchlist monitor with a recorded prior cycle
    When I call summarize_and_notify with an explicit empty list
    Then no duplicate summary artifacts are generated

  Scenario: Watchlist monitor handles None return from custom summarizer
    Given a watchlist monitor with a summarizer returning None
    When I run a cycle with one unreachable entry and one healthy entry
    Then the cycle isolates the error and produces a fallback summary artifact

  Scenario: Validation rejects NaN and infinite min_disk_gb and clamps NaN network timeout
    Given a preflight validator
    When I supply NaN or infinite min_disk_gb or NaN network_timeout
    Then non-finite min_disk_gb raises ValidationError and run_health_check completes with finite bounds

  Scenario: Transcription waterfall handles None Vimeo body and empty local whisper output
    Given a transcription waterfall where Vimeo fetcher returns None and whisper returns empty text
    When I transcribe the Vimeo URL
    Then MediaExtractionError clearly reports that local faster-whisper returned an empty transcript

  Scenario: Web discovery blocks ports and userinfo on blacklisted domains and skips malformed items
    Given a web discovery service blacklisting "spam.example"
    When I check blacklisted URLs with ports or userinfo and discover candidates with malformed entries
    Then blacklisted variants are blocked, malformed items are skipped, bool scores are ignored, and canonical URLs are deduplicated

  Scenario: Streaming compactor rejects non-positive chunk size and restores tracemalloc on error
    Given a streaming compactor initialized with a valid chunk size
    When I pass a non-positive chunk size or a stream that raises mid-iteration
    Then non-positive chunk size raises ValueError and tracemalloc tracing state is preserved

  Scenario: Streaming compactor handles empty stream huge multi-byte chunk and repeated calls
    Given a streaming compactor with a 16 byte chunk size
    When I process an empty stream and then repeatedly process a large multi-byte document
    Then empty stream yields zero docs and repeated calls are isolated and preserve UTF-8 text

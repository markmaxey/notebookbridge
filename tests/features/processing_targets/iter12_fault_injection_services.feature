Feature: Fault injection hardening for WS-1 services (iteration 12)

  Scenario: Notebook consolidation falls back to sources when documents attribute is None
    Given a custom notebook object with documents set to None and populated sources
    When multi-notebook consolidation runs in dry-run mode
    Then the consolidated result includes the document from sources

  Scenario: Transcription waterfall falls back to GEMINI_API_KEY when config key is whitespace
    Given a transcription waterfall with whitespace-only config Gemini key and valid env key
    When media transcription runs for an uncaptioned URL
    Then the Gemini API tier succeeds using the environment key

  Scenario: Transcription waterfall rejects spoofed Vimeo hostname substrings
    Given a transcription waterfall with a stubbed fetcher returning WEBVTT content
    When media transcription runs for a URL with vimeo.com only in the query string
    Then native Vimeo captions are not treated as a match

  Scenario: Transcription waterfall safely skips local file check for overlong HTTP URLs
    Given a transcription waterfall with an available local whisper engine and mock downloader
    When local whisper transcription runs for an overlong HTTP URL
    Then the audio downloader is invoked without raising OSError

  Scenario: SubprocessGuard rejects NaN default timeout
    When a SubprocessGuard is constructed with NaN default timeout
    Then a ValueError is raised

  Scenario: SubprocessGuard terminates the process tree on KeyboardInterrupt
    Given a SubprocessGuard running a command whose communicate raises KeyboardInterrupt
    When SubprocessGuard executes the command
    Then the process tree termination hook is called and KeyboardInterrupt propagates

  Scenario: ParallelExtractor enforces case-insensitive domain crawl delay
    Given a ParallelExtractor with a crawl delay configured for lowercase example.com
    When fetch_urls_async requests mixed-case URLs for the same domain
    Then the second request waits at least the configured crawl delay

  Scenario: ResourceRecommendationEngine blocks trailing-dot blacklisted FQDNs
    Given a ResourceRecommendationEngine with untrusted-spam.example blacklisted
    When recommend_resources evaluates a candidate URL with a trailing dot hostname
    Then the trailing-dot blacklisted candidate is excluded

  Scenario: ResourceRecommendationEngine ignores whitespace-only URLs and deduplicates trimmed URLs
    Given a ResourceRecommendationEngine with whitespace-only and padded duplicate candidate URLs
    When recommend_resources filters the candidate list
    Then only one recommendation is returned with the trimmed URL

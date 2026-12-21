@capability:42 @feature:42.2 @feature:42.3 @feature:42.5 @td:TD-006 @td:TD-009 @td:TD-010 @td:TD-011 @td:TD-025 @td:TD-026
Feature: Capability 42 Hardening Boundary Matrix
  As a NotebookBridge maintainer hardening edge cases across scrapers, bundlers, exporters, state, and dashboard
  I want boundary-condition BDD tests for Cap 42 components
  So that malformed inputs, exact capacity edges, secret hygiene, and sanitization regressions are caught early

  # --- TD-006: DynamicWebScraper crawl-delay boundaries ---

  Scenario: Zero and negative crawl-delay values do not invoke the waiter
    Given a DynamicWebScraper with an injected clock and waiter and a policy returning delay values 0.0, -1.0, and -100.0
    When consecutive scrapes execute against the same domain for each non-positive delay
    Then the waiter is never invoked and every scrape completes

  Scenario: Malformed crawl-delay values fail safe without crashing or blocking indefinitely
    Given a DynamicWebScraper with an injected clock and waiter and a policy returning malformed delays
    When scrape_url executes twice against the same domain for each malformed delay value
    Then every scrape completes safely without calling the waiter with invalid or infinite durations

  Scenario: Very large finite crawl-delay waits exact remaining duration via injected clock
    Given a DynamicWebScraper configured with a crawl delay of 86400.0 seconds and an injected clock and waiter
    When scrape_url runs twice 10.0 seconds apart and a third time 86400.0 seconds later on the same domain
    Then the waiter is called once with exactly 86390.0 seconds

  Scenario: Multi-domain rate-limit isolation is case-insensitive and independent per host
    Given a DynamicWebScraper configured with a crawl delay of 2.0 seconds and an injected clock and waiter
    When scrapes hit Alpha.Example.COM, beta.example.com, alpha.example.com, and BETA.EXAMPLE.COM sequentially
    Then cross-domain scrapes do not wait while same-domain scrapes wait the exact remaining delay

  # --- TD-009 & TD-010: BundleOptimizer exact boundaries, warnings, empty docs ---

  Scenario: Exact boundary packing accounts for formatted header and separator words
    Given two SourceDocument items with known formatted header and body word counts
    When BundleOptimizer packs them at exact total, total minus one, and single-document limits
    Then total fits in one bundle while total minus one and single-document limits split into two bundles

  Scenario: Single document pushed over limit only by header overhead emits a WARNING log
    Given a SourceDocument whose body fits under max_words_per_bundle but whose formatted entry exceeds it by 1 word
    When BundleOptimizer.create_optimal_bundles packs the document and an exact-fit sibling separately
    Then only the header-overflow document emits a WARNING log containing its source_id and word counts

  Scenario: Oversized document between normal documents isolates cleanly without merging neighbors
    Given small, oversized, and small SourceDocument items in sequence
    When BundleOptimizer.create_optimal_bundles packs the sequence
    Then three separate bundles are created with only the oversized document logged as a warning

  Scenario: Empty and whitespace-only documents pack deterministically and retain source_ids
    Given an empty document list and a pair of empty and whitespace-only SourceDocument items
    When BundleOptimizer.create_optimal_bundles processes both inputs
    Then the empty list yields zero bundles and the blank documents retain both source_ids and headers

  # --- TD-025: ObsidianExporter convert_wikilinks false positives ---

  Scenario: Default convert_wikilinks skips prose false positives and preserves existing wikilinks
    Given an ObsidianExporter with default phrase auto-linking disabled
    When convert_wikilinks processes prose with "See also", "See section 2", "See Appendix A", "See [[Existing Note]]", "See Chapter 3", and "See Section 4"
    Then prose false positives and existing wikilinks are untouched while Chapter 3 and Section 4 become wikilinks

  Scenario: Explicit auto_link_phrases links capitalized references without double-wrapping wikilinks
    Given an ObsidianExporter with default phrase auto-linking disabled
    When convert_wikilinks runs with auto_link_phrases enabled on mixed prose and wikilinks
    Then capitalized references become wikilinks while lowercase prose and existing wikilinks remain intact

  # --- TD-026: GuiWorkspaceState & AtomicWatchlistRepository webhook persistence ---

  Scenario: Watchlist webhook fields persist across reloads without leaking raw secrets to JSON or logs
    Given a GuiWorkspaceState registering a watchlist entry with webhook_url, webhook_secret_ref, and webhook_secret
    When state is reloaded both in place and in a fresh GuiWorkspaceState instance
    Then webhook_url and webhook_secret_ref persist while raw webhook_secret never appears in watchlist.json or logs

  Scenario: Corrupted watchlist JSON shapes raise StateError
    Given watchlist.json files containing a non-object root array and a non-list entries string
    When AtomicWatchlistRepository.load_entries reads each file
    Then a StateError is raised for each corrupted file

  # --- TD-011: WebDashboard #emit-event-form & API sanitization ---

  Scenario: Dashboard emit-event-form handles malformed JSON, array payloads, errors, and safe DOM rendering
    Given the Web Dashboard HTML served by GET /
    When the #emit-event-form submit handler and event renderer are inspected
    Then JSON parse errors fall back safely, array payloads are wrapped as objects, fetch errors are caught, and textContent prevents innerHTML XSS

  Scenario: Emit event API serves XSS strings as JSON and rejects invalid event types or array payloads
    Given a FastAPI TestClient for the Web Dashboard application
    When POST /api/v1/events/emit receives XSS strings, a JSON array payload, and blank event_type values
    Then XSS strings return as application/json and array payloads or blank event_type values return HTTP 422

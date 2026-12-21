Feature: Property-Based Fuzzing Invariants for Pure Transforms and Redaction
  As a NotebookBridge maintainer
  I want property-based fuzzing invariants enforced across HTML cleaning, Obsidian formatting, bundle optimization, redundancy pruning, and PII/secret redaction
  So that malformed, adversarial, or extreme inputs never crash, corrupt data, or leak secrets

  Scenario: HTML cleaner handles arbitrary malformed markup and never leaks script tags
    Given the HTML cleaner fuzzing harness
    Then clean_html_to_markdown never crashes or leaks script tags for arbitrary HTML
    And discover_rss_feeds never crashes on malformed feed URLs or base URLs

  Scenario: Obsidian exporter preserves text and front matter under adversarial inputs
    Given the Obsidian exporter fuzzing harness
    Then convert_wikilinks never collides with placeholders or double-wraps existing wikilinks
    And format_front_matter always emits round-trippable YAML for arbitrary titles and content

  Scenario: BundleOptimizer enforces word budget and document preservation invariants
    Given the BundleOptimizer fuzzing harness
    Then create_optimal_bundles preserves every document id and honors budget limits when documents fit

  Scenario: RedundancyPruningService enforces similarity and paragraph deduplication invariants
    Given the RedundancyPruningService fuzzing harness
    Then compute_doc_similarity is symmetric and bounded between 0.0 and 1.0
    And prune_near_duplicates never crashes and retains at least one representative per duplicate group
    And deduplicate_paragraphs preserves distinct punctuation and symbol paragraphs

  Scenario: Diagnostic PII redaction never leaks secrets and is idempotent
    Given the diagnostic PII redaction fuzzing harness
    Then sanitize_pii redacts generated secrets across varied formats without leaking or losing idempotency

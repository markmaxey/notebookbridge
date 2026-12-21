Feature: Iteration 6 Security Deep-Dive Regression Suite

  Scenario: html_cleaner strips svg, math, iframe, object, embed, and template payloads in fallback mode
    Given hostile HTML containing script, style, noscript, svg, math, iframe, object, embed, and template tags
    When clean_html_to_markdown processes the payload
    Then none of the unsafe tag contents appear in the cleaned output
    And safe article text is preserved

  Scenario: discover_rss_feeds rejects unsafe URL schemes and control characters
    Given HTML head links containing javascript, data, file, vbscript, control-char, and valid RSS URLs
    When discover_rss_feeds scans the HTML with a base URL
    Then only valid HTTP and HTTPS feed URLs are returned

  Scenario: BoilerplateFilter default noise tags strip svg, math, iframe, object, embed, and template
    Given HTML with safe main text alongside svg, math, iframe, object, embed, and template payloads
    When BoilerplateFilter cleans the HTML with default settings
    Then none of the unsafe tag contents appear in the filtered text
    And safe article text is preserved

  Scenario: RecursiveUrlCrawler blocks SSRF targets by default and permits local server with allow_local
    Given a local HTTP server serving a valid HTML document
    When RecursiveUrlCrawler fetches hostile SSRF URLs with default settings
    Then every SSRF URL is blocked with a transport error
    And fetching the local HTTP server succeeds when allow_local is enabled

  Scenario: RecursiveUrlCrawler blocks redirect chains to loopback, private IP, metadata, and unsafe schemes
    Given a mocked public URL that redirects to loopback, IPv4-mapped IPv6, metadata, and file targets
    When RecursiveUrlCrawler follows the redirects with default settings
    Then every unsafe redirect target is blocked before a second request is issued

  Scenario: canonicalize_url strips credentials and rejects control characters while crawl enforces robots policy
    Given URLs with embedded credentials and control characters and a crawler with a link-denying policy
    When canonicalize_url normalizes the URLs and crawl traverses a seed with a disallowed link
    Then credentials are stripped and control-character URLs are rejected
    And the disallowed discovered link is not fetched

  Scenario: SubprocessGuard forbids shell=True and handles null bytes and metacharacters safely
    Given a SubprocessGuard instance
    When invoked with shell=True, null-byte arguments, a non-existent binary, and literal shell metacharacters
    Then shell=True raises ValueError and null-byte and missing binaries raise SubprocessExecutionError
    And shell metacharacters in list arguments are passed literally without shell execution

  Scenario: ASTSecurityService detects aliased imports, __import__, os.popen, getoutput, and world-writable chmod
    Given Python snippets using aliased os, subprocess, tempfile, and builtins imports plus malformed source
    When ASTSecurityService analyzes each snippet and a directory containing an escaping symlink
    Then every bypass pattern and syntax error is flagged
    And the escaping symlink is ignored

  Scenario: CVEAuditService blocks package argument injection and survives malformed pip-audit JSON
    Given hostile package names and malformed pip-audit JSON payloads
    When CVEAuditService validates upgrades and parses the payloads
    Then flag-like and metacharacter package names are rejected
    And malformed JSON shapes return empty lists without crashing

  Scenario: CISecurityGate scrubs Bearer headers, URL credentials, compound secrets, and survives malformed Bandit JSON
    Given diagnostic logs containing Bearer headers, URL credentials, compound keys, and query-string secrets
    When CISecurityGate sanitizes the log and parses malformed Bandit JSON outputs
    Then no secret values remain in the sanitized log
    And malformed Bandit JSON returns a structured error or empty list without crashing

  Scenario: HardenedEventHub scrubs secrets from warning logs when pruning failing subscribers
    Given a HardenedEventHub with failing sync and async subscribers whose errors contain secrets
    When publish and publish_sync execute with caplog capturing warnings
    Then the failing subscribers are pruned
    And no raw secrets appear in the logged warnings

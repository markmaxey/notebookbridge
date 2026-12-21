Feature: Iteration 3 Service Invariants
  Verify boundary, security, deduplication, and ledger-key invariants across audited services.

  Scenario: Benchmark runner rejects empty endpoints list
    Given a SystemBenchmarkRunner instance
    When benchmarking REST endpoints with an empty endpoint list
    Then a ValueError is raised with message containing "endpoints"

  Scenario: Benchmark runner rejects non-positive iteration count
    Given a SystemBenchmarkRunner instance
    When benchmarking REST endpoints with 0 iterations
    Then a ValueError is raised with message containing "iterations"

  Scenario: Benchmark runner rejects empty payload list
    Given a SystemBenchmarkRunner instance
    When benchmarking REST endpoints with an empty payload list
    Then a ValueError is raised with message containing "payload"

  Scenario: Parallel extractor quarantines malformed URLs without aborting batch
    Given a ParallelExtractor using thread pool
    When fetching a batch containing a malformed URL and a valid URL
    Then the malformed URL is quarantined and the valid URL succeeds

  Scenario: Parallel extractor sorts unmatched document IDs after matched IDs in large batches
    Given a ParallelExtractor using thread pool
    When processing a batch of 1005 payloads where an item produces an unmatched ID
    Then the unmatched document appears last in the ordered results

  Scenario: Resource recommender blocks blacklisted domain with port or userinfo
    Given a ResourceRecommendationEngine with blacklist "evil.example.com"
    When recommending resources containing port and userinfo bypass URLs
    Then none of the blacklisted bypass URLs are returned

  Scenario: Resource recommender ignores boolean relevance score and non-positive max_results
    Given a ResourceRecommendationEngine with default policy
    When recommending a candidate with boolean relevance_score True and max_results -1
    Then the recommendation list is empty
    And when recommending with max_results 5 the boolean score is not auto-approved from True

  Scenario: CI security gate treats string false remediation flags as unremediated
    Given a CISecurityGate with max allowed severity "MEDIUM"
    When evaluating a HIGH vulnerability with remediated set to string "false"
    Then the CI security gate fails with exit code 1

  Scenario: CVE audit remediation deduplicates repeated package upgrades
    Given a CVEAuditService reporting multiple CVEs for the same package "urllib3"
    When running audit and remediation
    Then "urllib3" is upgraded exactly once

  Scenario: AST security service detects os.chmod keyword mode 0o777
    Given an ASTSecurityService instance
    When analyzing code calling os.chmod with keyword mode 0o777
    Then an S108 high-severity finding is reported

  Scenario: AST auto-fix does not inflate repaired_count when regex makes no change
    Given an ASTSecurityService instance
    When auto-fixing tempfile.mktemp with a keyword argument
    Then repaired_count is 0

  Scenario: NotebookSyncCoordinator matches URL-encoded bundle keys in selective removal preview
    Given a NotebookSyncCoordinator with a URL-encoded bundle key for "team/alpha notes"
    When previewing selective removal for source "doc-a" in notebook "team/alpha notes"
    Then the standalone remote source ID is identified for removal

  Scenario: MetadataAuditService detects orphaned remote bundle with URL-encoded destination key
    Given a MetadataAuditService and a ledger with a URL-encoded orphaned bundle key
    When auditing an empty document list for destination "team/alpha notes"
    Then an orphaned ledger.remote_source_id warning is reported

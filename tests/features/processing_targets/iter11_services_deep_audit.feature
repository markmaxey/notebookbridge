Feature: Iteration 11 services deep audit regression checks
  Verifies bug fixes and edge-case invariants across high-risk backend services
  including sync coordination, cookie URI parsing, AST auto-fix header ordering,
  and web discovery score filtering.

  Scenario: Multi-notebook remote deletion aggregates results across all linked notebooks
    Given a workspace with a source linked to two remote notebooks
    When the local source is deleted with remote removal enabled
    Then the aggregated remote removal result contains deleted remote IDs from both notebooks

  Scenario: SQLite cookie extraction handles paths containing URI-special characters
    Given a Chrome profile directory containing a hash character and a Google cookie database
    When cookies are extracted from the profile directory
    Then the Google cookie is returned accurately

  Scenario: AST auto-fix preserves future imports and module docstring ordering
    Given Python source code with a module docstring, a future import, and an eval call
    When ASTSecurityService auto-fixes the code
    Then the repaired code remains syntactically valid Python
    And the repaired code replaces eval with ast.literal_eval after the future import

  Scenario: Web discovery rejects candidates with non-finite relevance scores
    Given a search adapter returning a NaN score, an infinity score, and a valid score
    When WebResourceDiscoveryService discovers candidates
    Then only the candidate with the valid finite score is returned

  Scenario: SyncLedgerService rejects boolean schema version and preserves clean lock state
    Given a temporary sync ledger file with a boolean schema version
    When SyncLedgerService loads the ledger
    Then a StateError is raised

  Scenario: HardenedEventHub prunes failing subscribers and scrubs secrets from warnings
    Given a HardenedEventHub with a failing subscriber that leaks a Bearer token and a healthy subscriber
    When an event is published asynchronously
    Then the healthy subscriber receives the event
    And the failing subscriber is pruned
    And the warning log redacts the Bearer token

@core-domain @iter11
Feature: Domain models and utils audit invariants (iter11)

  Scenario: ContentHash rejects SHA-256 hex strings with trailing newline
    Given a valid 64-char SHA-256 hex string with a trailing newline
    When ContentHash is constructed directly with the newline-suffixed hash
    Then ValidationError is raised for the ContentHash

  Scenario: GatedRegistrationProfile rejects email addresses with trailing newline
    Given a primary and secondary email each with a trailing newline
    When GatedRegistrationProfile is constructed with those emails
    Then ValidationError is raised for each trailing-newline email

  Scenario: InterfaceDriftError scrubs short bearer tokens and query tokens
    Given a DOM snapshot containing a short bearer token and a short query token
    When InterfaceDriftError is created with that DOM snapshot
    Then neither secret token value remains in the scrubbed snapshot

  Scenario: WatchlistEntry rejects boolean interval_seconds and invalid string source_kind
    Given a boolean interval_seconds and an unknown string source_kind
    When WatchlistEntry is constructed directly with those values
    Then ValidationError is raised for both invalid constructions

  Scenario: WatchlistEntry.from_dict defaults null optional string fields and parses string booleans
    Given a serialized watchlist dict with null optional strings and string enabled "false"
    When WatchlistEntry.from_dict deserializes the dictionary
    Then optional string fields default cleanly and enabled is False

  Scenario: WatchlistEntry.from_dict rejects unrecognized enabled string values
    Given a serialized watchlist dict with enabled set to "maybe"
    When WatchlistEntry.from_dict attempts to deserialize the dictionary
    Then ValidationError is raised for the invalid enabled flag

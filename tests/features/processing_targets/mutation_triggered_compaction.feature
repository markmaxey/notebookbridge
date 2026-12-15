Feature: 30.2 Mutation-Triggered Source Compaction and Capacity Re-Packing

  Scenario: Compacting and combining a newly added source into an existing under-capacity bundle
    Given a target notebook with an existing under-capacity bundle and a newly added source with boilerplate
    When a source addition mutation runs with max_words_per_bundle capacity remaining
    Then the added source is compacted and combined into a single re-packed ConsolidatedSource bundle

  Scenario: Re-compacting and re-packing remaining sources after version replacement or deletion
    Given a target notebook containing three synced sources across bundles
    When one source is replaced by a newer version and another source is deleted
    Then the remaining active sources are re-compacted and re-packed without the deleted or superseded content

  Scenario: Preserving existing remote bundles if compacted replacement upload fails
    Given a target provider whose upload_document call fails mid-mutation
    When mutation-triggered compaction runs
    Then obsolete remote sources are not deleted and state.json is not corrupted

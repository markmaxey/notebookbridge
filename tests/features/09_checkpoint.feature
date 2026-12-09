Feature: Batch Checkpoint Service

  Scenario: Committing progress atomically per document
    Given a CheckpointService with a temporary JsonStateRepository
    When processing a batch of 3 documents where document 2 fails
    Then document 1 should be recorded in state as synced
    And document 3 should remain unsynced
    And the batch results should record 1 success and 1 error

  Scenario: Resuming processing from last checkpoint
    Given a CheckpointService with state containing document 1
    When processing a batch containing document 1 and document 2
    Then document 1 should be skipped as already synced
    And document 2 should be processed and recorded in state

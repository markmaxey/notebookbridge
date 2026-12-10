Feature: Resumable Session Checkpoint & Run Recovery
  Scenario: Create fresh checkpoint and append progress
    Given a pipeline config with target "default"
    When a new session checkpoint is created for session "sess-123"
    Then the checkpoint file "session_checkpoint.json" should exist
    When progress is recorded for completed source "doc-1"
    Then the checkpoint completed sources should contain "doc-1"

  Scenario: Invalidate checkpoint on configuration change
    Given a session checkpoint created with config hash "hash-A"
    When loading checkpoint with config hash "hash-B"
    Then the session should be non-resumable and checkpoint purged

  Scenario: Purge expired checkpoint after TTL
    Given a session checkpoint created 25 hours ago
    When checking if checkpoint is resumable
    Then the checkpoint should be reported as expired and purged

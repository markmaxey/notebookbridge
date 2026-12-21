Feature: Remaining JSON Stores Persistence and OS-Fault Fuzz Matrix

  Scenario: AtomicWatchlistRepository rejects truncated and empty JSON with StateError
    Given an AtomicWatchlistRepository targeting a temporary watchlist.json
    When loading truncated JSON or empty file payloads from watchlist.json
    Then every watchlist payload should raise StateError

  Scenario: AtomicWatchlistRepository handles non-object root JSON without unhandled errors
    Given an AtomicWatchlistRepository targeting a temporary watchlist.json
    When loading non-object root JSON payloads from watchlist.json
    Then every watchlist payload should raise DomainError or return an empty list

  Scenario: AtomicWatchlistRepository handles wrong entries container types without unhandled errors
    Given an AtomicWatchlistRepository targeting a temporary watchlist.json
    When loading wrong entries container types from watchlist.json
    Then every watchlist payload should raise DomainError or return an empty list

  Scenario: AtomicWatchlistRepository rejects invalid nested entry types without unhandled errors or bool coercion
    Given an AtomicWatchlistRepository targeting a temporary watchlist.json
    When loading watchlist entries with invalid nested numeric boolean enum or missing fields
    Then every watchlist payload should raise DomainError or return safe entries without bool coercion

  Scenario: AtomicWatchlistRepository handles PermissionError on read
    Given an AtomicWatchlistRepository targeting a temporary watchlist.json
    When PermissionError occurs while reading watchlist.json
    Then watchlist load should raise StateError instead of returning empty list

  Scenario: JsonStateRepository rejects truncated and empty JSON with StateError
    Given a JsonStateRepository targeting a temporary state.json
    When loading truncated JSON or empty file payloads from JsonStateRepository state.json
    Then every json state payload should raise StateError

  Scenario: JsonStateRepository handles non-object root JSON without unhandled errors
    Given a JsonStateRepository targeting a temporary state.json
    When loading non-object root JSON payloads from JsonStateRepository state.json
    Then every json state payload should raise DomainError or return an empty IngestionState

  Scenario: JsonStateRepository handles wrong entries container types without unhandled errors
    Given a JsonStateRepository targeting a temporary state.json
    When loading wrong entries container types from JsonStateRepository state.json
    Then every json state payload should raise DomainError or return an empty IngestionState

  Scenario: JsonStateRepository handles PermissionError on read
    Given a JsonStateRepository targeting a temporary state.json
    When PermissionError occurs while reading JsonStateRepository state.json
    Then json state load should raise StateError instead of returning empty state

  Scenario: CheckpointService propagates StateError on truncated state.json
    Given a CheckpointService backed by JsonStateRepository on a temporary state.json
    When processing a batch with truncated or empty JSON in state.json
    Then every checkpoint batch payload should raise StateError

  Scenario: CheckpointService handles non-object root and wrong entries containers without unhandled errors
    Given a CheckpointService backed by JsonStateRepository on a temporary state.json
    When processing a batch with non-object root JSON or wrong entries containers in state.json
    Then every checkpoint batch payload should raise DomainError or complete cleanly

  Scenario: CheckpointService handles PermissionError on state.json read
    Given a CheckpointService backed by JsonStateRepository on a temporary state.json
    When PermissionError occurs while CheckpointService reads state.json
    Then the checkpoint batch should raise StateError instead of overwriting state

  Scenario: SessionRecoveryEngine handles truncated and empty JSON checkpoint files
    Given a SessionRecoveryEngine targeting a temporary session checkpoint file
    When loading truncated JSON or empty file payloads from the session checkpoint
    Then every session checkpoint payload should raise DomainError or return None

  Scenario: SessionRecoveryEngine handles non-object root JSON without unhandled errors
    Given a SessionRecoveryEngine targeting a temporary session checkpoint file
    When loading non-object root JSON payloads from the session checkpoint
    Then every session checkpoint payload should raise DomainError or return None

  Scenario: SessionRecoveryEngine handles missing required keys without unhandled KeyError
    Given a SessionRecoveryEngine targeting a temporary session checkpoint file
    When loading session checkpoint objects missing required keys
    Then every session checkpoint payload should raise DomainError or return None

  Scenario: SessionRecoveryEngine handles invalid nested numeric and bool types without unhandled errors or bool coercion
    Given a SessionRecoveryEngine targeting a temporary session checkpoint file
    When loading session checkpoints with invalid started_at or ttl_timestamp types
    Then every session checkpoint payload should raise DomainError or return None without bool coercion

  Scenario: SessionRecoveryEngine handles PermissionError on read
    Given a SessionRecoveryEngine targeting a temporary session checkpoint file
    When PermissionError occurs while reading the session checkpoint
    Then session checkpoint load should return None cleanly

  Scenario: PayloadCache handles truncated and empty JSON disk cache files
    Given a PayloadCache targeting a temporary cache directory
    When loading truncated JSON or empty file payloads from disk cache
    Then every payload cache fault should return a cache miss safely

  Scenario: PayloadCache handles non-object root JSON and wrong envelope shapes
    Given a PayloadCache targeting a temporary cache directory
    When loading non-object root JSON payloads from disk cache
    Then every payload cache root fault should return safely without unhandled errors

  Scenario: PayloadCache handles PermissionError on disk cache read
    Given a PayloadCache targeting a temporary cache directory
    When PermissionError occurs while reading a disk cache file
    Then payload cache lookup should return a cache miss safely

  Scenario: AuthSessionManager config propagates StateError on truncated config.json
    Given an AuthSessionManager backed by an AppConfigStore on a temporary config.json
    When reading AuthSessionManager config with truncated or empty JSON in config.json
    Then every auth config payload should raise StateError

  Scenario: AuthSessionManager config handles non-object root JSON and malformed field types
    Given an AuthSessionManager backed by an AppConfigStore on a temporary config.json
    When reading AuthSessionManager config with non-object root JSON or malformed field types
    Then every auth config payload should return a valid AppConfig safely

  Scenario: AuthSessionManager config handles PermissionError on read
    Given an AuthSessionManager backed by an AppConfigStore on a temporary config.json
    When PermissionError occurs while reading AuthSessionManager backing config.json
    Then AuthSessionManager config should return a default AppConfig cleanly

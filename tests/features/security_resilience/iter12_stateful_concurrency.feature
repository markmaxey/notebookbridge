Feature: Stateful concurrency and crash recovery hardening (Iteration 12)
  Ensure EventHub, HardenedEventHub, SyncLedgerService, CheckpointService, and
  TargetPullService handle reentrancy, listener isolation, unsubscribe during
  dispatch, corrupt JSON fields, atomic rollback, and non-UTF-8 collisions.

  Scenario: EventHub awaits callable wrappers returning coroutines and closes them on sync publish
    Given an EventHub with a sync wrapper returning a coroutine
    When an event is published asynchronously and synchronously
    Then the coroutine ran on async publish and was cleanly closed on sync publish

  Scenario: EventHub isolates listener exceptions and allows unsubscribe during dispatch
    Given an EventHub with a failing listener and a self-unsubscribing listener
    When two events are published synchronously
    Then the healthy listener receives both events and the unsubscribed listener receives only one

  Scenario: HardenedEventHub skips enqueueing into a queue unsubscribed during dispatch
    Given a HardenedEventHub with a listener that unsubscribes a target queue during dispatch
    When an event is published synchronously on the HardenedEventHub
    Then the unsubscribed queue receives zero events and the remaining subscriber receives the event

  Scenario: HardenedEventHub prunes full bounded queues and isolates concurrent publishes
    Given a HardenedEventHub with a bounded full queue and a healthy subscriber
    When multiple threads publish events synchronously
    Then the full queue is pruned and the healthy subscriber receives all events

  Scenario: SyncLedgerService coerces null scalar fields and string booleans safely
    Given a SyncLedgerService with null source_id, null hashes, and string false flags on disk
    When the ledger is loaded and linked targets are queried
    Then loading succeeds without AttributeError and string false flags remain false

  Scenario: SyncLedgerService handles concurrent commits and cleans up failed atomic saves
    Given a SyncLedgerService in a temporary directory
    When multiple threads commit distinct entries concurrently and a save fails mid-replace
    Then all committed entries persist and no temporary ledger files remain

  Scenario: CheckpointService rolls back failed save entries before subsequent saves
    Given a CheckpointService whose first repo save raises an IOError
    When processing a two-document batch with stop_on_error disabled
    Then the persisted state contains only the second document

  Scenario: TargetPullService protects non-UTF-8 local files and deduplicates keep-both IDs
    Given a workspace with a non-UTF-8 local markdown file matching a pulled document
    When TargetPullService previews the pull and prepares keep-both documents with duplicate IDs
    Then the non-UTF-8 file is classified as concurrent_conflict and keep-both IDs are distinct

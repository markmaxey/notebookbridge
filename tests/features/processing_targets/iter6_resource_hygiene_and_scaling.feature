Feature: Iteration 6 resource hygiene, cache eviction, and large-payload scaling
  Verify temp-file cleanup, resource/fd hygiene, cache correctness, concurrency safety,
  and scaling invariants across payload_cache, source_library, parallel_extractor,
  bundle_optimizer, and redundancy_pruning.

  Scenario: PayloadCache prevents content-config delimiter key collisions
    Given an empty PayloadCache backed by a temporary directory
    When computing digests for colliding content and config combinations
    Then the resulting SHA-256 digests are distinct and cache entries do not collide

  Scenario: PayloadCache preserves shared digests when one doc_id is updated or invalidated
    Given a PayloadCache with two doc_ids referencing the identical content
    When one doc_id is invalidated or updated to new content
    Then the shared digest remains cached for the surviving doc_id

  Scenario: PayloadCache hashes non-hex 64-character strings during invalidate
    Given a PayloadCache containing a 64-character non-hex content string
    When invalidate is called with that 64-character non-hex string
    Then the entry is invalidated by its computed digest

  Scenario: PayloadCache clear removes disk-only entries and orphaned temp files
    Given a PayloadCache directory containing unloaded cache files and orphaned temp files
    When clear is called on a fresh PayloadCache instance
    Then all json, bin, and temp files are removed from the cache directory

  Scenario: PayloadCache removes stale opposite-extension files when overwriting payload type
    Given a PayloadCache storing a binary payload for a key
    When the same key is overwritten with a JSON-serializable payload
    Then only the JSON payload is returned after reloading from disk and no stale bin file remains

  Scenario: PayloadCache evicts corrupt JSON disk entries during lookup
    Given a PayloadCache with a corrupt JSON file and an invalid UTF-8 file on disk
    When get is called for each affected content key
    Then lookup misses are returned and the corrupt files are evicted from disk

  Scenario: PayloadCache cleans up temp files when atomic write fails midway
    Given a PayloadCache whose os.replace raises OSError during write
    When set is called with a valid payload
    Then the OSError propagates and zero temp files remain in the cache directory

  Scenario: PayloadCache remains thread-safe under concurrent read, write, and invalidation
    Given an empty PayloadCache backed by a temporary directory
    When multiple threads concurrently call set, get, process, and invalidate
    Then all threads complete without errors and stored values remain consistent

  Scenario: SourceLibraryService cleans up temp files on write failure and BaseException
    Given a workspace directory for SourceLibraryService
    When write_text_file_atomic and write_source fail during replace with KeyboardInterrupt
    Then the interruption propagates and zero temp files remain on disk

  Scenario: SourceLibraryService evicts stale cache entry when file becomes unreadable or corrupt
    Given a SourceLibraryService workspace with an indexed valid markdown file
    When the file is replaced with invalid UTF-8 bytes and the workspace is re-indexed
    Then the corrupt file is skipped and evicted from the service index cache

  Scenario: SourceLibraryService skips invalid UTF-8 files during query filtering
    Given a SourceLibraryService entry pointing to an invalid UTF-8 file
    When filter_and_sort runs a literal content query
    Then no UnicodeDecodeError is raised and the unreadable entry is excluded

  Scenario: SourceLibraryService handles corrupt null-metadata sidecars and computes accurate refcounts
    Given a workspace with CAS blobs, a null-metadata sidecar, and multiple active bundles
    When inspect_blob_refcounts and tombstone_and_vacuum are executed
    Then refcounts match unique referencing bundles and corrupt sidecars do not crash vacuum

  Scenario: SourceLibraryService scales refcount inspection across many blobs and bundles
    Given a workspace with 120 CAS blobs and 120 active bundles
    When inspect_blob_refcounts and tombstone_and_vacuum run
    Then refcounts are computed accurately within a tight time bound

  Scenario: ParallelExtractor skips spawning executors and HTTP clients for empty inputs
    Given a ParallelExtractor configured with process pool enabled
    When process_batch and fetch_urls_async are called with empty collections
    Then empty results are returned without creating executors or AsyncClient instances

  Scenario: BundleOptimizer counts words accurately and formats each document once
    Given a list of SourceDocument entries including unicode whitespace and oversized payloads
    When BundleOptimizer creates optimal bundles
    Then bundle word counts match str.split and each document is formatted only once

  Scenario: RedundancyPruningService pre-tokenizes documents and prunes near-duplicates accurately
    Given a sequence of distinct, empty, and near-duplicate documents
    When prune_near_duplicates runs with a similarity threshold
    Then near-duplicates are pruned while each document is tokenized only once

  Scenario: RedundancyPruningService handles pathological whitespace and compacts dedup sets
    Given a document containing long newline-and-whitespace runs and repeated paragraphs
    When deduplicate_paragraphs and deduplicate_paragraphs_across_documents execute
    Then repeated paragraphs are removed linearly without storing raw paragraph strings in dedup sets

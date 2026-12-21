"""Step definitions for iter6_resource_hygiene_and_scaling.feature."""

from __future__ import annotations

import asyncio
import concurrent.futures
import os
import time
from pathlib import Path
from typing import Any
from unittest.mock import patch

import httpx
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.models import (
    ContentHash,
    ContextMetadata,
    SourceDocument,
)
from notebookbridge.services.bundle_optimizer import BundleOptimizer
from notebookbridge.services.parallel_extractor import ParallelExtractor
from notebookbridge.services.payload_cache import PayloadCache
from notebookbridge.services.redundancy_pruning import RedundancyPruningService
from notebookbridge.services.source_library import (
    SourceFilterCriteria,
    SourceLibraryEntry,
    SourceLibraryService,
)
from notebookbridge.services.sync_ledger import BundleManifest, SyncMappingLedger

FEATURE_FILE = "../../features/processing_targets/iter6_resource_hygiene_and_scaling.feature"


@scenario(FEATURE_FILE, "PayloadCache prevents content-config delimiter key collisions")
def test_payload_cache_digest_collision() -> None:
    """Verify length-prefixed digests eliminate content-vs-config collisions."""


@scenario(
    FEATURE_FILE,
    "PayloadCache preserves shared digests when one doc_id is updated or invalidated",
)
def test_payload_cache_shared_digest_preservation() -> None:
    """Verify updating or invalidating one doc_id keeps shared digests alive."""


@scenario(FEATURE_FILE, "PayloadCache hashes non-hex 64-character strings during invalidate")
def test_payload_cache_invalidate_non_hex_64() -> None:
    """Verify 64-char non-hex content strings are hashed rather than treated as digests."""


@scenario(FEATURE_FILE, "PayloadCache clear removes disk-only entries and orphaned temp files")
def test_payload_cache_clear_disk_and_temps() -> None:
    """Verify clear removes unloaded disk cache files and orphaned temp files."""


@scenario(
    FEATURE_FILE,
    "PayloadCache removes stale opposite-extension files when overwriting payload type",
)
def test_payload_cache_opposite_extension_cleanup() -> None:
    """Verify overwriting bytes with JSON removes the stale .bin file."""


@scenario(FEATURE_FILE, "PayloadCache evicts corrupt JSON disk entries during lookup")
def test_payload_cache_evicts_corrupt_json() -> None:
    """Verify corrupt JSON and invalid UTF-8 disk entries are unlinked on lookup."""


@scenario(FEATURE_FILE, "PayloadCache cleans up temp files when atomic write fails midway")
def test_payload_cache_atomic_write_cleanup() -> None:
    """Verify failed atomic writes leave no .tmp files behind."""


@scenario(
    FEATURE_FILE,
    "PayloadCache remains thread-safe under concurrent read, write, and invalidation",
)
def test_payload_cache_concurrent_safety() -> None:
    """Verify concurrent threads do not corrupt PayloadCache state."""


@scenario(
    FEATURE_FILE,
    "SourceLibraryService cleans up temp files on write failure and BaseException",
)
def test_source_library_temp_cleanup_base_exception() -> None:
    """Verify KeyboardInterrupt during replace still unlinks temp files."""


@scenario(
    FEATURE_FILE,
    "SourceLibraryService evicts stale cache entry when file becomes unreadable or corrupt",
)
def test_source_library_stale_cache_eviction() -> None:
    """Verify unreadable/corrupt files are evicted from _index_cache."""


@scenario(FEATURE_FILE, "SourceLibraryService skips invalid UTF-8 files during query filtering")
def test_source_library_query_skips_bad_utf8() -> None:
    """Verify filter_and_sort catches UnicodeDecodeError on content queries."""


@scenario(
    FEATURE_FILE,
    "SourceLibraryService handles corrupt null-metadata sidecars and computes accurate refcounts",
)
def test_source_library_null_meta_and_refcounts() -> None:
    """Verify null metadata sidecars do not crash vacuum and refcounts are exact."""


@scenario(
    FEATURE_FILE,
    "SourceLibraryService scales refcount inspection across many blobs and bundles",
)
def test_source_library_refcount_scaling() -> None:
    """Verify O(blobs + bundle_members) refcount inspection scales cleanly."""


@scenario(
    FEATURE_FILE,
    "ParallelExtractor skips spawning executors and HTTP clients for empty inputs",
)
def test_parallel_extractor_empty_short_circuit() -> None:
    """Verify empty batch/URL inputs do not allocate executors or HTTP clients."""


@scenario(
    FEATURE_FILE,
    "BundleOptimizer counts words accurately and formats each document once",
)
def test_bundle_optimizer_word_count_and_single_format() -> None:
    """Verify streaming word counting matches str.split and formats once per doc."""


@scenario(
    FEATURE_FILE,
    "RedundancyPruningService pre-tokenizes documents and prunes near-duplicates accurately",
)
def test_redundancy_pruning_pretokenize_and_bounds() -> None:
    """Verify prune_near_duplicates tokenizes each document once."""


@scenario(
    FEATURE_FILE,
    "RedundancyPruningService handles pathological whitespace and compacts dedup sets",
)
def test_redundancy_pruning_whitespace_and_memory() -> None:
    """Verify linear paragraph splitting and digest-only dedup sets."""


# --- PayloadCache steps ---


@given("an empty PayloadCache backed by a temporary directory", target_fixture="ctx")
def given_empty_payload_cache(tmp_path: Path) -> dict[str, Any]:
    return {"cache": PayloadCache(cache_dir=tmp_path / "cache"), "cache_dir": tmp_path / "cache"}


@when("computing digests for colliding content and config combinations")
def when_computing_colliding_digests(ctx: dict[str, Any]) -> None:
    cache: PayloadCache = ctx["cache"]
    content_a = b'hello:config:{"a": 1}'
    content_b = b"hello"
    config_b = {"a": 1}

    ctx["digest_a"] = cache.compute_digest(content_a, None)
    ctx["digest_b"] = cache.compute_digest(content_b, config_b)
    cache.set(content_a, {"source": "a"})
    cache.set(content_b, {"source": "b"}, config=config_b)
    ctx["lookup_a"] = cache.get(content_a, None)
    ctx["lookup_b"] = cache.get(content_b, config_b)


@then("the resulting SHA-256 digests are distinct and cache entries do not collide")
def then_digests_distinct(ctx: dict[str, Any]) -> None:
    assert ctx["digest_a"] != ctx["digest_b"]
    assert ctx["lookup_a"].hit is True
    assert ctx["lookup_a"].cached_result == {"source": "a"}
    assert ctx["lookup_b"].hit is True
    assert ctx["lookup_b"].cached_result == {"source": "b"}


@given("a PayloadCache with two doc_ids referencing the identical content", target_fixture="ctx")
def given_shared_digest_cache(tmp_path: Path) -> dict[str, Any]:
    cache = PayloadCache(cache_dir=tmp_path / "shared_cache")
    content = "shared document body"
    digest = cache.set(content, {"ok": True}, doc_id="doc_a")
    cache.set(content, {"ok": True}, doc_id="doc_b")
    return {"cache": cache, "content": content, "digest": digest}


@when("one doc_id is invalidated or updated to new content")
def when_one_doc_invalidated_or_updated(ctx: dict[str, Any]) -> None:
    cache: PayloadCache = ctx["cache"]
    cache.set("replacement for doc_a", {"ok": "new"}, doc_id="doc_a")
    ctx["after_update"] = cache.get(ctx["content"])
    cache.invalidate_doc("doc_a")
    ctx["after_invalidate_a"] = cache.get(ctx["content"])
    ctx["after_invalidate_b"] = cache.invalidate_doc("doc_b")
    ctx["after_both_gone"] = cache.get(ctx["content"])


@then("the shared digest remains cached for the surviving doc_id")
def then_shared_digest_preserved(ctx: dict[str, Any]) -> None:
    assert ctx["after_update"].hit is True
    assert ctx["after_update"].cached_result == {"ok": True}
    assert ctx["after_invalidate_a"].hit is True
    assert ctx["after_invalidate_b"] is True
    assert ctx["after_both_gone"].hit is False


@given(
    "a PayloadCache containing a 64-character non-hex content string",
    target_fixture="ctx",
)
def given_cache_with_non_hex_64(tmp_path: Path) -> dict[str, Any]:
    cache = PayloadCache(cache_dir=tmp_path / "non_hex_cache")
    content = "Z" * 64
    assert len(content) == 64
    cache.set(content, {"value": 42})
    return {"cache": cache, "content": content}


@when("invalidate is called with that 64-character non-hex string")
def when_invalidate_non_hex_64(ctx: dict[str, Any]) -> None:
    cache: PayloadCache = ctx["cache"]
    ctx["removed"] = cache.invalidate(ctx["content"])
    ctx["after"] = cache.get(ctx["content"])


@then("the entry is invalidated by its computed digest")
def then_non_hex_64_invalidated(ctx: dict[str, Any]) -> None:
    assert ctx["removed"] is True
    assert ctx["after"].hit is False


@given(
    "a PayloadCache directory containing unloaded cache files and orphaned temp files",
    target_fixture="ctx",
)
def given_cache_dir_with_unloaded_files(tmp_path: Path) -> dict[str, Any]:
    cache_dir = tmp_path / "dirty_cache"
    first = PayloadCache(cache_dir=cache_dir)
    first.set("disk-json", {"x": 1})
    first.set(b"disk-bin", b"\x01\x02")
    (cache_dir / "orphan.json.tmp.deadbeef").write_bytes(b"partial")
    return {"cache_dir": cache_dir}


@when("clear is called on a fresh PayloadCache instance")
def when_clear_fresh_instance(ctx: dict[str, Any]) -> None:
    fresh = PayloadCache(cache_dir=ctx["cache_dir"])
    fresh.clear()
    ctx["remaining"] = list(ctx["cache_dir"].iterdir())


@then("all json, bin, and temp files are removed from the cache directory")
def then_cache_dir_empty(ctx: dict[str, Any]) -> None:
    assert ctx["remaining"] == []


@given("a PayloadCache storing a binary payload for a key", target_fixture="ctx")
def given_cache_with_binary_payload(tmp_path: Path) -> dict[str, Any]:
    cache_dir = tmp_path / "overwrite_cache"
    cache = PayloadCache(cache_dir=cache_dir)
    key = "same-key"
    digest = cache.set(key, b"raw-bytes")
    return {"cache_dir": cache_dir, "cache": cache, "key": key, "digest": digest}


@when("the same key is overwritten with a JSON-serializable payload")
def when_overwrite_with_json(ctx: dict[str, Any]) -> None:
    cache: PayloadCache = ctx["cache"]
    cache.set(ctx["key"], {"kind": "json"})
    reloaded = PayloadCache(cache_dir=ctx["cache_dir"])
    ctx["lookup"] = reloaded.get(ctx["key"])
    ctx["bin_exists"] = (ctx["cache_dir"] / f"{ctx['digest']}.bin").exists()


@then("only the JSON payload is returned after reloading from disk and no stale bin file remains")
def then_only_json_remains(ctx: dict[str, Any]) -> None:
    assert ctx["bin_exists"] is False
    assert ctx["lookup"].hit is True
    assert ctx["lookup"].cached_result == {"kind": "json"}


@given(
    "a PayloadCache with a corrupt JSON file and an invalid UTF-8 file on disk",
    target_fixture="ctx",
)
def given_cache_with_corrupt_json_files(tmp_path: Path) -> dict[str, Any]:
    cache_dir = tmp_path / "corrupt_cache"
    cache = PayloadCache(cache_dir=cache_dir)
    bad_json_digest = cache.compute_digest("bad-json-key")
    bad_utf8_digest = cache.compute_digest("bad-utf8-key")
    bad_json_path = cache_dir / f"{bad_json_digest}.json"
    bad_utf8_path = cache_dir / f"{bad_utf8_digest}.json"
    bad_json_path.write_text("{truncated", encoding="utf-8")
    bad_utf8_path.write_bytes(b"\xff\xfe\x80\x81")
    return {
        "cache": cache,
        "bad_json_path": bad_json_path,
        "bad_utf8_path": bad_utf8_path,
    }


@when("get is called for each affected content key")
def when_get_corrupt_keys(ctx: dict[str, Any]) -> None:
    cache: PayloadCache = ctx["cache"]
    ctx["res_json"] = cache.get("bad-json-key")
    ctx["res_utf8"] = cache.get("bad-utf8-key")


@then("lookup misses are returned and the corrupt files are evicted from disk")
def then_corrupt_files_evicted(ctx: dict[str, Any]) -> None:
    assert ctx["res_json"].hit is False
    assert ctx["res_utf8"].hit is False
    assert not ctx["bad_json_path"].exists()
    assert not ctx["bad_utf8_path"].exists()


@given("a PayloadCache whose os.replace raises OSError during write", target_fixture="ctx")
def given_cache_failing_replace(tmp_path: Path) -> dict[str, Any]:
    cache_dir = tmp_path / "fail_replace"
    return {"cache": PayloadCache(cache_dir=cache_dir), "cache_dir": cache_dir}


@when("set is called with a valid payload")
def when_set_with_failing_replace(ctx: dict[str, Any]) -> None:
    cache: PayloadCache = ctx["cache"]
    with (
        patch.object(Path, "replace", side_effect=OSError("disk full")),
        pytest.raises(OSError, match="disk full"),
    ):
        cache.set("payload", {"a": 1})
    ctx["tmp_files"] = list(ctx["cache_dir"].glob("*.tmp.*"))


@then("the OSError propagates and zero temp files remain in the cache directory")
def then_no_tmp_files_in_cache(ctx: dict[str, Any]) -> None:
    assert ctx["tmp_files"] == []


@when("multiple threads concurrently call set, get, process, and invalidate")
def when_concurrent_cache_ops(ctx: dict[str, Any]) -> None:
    cache: PayloadCache = ctx["cache"]
    errors: list[BaseException] = []

    def worker(idx: int) -> None:
        try:
            for j in range(25):
                key = f"k_{idx % 4}_{j}"
                cache.set(key, {"idx": idx, "j": j}, doc_id=f"d_{idx % 3}")
                cache.get(key)
                cache.process(key, lambda idx=idx, j=j: {"p": idx + j}, doc_id=f"p_{idx % 3}")
                if j % 5 == 0:
                    cache.invalidate(key)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        futures = [pool.submit(worker, i) for i in range(8)]
        for fut in futures:
            fut.result()

    ctx["errors"] = errors


@then("all threads complete without errors and stored values remain consistent")
def then_concurrent_ops_succeed(ctx: dict[str, Any]) -> None:
    assert ctx["errors"] == []


# --- SourceLibraryService steps ---


@given("a workspace directory for SourceLibraryService", target_fixture="ctx")
def given_source_library_workspace(tmp_path: Path) -> dict[str, Any]:
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    return {"service": SourceLibraryService(), "ws": ws}


@when("write_text_file_atomic and write_source fail during replace with KeyboardInterrupt")
def when_source_library_replace_interrupted(ctx: dict[str, Any]) -> None:
    service: SourceLibraryService = ctx["service"]
    ws: Path = ctx["ws"]

    with (
        patch.object(Path, "replace", side_effect=KeyboardInterrupt),
        pytest.raises(KeyboardInterrupt),
    ):
        service.write_text_file_atomic(ws / "a.md", "hello")

    doc = SourceDocument(
        id="src_1",
        title="Doc 1",
        content="body text",
        metadata=ContextMetadata(title="Doc 1"),
    )
    # First write succeeds for md_path, second replace (blob_path) raises KeyboardInterrupt
    real_replace = Path.replace
    calls = {"count": 0}

    def flaky_replace(self_path: Path, target: Any) -> Path:
        calls["count"] += 1
        if calls["count"] == 2:
            raise KeyboardInterrupt
        return real_replace(self_path, target)

    with patch.object(Path, "replace", flaky_replace), pytest.raises(KeyboardInterrupt):
        service.write_source(doc, ws)

    ctx["tmp_files"] = list(ws.rglob("*.tmp"))


@then("the interruption propagates and zero temp files remain on disk")
def then_source_library_no_tmp_files(ctx: dict[str, Any]) -> None:
    assert ctx["tmp_files"] == []


@given("a SourceLibraryService workspace with an indexed valid markdown file", target_fixture="ctx")
def given_indexed_workspace(tmp_path: Path) -> dict[str, Any]:
    ws = tmp_path / "ws_stale"
    ws.mkdir()
    md = ws / "good.md"
    md.write_text("---\nsource_id: s1\ntitle: Good\n---\nHello world\n", encoding="utf-8")
    service = SourceLibraryService()
    entries = service.index_workspace(ws)
    assert len(entries) == 1
    return {"service": service, "ws": ws, "md": md}


@when("the file is replaced with invalid UTF-8 bytes and the workspace is re-indexed")
def when_file_corrupted_and_reindexed(ctx: dict[str, Any]) -> None:
    md: Path = ctx["md"]
    md.write_bytes(b"\x80\x81\xfe\xff invalid utf8")
    # Bump mtime so stat cache misses and attempts re-read
    stat = md.stat()
    os.utime(md, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000))
    ctx["entries"] = ctx["service"].index_workspace(ctx["ws"])


@then("the corrupt file is skipped and evicted from the service index cache")
def then_corrupt_file_evicted(ctx: dict[str, Any]) -> None:
    assert ctx["entries"] == []
    assert str(ctx["md"].resolve()) not in ctx["service"]._index_cache  # noqa: SLF001


@given(
    "a SourceLibraryService entry pointing to an invalid UTF-8 file",
    target_fixture="ctx",
)
def given_entry_bad_utf8(tmp_path: Path) -> dict[str, Any]:
    bad_file = tmp_path / "bad.md"
    bad_file.write_bytes(b"\xff\xfe\xfa\xfb")
    entry = SourceLibraryEntry(
        source_id="bad",
        title="Bad Entry",
        path=bad_file,
        content_hash="0" * 64,
        logical_hash="0" * 64,
        original_timestamp="",
        processed_timestamp="",
        original_source_location="",
        original_content_type="text/markdown",
        author="",
        tags=(),
        linked_notebooks=(),
        word_count=0,
    )
    return {"service": SourceLibraryService(), "entry": entry}


@when("filter_and_sort runs a literal content query")
def when_filter_bad_utf8(ctx: dict[str, Any]) -> None:
    ctx["results"] = ctx["service"].filter_and_sort(
        [ctx["entry"]], SourceFilterCriteria(query="needle")
    )


@then("no UnicodeDecodeError is raised and the unreadable entry is excluded")
def then_bad_utf8_excluded(ctx: dict[str, Any]) -> None:
    assert ctx["results"] == []


@given(
    "a workspace with CAS blobs, a null-metadata sidecar, and multiple active bundles",
    target_fixture="ctx",
)
def given_workspace_with_null_meta_and_bundles(tmp_path: Path) -> dict[str, Any]:
    ws = tmp_path / "ws_vac"
    blobs_dir = ws / ".library" / "blobs"
    blobs_dir.mkdir(parents=True)
    sha_keep = ContentHash.from_payload("keep body").hash_value
    sha_drop = ContentHash.from_payload("drop body").hash_value
    (blobs_dir / sha_keep).write_text("keep body", encoding="utf-8")
    (blobs_dir / f"{sha_keep}.meta.json").write_text('{"metadata": null}', encoding="utf-8")
    (blobs_dir / sha_drop).write_text("drop body", encoding="utf-8")
    (blobs_dir / f"{sha_drop}.meta.json").write_text(
        '{"metadata": {"source_id": "drop_src"}}', encoding="utf-8"
    )
    ledger = SyncMappingLedger()
    ledger.bundles["b1"] = BundleManifest(
        bundle_id="b1",
        generation=1,
        remote_source_id="rem_1",
        member_source_ids=["keep_src"],
        member_content_hashes={"keep_src": sha_keep, "keep_dup": sha_keep},
        word_count=2,
    )
    ledger.bundles["b2"] = BundleManifest(
        bundle_id="b2",
        generation=1,
        remote_source_id="rem_2",
        member_source_ids=["keep_src"],
        member_content_hashes={"keep_src": sha_keep},
        word_count=2,
    )
    return {
        "service": SourceLibraryService(),
        "ws": ws,
        "ledger": ledger,
        "sha_keep": sha_keep,
        "sha_drop": sha_drop,
    }


@when("inspect_blob_refcounts and tombstone_and_vacuum are executed")
def when_inspect_and_vacuum(ctx: dict[str, Any]) -> None:
    service: SourceLibraryService = ctx["service"]
    ctx["records"] = {r.sha256: r for r in service.inspect_blob_refcounts(ctx["ws"], ctx["ledger"])}
    ctx["deleted"] = service.tombstone_and_vacuum(["drop_src"], ctx["ledger"], ctx["ws"])


@then("refcounts match unique referencing bundles and corrupt sidecars do not crash vacuum")
def then_refcounts_accurate_and_safe(ctx: dict[str, Any]) -> None:
    assert ctx["records"][ctx["sha_keep"]].refcount == 2
    assert ctx["records"][ctx["sha_drop"]].refcount == 0
    assert any(p.name == ctx["sha_drop"] for p in ctx["deleted"])
    assert not any(p.name == ctx["sha_keep"] for p in ctx["deleted"])


@given("a workspace with 120 CAS blobs and 120 active bundles", target_fixture="ctx")
def given_many_blobs_and_bundles(tmp_path: Path) -> dict[str, Any]:
    ws = tmp_path / "ws_scale"
    blobs_dir = ws / ".library" / "blobs"
    blobs_dir.mkdir(parents=True)
    ledger = SyncMappingLedger()
    hashes: list[str] = []
    for i in range(120):
        sha = ContentHash.from_payload(f"blob-body-{i}").hash_value
        hashes.append(sha)
        (blobs_dir / sha).write_text(f"blob-body-{i}", encoding="utf-8")
        ledger.bundles[f"b_{i}"] = BundleManifest(
            bundle_id=f"b_{i}",
            generation=1,
            remote_source_id=f"rem_{i}",
            member_source_ids=[f"s_{i}"],
            member_content_hashes={f"s_{i}": sha},
            word_count=1,
        )
    return {"service": SourceLibraryService(), "ws": ws, "ledger": ledger, "hashes": hashes}


@when("inspect_blob_refcounts and tombstone_and_vacuum run")
def when_scale_refcounts_run(ctx: dict[str, Any]) -> None:
    service: SourceLibraryService = ctx["service"]
    t0 = time.monotonic()
    ctx["records"] = service.inspect_blob_refcounts(ctx["ws"], ctx["ledger"])
    ctx["deleted"] = service.tombstone_and_vacuum([], ctx["ledger"], ctx["ws"])
    ctx["elapsed"] = time.monotonic() - t0


@then("refcounts are computed accurately within a tight time bound")
def then_scale_refcounts_fast(ctx: dict[str, Any]) -> None:
    assert len(ctx["records"]) == 120
    assert all(r.refcount == 1 for r in ctx["records"])
    assert ctx["deleted"] == []
    assert ctx["elapsed"] < 5.0


# --- ParallelExtractor steps ---


@given("a ParallelExtractor configured with process pool enabled", target_fixture="ctx")
def given_parallel_extractor() -> dict[str, Any]:
    return {"extractor": ParallelExtractor(max_workers=2, use_process_pool=True)}


@when("process_batch and fetch_urls_async are called with empty collections")
def when_empty_batch_and_urls(ctx: dict[str, Any]) -> None:
    extractor: ParallelExtractor = ctx["extractor"]
    with (
        patch.object(
            concurrent.futures,
            "ProcessPoolExecutor",
            side_effect=AssertionError("ProcessPoolExecutor should not be created"),
        ),
        patch.object(
            httpx,
            "AsyncClient",
            side_effect=AssertionError("AsyncClient should not be created"),
        ),
    ):
        ctx["batch_res"] = extractor.process_batch([])
        ctx["fetch_res"] = asyncio.run(extractor.fetch_urls_async([]))


@then("empty results are returned without creating executors or AsyncClient instances")
def then_empty_results_without_alloc(ctx: dict[str, Any]) -> None:
    assert ctx["batch_res"].total_processed == 0
    assert ctx["fetch_res"].total_processed == 0


# --- BundleOptimizer steps ---


@given(
    "a list of SourceDocument entries including unicode whitespace and oversized payloads",
    target_fixture="ctx",
)
def given_bundle_docs() -> dict[str, Any]:
    docs = [
        SourceDocument(id="d1", title="One", content="alpha\u00a0beta\tgamma\n\ndelta"),
        SourceDocument(id="d2", title="Two", content=" ".join(f"w{i}" for i in range(50))),
    ]
    return {"optimizer": BundleOptimizer(), "docs": docs}


@when("BundleOptimizer creates optimal bundles")
def when_bundle_optimizer_runs(ctx: dict[str, Any]) -> None:
    optimizer: BundleOptimizer = ctx["optimizer"]
    docs: list[SourceDocument] = ctx["docs"]
    call_count = {"n": 0}
    orig_format = optimizer._format_document_entry  # noqa: SLF001

    def counted_format(doc: SourceDocument) -> str:
        call_count["n"] += 1
        return orig_format(doc)

    with patch.object(optimizer, "_format_document_entry", side_effect=counted_format):
        ctx["bundles"] = optimizer.create_optimal_bundles(docs, max_words_per_bundle=30)
    ctx["format_calls"] = call_count["n"]
    ctx["expected_wc_1"] = len(orig_format(docs[0]).split())
    ctx["actual_wc_1"] = optimizer._count_words(orig_format(docs[0]))  # noqa: SLF001


@then("bundle word counts match str.split and each document is formatted only once")
def then_bundle_word_count_and_format_once(ctx: dict[str, Any]) -> None:
    assert ctx["format_calls"] == len(ctx["docs"])
    assert ctx["actual_wc_1"] == ctx["expected_wc_1"]
    assert len(ctx["bundles"]) == 2


# --- RedundancyPruningService steps ---


@given(
    "a sequence of distinct, empty, and near-duplicate documents",
    target_fixture="ctx",
)
def given_redundancy_docs() -> dict[str, Any]:
    docs = [
        SourceDocument(id="empty", title="Empty", content="   "),
        SourceDocument(id="a", title="A", content="quantum entanglement photon coherence lab"),
        SourceDocument(
            id="a_dup",
            title="A Dup",
            content="quantum entanglement photon coherence lab experiment",
        ),
        SourceDocument(id="b", title="B", content="database transaction isolation snapshot mvcc"),
    ]
    return {"service": RedundancyPruningService(max_doc_similarity=0.8), "docs": docs}


@when("prune_near_duplicates runs with a similarity threshold")
def when_prune_near_duplicates_runs(ctx: dict[str, Any]) -> None:
    service: RedundancyPruningService = ctx["service"]
    tokenize_calls = {"n": 0}
    orig_extract = service._extract_tokens  # noqa: SLF001

    def counted_extract(content: str) -> frozenset[str]:
        tokenize_calls["n"] += 1
        return orig_extract(content)

    with patch.object(service, "_extract_tokens", side_effect=counted_extract):
        ctx["retained"] = service.prune_near_duplicates(ctx["docs"], max_similarity=0.8)
    ctx["tokenize_calls"] = tokenize_calls["n"]


@then("near-duplicates are pruned while each document is tokenized only once")
def then_near_duplicates_pruned_once(ctx: dict[str, Any]) -> None:
    assert [d.id for d in ctx["retained"]] == ["empty", "a", "b"]
    assert ctx["tokenize_calls"] == len(ctx["docs"])


@given(
    "a document containing long newline-and-whitespace runs and repeated paragraphs",
    target_fixture="ctx",
)
def given_whitespace_doc() -> dict[str, Any]:
    ws_bomb = "\n" + (" " * 20000) + "end"
    para = "This paragraph contains several distinct words for deduplication testing."
    doc1 = SourceDocument(
        id="d1",
        title="D1",
        content=f"{para}\n\n{para.upper()}\n\n{ws_bomb}",
    )
    doc2 = SourceDocument(
        id="d2",
        title="D2",
        content=f"{para}\n\nUnique second document paragraph with different words.",
    )
    return {"service": RedundancyPruningService(), "doc1": doc1, "doc2": doc2}


@when("deduplicate_paragraphs and deduplicate_paragraphs_across_documents execute")
def when_dedup_paragraphs_executes(ctx: dict[str, Any]) -> None:
    service: RedundancyPruningService = ctx["service"]
    t0 = time.monotonic()
    ctx["single"] = service.deduplicate_paragraphs(ctx["doc1"])
    ctx["across"] = service.deduplicate_paragraphs_across_documents([ctx["doc1"], ctx["doc2"]])
    ctx["elapsed"] = time.monotonic() - t0


@then(
    "repeated paragraphs are removed linearly without storing raw paragraph strings in dedup sets"
)
def then_dedup_paragraphs_linear_and_compact(ctx: dict[str, Any]) -> None:
    assert ctx["elapsed"] < 2.0
    assert ctx["single"].content.lower().count("deduplication testing") == 1
    assert ctx["across"][1].content.lower().count("deduplication testing") == 0
    assert "unique second document paragraph" in ctx["across"][1].content.lower()

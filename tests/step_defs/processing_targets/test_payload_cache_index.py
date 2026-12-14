"""Step definitions and unit tests for 62_payload_cache_index.feature."""

from typing import Any

from pytest_bdd import given, scenario, scenarios, then, when

from notebookbridge.services.payload_cache import CacheLookupResult, PayloadCache

FEATURE_FILE = "../../features/processing_targets/payload_cache_index.feature"


@given(
    "a source document payload that was previously parsed and stored in the payload cache",
    target_fixture="context",
)
def step_stored_payload(tmp_path: Any) -> dict[str, Any]:
    cache_dir = tmp_path / "payload_cache_test"
    cache = PayloadCache(cache_dir=cache_dir)

    parse_counter = {"calls": 0}

    def parse_fn() -> dict[str, Any]:
        parse_counter["calls"] += 1
        return {"parsed_text": "SAMPLE CONTENT", "word_count": 2}

    content = "Sample content string"
    config = {"chunk_size": 256, "extract_images": False}
    doc_id = "doc_101"

    initial_result = cache.process(content, parse_fn, config=config, doc_id=doc_id)

    return {
        "cache": cache,
        "content": content,
        "config": config,
        "doc_id": doc_id,
        "parse_counter": parse_counter,
        "parse_fn": parse_fn,
        "initial_result": initial_result,
    }


@when(
    "the ingestion pipeline encounters the identical content payload digest",
    target_fixture="second_result",
)
def step_pipeline_encounters_identical(context: dict[str, Any]) -> CacheLookupResult:
    cache: PayloadCache = context["cache"]
    content: str = context["content"]
    config: dict[str, Any] = context["config"]
    doc_id: str = context["doc_id"]
    parse_fn = context["parse_fn"]

    return cache.process(content, parse_fn, config=config, doc_id=doc_id)


@then("the cached parsed result is retrieved directly without re-parsing")
def step_verify_retrieved_directly(
    context: dict[str, Any], second_result: CacheLookupResult
) -> None:
    parse_counter: dict[str, int] = context["parse_counter"]
    initial_result: CacheLookupResult = context["initial_result"]

    assert second_result.hit is True
    assert second_result.reparsed is False
    assert second_result.cached_result == initial_result.cached_result
    assert parse_counter["calls"] == 1


@given(
    "a cached document payload whose content or parsing configuration is modified",
    target_fixture="context",
)
def step_modified_payload_or_config(tmp_path: Any) -> dict[str, Any]:
    cache_dir = tmp_path / "payload_cache_invalidation_test"
    cache = PayloadCache(cache_dir=cache_dir)

    parse_counter = {"calls": 0}

    def parse_fn_v1() -> dict[str, Any]:
        parse_counter["calls"] += 1
        return {"parsed_text": "ORIGINAL CONTENT", "version": 1}

    initial_content = "Original document text payload"
    initial_config = {"parser_version": "1.0"}
    doc_id = "doc_202"

    initial_result = cache.process(
        initial_content, parse_fn_v1, config=initial_config, doc_id=doc_id
    )
    initial_digest = initial_result.digest

    # Modify content or parsing configuration
    updated_content = "Original document text payload - modified"
    updated_config = {"parser_version": "2.0"}

    def parse_fn_v2() -> dict[str, Any]:
        parse_counter["calls"] += 1
        return {"parsed_text": "UPDATED CONTENT", "version": 2}

    return {
        "cache": cache,
        "doc_id": doc_id,
        "initial_digest": initial_digest,
        "updated_content": updated_content,
        "updated_config": updated_config,
        "parse_fn_v2": parse_fn_v2,
        "parse_counter": parse_counter,
    }


@when(
    "the ingestion pipeline processes the updated document",
    target_fixture="updated_result",
)
def step_process_updated_document(context: dict[str, Any]) -> CacheLookupResult:
    cache: PayloadCache = context["cache"]
    doc_id: str = context["doc_id"]
    updated_content: str = context["updated_content"]
    updated_config: dict[str, Any] = context["updated_config"]
    parse_fn_v2 = context["parse_fn_v2"]

    return cache.process(updated_content, parse_fn_v2, config=updated_config, doc_id=doc_id)


@then("the payload cache invalidates the stale entry and re-parses the fresh content")
def step_verify_invalidation_and_reparsing(
    context: dict[str, Any], updated_result: CacheLookupResult
) -> None:
    cache: PayloadCache = context["cache"]
    initial_digest: str = context["initial_digest"]
    parse_counter: dict[str, int] = context["parse_counter"]

    assert updated_result.hit is False
    assert updated_result.reparsed is True
    assert updated_result.invalidated is True
    assert updated_result.cached_result == {"parsed_text": "UPDATED CONTENT", "version": 2}
    assert parse_counter["calls"] == 2
    # Verify stale entry was cleared from index
    assert cache.invalidate_digest(initial_digest) is False


@scenario(
    FEATURE_FILE,
    "PayloadCache persists and reloads binary payloads on disk",
)
def test_payload_cache_disk_persistence_and_binary() -> None:
    """Test disk store reload and binary content/payload caching."""


@scenario(
    FEATURE_FILE,
    "PayloadCache supports explicit invalidation by content, doc_id, and clear",
)
def test_payload_cache_invalidation_methods() -> None:
    """Test explicit invalidation and clear methods."""


@given(
    "a PayloadCache instance backed by a temporary cache directory",
    target_fixture="disk_cache_context",
)
def given_payload_cache_disk_dir(tmp_path: Any) -> dict[str, Any]:
    return {"cache": PayloadCache(cache_dir=tmp_path)}


@when("storing, invalidating, and reloading binary content bytes")
def when_storing_and_reloading_binary(disk_cache_context: dict[str, Any]) -> None:
    cache: PayloadCache = disk_cache_context["cache"]
    binary_content = b"\x00\x01\x02\x03"
    result_bytes = b"parsed binary result"

    digest = cache.set(binary_content, result_bytes)
    disk_cache_context["digest"] = digest
    disk_cache_context["expected_digest"] = cache.compute_digest(binary_content)

    cache.invalidate_digest(digest)
    cache.set(binary_content, result_bytes)
    cache.invalidate_doc("nonexistent")
    disk_cache_context["lookup"] = cache.get(binary_content)
    disk_cache_context["result_bytes"] = result_bytes


@then("the cache should compute matching digests and retrieve the binary result from disk")
def then_verify_binary_disk_cache(disk_cache_context: dict[str, Any]) -> None:
    assert disk_cache_context["digest"] == disk_cache_context["expected_digest"]
    lookup: CacheLookupResult = disk_cache_context["lookup"]
    assert lookup.hit is True
    assert lookup.cached_result == disk_cache_context["result_bytes"]


@given(
    "a PayloadCache instance with multiple cached documents",
    target_fixture="inv_cache_context",
)
def given_payload_cache_multiple_docs(tmp_path: Any) -> dict[str, Any]:
    return {"cache": PayloadCache(cache_dir=tmp_path)}


@when("calling invalidate, invalidate_doc, and clear")
def when_calling_invalidation_methods(inv_cache_context: dict[str, Any]) -> None:
    cache: PayloadCache = inv_cache_context["cache"]
    cache.set("doc", "res", doc_id="d1")
    inv_cache_context["inv_doc1"] = cache.invalidate("doc")
    inv_cache_context["hit_after_inv_doc1"] = cache.get("doc").hit

    cache.set("doc2", "res2", doc_id="d2")
    inv_cache_context["inv_doc2"] = cache.invalidate_doc("d2")
    inv_cache_context["inv_missing"] = cache.invalidate_doc("non_existent")

    cache.set("doc3", "res3")
    cache.clear()
    inv_cache_context["hit_after_clear"] = cache.get("doc3").hit


@then("stale entries should be evicted accurately and missing doc_ids should return False")
def then_verify_invalidation_results(inv_cache_context: dict[str, Any]) -> None:
    assert inv_cache_context["inv_doc1"] is True
    assert inv_cache_context["hit_after_inv_doc1"] is False
    assert inv_cache_context["inv_doc2"] is True
    assert inv_cache_context["inv_missing"] is False
    assert inv_cache_context["hit_after_clear"] is False


scenarios(FEATURE_FILE)

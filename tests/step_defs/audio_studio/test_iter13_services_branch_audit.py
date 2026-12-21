"""BDD tests for Iteration 13 WS-2 services branch audit fixes."""

from __future__ import annotations

import asyncio
import math
import sys
from typing import Any

import httpx
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.services.notebook_consolidation import MultiNotebookConsolidationEngine
from notebookbridge.services.parallel_extractor import (
    ParallelExtractor,
    default_document_parser,
)
from notebookbridge.services.policy import EthicalCrawlingPolicy
from notebookbridge.services.resource_recommender import ResourceRecommendationEngine
from notebookbridge.services.subprocess_guard import SubprocessGuard
from notebookbridge.services.transcription_waterfall import (
    MediaTranscriptionWaterfall,
    TranscriptionTier,
)

FEATURE = "../../features/audio_studio/iter13_services_branch_audit.feature"


@scenario(FEATURE, "SubprocessGuard rejects infinite and boolean default timeouts")
def test_subprocess_guard_rejects_inf_and_bool_default_timeout() -> None:
    pass


@scenario(
    FEATURE,
    "SubprocessGuard rejects non-positive, NaN, infinite, and boolean per-call timeouts",
)
def test_subprocess_guard_rejects_invalid_per_call_timeouts() -> None:
    pass


@scenario(FEATURE, "ParallelExtractor rejects boolean max_workers")
def test_parallel_extractor_rejects_bool_max_workers() -> None:
    pass


@scenario(FEATURE, "default_document_parser rejects infinite and boolean delay values")
def test_default_document_parser_rejects_invalid_delays() -> None:
    pass


@scenario(
    FEATURE,
    "ParallelExtractor quarantines URLs with non-finite or boolean crawl delays",
)
def test_parallel_extractor_quarantines_invalid_crawl_delays() -> None:
    pass


@scenario(
    FEATURE,
    "ResourceRecommendationEngine rejects NaN and boolean similarity thresholds",
)
def test_recommender_rejects_invalid_similarity_thresholds() -> None:
    pass


@scenario(
    FEATURE,
    "ResourceRecommendationEngine does not let a low-score duplicate URL block a high-score entry",
)
def test_recommender_low_score_dup_does_not_poison_seen_urls() -> None:
    pass


@scenario(
    FEATURE,
    "Notebook consolidation skips extractable=0 dict documents and deduplicates skipped warnings",
)
def test_consolidation_skips_zero_extractable_and_dedups_warnings() -> None:
    pass


@scenario(
    FEATURE,
    "Transcription waterfall trims leading and trailing whitespace from Vimeo URLs",
)
def test_waterfall_trims_vimeo_url_whitespace() -> None:
    pass


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@when("creating SubprocessGuard with invalid default timeouts")
def when_invalid_default_timeouts(ctx: dict[str, Any]) -> None:
    errors: list[Exception] = []
    for bad in (float("inf"), float("-inf"), float("nan"), 0.0, -1.0, True, False):
        try:
            SubprocessGuard(default_timeout=bad)
        except ValueError as exc:
            errors.append(exc)
    ctx["errors"] = errors
    ctx["expected_count"] = 7


@then("ValueError is raised for each invalid default timeout")
def then_default_timeout_errors(ctx: dict[str, Any]) -> None:
    assert len(ctx["errors"]) == ctx["expected_count"]


@given("a valid SubprocessGuard instance")
def given_valid_guard(ctx: dict[str, Any]) -> None:
    ctx["guard"] = SubprocessGuard(default_timeout=5.0)


@when("calling run and run_func with invalid per-call timeouts")
def when_invalid_per_call_timeouts(ctx: dict[str, Any]) -> None:
    guard: SubprocessGuard = ctx["guard"]
    bad_values = (float("inf"), float("-inf"), float("nan"), 0.0, -0.5, True, False)
    run_errors: list[Exception] = []
    func_errors: list[Exception] = []
    for bad in bad_values:
        try:
            guard.run([sys.executable, "-c", "pass"], timeout=bad)
        except ValueError as exc:
            run_errors.append(exc)
        try:
            guard.run_func(lambda: 1, timeout=bad)
        except ValueError as exc:
            func_errors.append(exc)
    ctx["run_errors"] = run_errors
    ctx["func_errors"] = func_errors
    ctx["expected_count"] = len(bad_values)


@then("ValueError is raised for each invalid per-call timeout")
def then_per_call_timeout_errors(ctx: dict[str, Any]) -> None:
    assert len(ctx["run_errors"]) == ctx["expected_count"]
    assert len(ctx["func_errors"]) == ctx["expected_count"]


@when("creating ParallelExtractor with max_workers set to True")
def when_bool_max_workers(ctx: dict[str, Any]) -> None:
    try:
        ParallelExtractor(max_workers=True)
        ctx["error"] = None
    except ValidationError as exc:
        ctx["error"] = exc


@then("ValidationError is raised for boolean max_workers")
def then_bool_max_workers_error(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], ValidationError)


@when("parsing payloads with infinite and boolean delay values")
def when_invalid_parser_delays(ctx: dict[str, Any]) -> None:
    errors: list[Exception] = []
    for bad in (float("inf"), float("-inf"), float("nan"), True, False):
        try:
            default_document_parser({"id": "d1", "content": "hello", "delay": bad})
        except ValueError as exc:
            errors.append(exc)
    ctx["errors"] = errors
    ctx["expected_count"] = 5


@then("ValueError is raised for each invalid parser delay")
def then_invalid_parser_delay_errors(ctx: dict[str, Any]) -> None:
    assert len(ctx["errors"]) == ctx["expected_count"]


@given("a ParallelExtractor configured with a custom policy")
def given_extractor_with_policy(ctx: dict[str, Any]) -> None:
    ctx["extractor"] = ParallelExtractor(
        max_workers=2,
        policy=EthicalCrawlingPolicy(),
        use_process_pool=False,
    )


@when("fetching URLs with infinite, negative-infinite, NaN, and boolean crawl delays")
def when_fetch_invalid_crawl_delays(ctx: dict[str, Any]) -> None:
    extractor: ParallelExtractor = ctx["extractor"]
    urls = [
        "https://inf.example.com/a",
        "https://ninf.example.com/a",
        "https://nan.example.com/a",
        "https://bool.example.com/a",
    ]
    crawl_delays: dict[str, Any] = {
        "inf.example.com": math.inf,
        "ninf.example.com": -math.inf,
        "nan.example.com": math.nan,
        "bool.example.com": True,
    }

    async def _run() -> Any:
        transport = httpx.MockTransport(lambda _req: httpx.Response(200, text="ok"))
        async with httpx.AsyncClient(transport=transport) as client:
            return await extractor.fetch_urls_async(
                urls,
                crawl_delays=crawl_delays,
                http_client=client,
            )

    ctx["result"] = asyncio.run(_run())


@then("all URLs with invalid crawl delays are quarantined")
def then_invalid_crawl_delays_quarantined(ctx: dict[str, Any]) -> None:
    res = ctx["result"]
    assert res.success_count == 0
    assert res.failure_count == 4
    assert all(e["exception_type"] == "ValueError" for e in res.quarantined_errors)


@given("a ResourceRecommendationEngine with a search adapter")
def given_recommender_with_adapter(ctx: dict[str, Any]) -> None:
    ctx["engine"] = ResourceRecommendationEngine(
        search_adapter=lambda _q: [
            {
                "url": "https://example.org/doc",
                "title": "Doc",
                "snippet": "Test",
                "relevance_score": 0.1,
            }
        ]
    )


@when("recommending resources with NaN and boolean similarity thresholds")
def when_invalid_similarity_thresholds(ctx: dict[str, Any]) -> None:
    engine: ResourceRecommendationEngine = ctx["engine"]
    errors: list[Exception] = []
    for bad in (float("nan"), True, False):
        try:
            engine.recommend_resources("topic", "desc", similarity_threshold=bad)
        except ValueError as exc:
            errors.append(exc)
    ctx["errors"] = errors
    ctx["expected_count"] = 3


@then("ValueError is raised for each invalid similarity threshold")
def then_invalid_similarity_threshold_errors(ctx: dict[str, Any]) -> None:
    assert len(ctx["errors"]) == ctx["expected_count"]


@given("a ResourceRecommendationEngine returning a low-score then high-score duplicate URL")
def given_recommender_dup_url(ctx: dict[str, Any]) -> None:
    ctx["engine"] = ResourceRecommendationEngine(
        search_adapter=lambda _q: [
            {
                "url": "https://example.org/dup",
                "title": "Low",
                "snippet": "Low score",
                "relevance_score": 0.2,
            },
            {
                "url": "https://example.org/dup",
                "title": "High",
                "snippet": "High score",
                "relevance_score": 0.9,
            },
        ]
    )


@when("recommending resources with a 0.65 similarity threshold")
def when_recommend_default_threshold(ctx: dict[str, Any]) -> None:
    engine: ResourceRecommendationEngine = ctx["engine"]
    ctx["recs"] = engine.recommend_resources("topic", "desc", similarity_threshold=0.65)


@then("the high-score duplicate entry is included in recommendations")
def then_high_score_dup_included(ctx: dict[str, Any]) -> None:
    recs = ctx["recs"]
    assert len(recs) == 1
    assert recs[0].title == "High"
    assert recs[0].relevance_score == 0.9
    assert recs[0].auto_approved is True


@given(
    "a notebook dict containing a document with extractable set to 0 and duplicate skipped names"
)
def given_notebook_with_zero_extractable(ctx: dict[str, Any]) -> None:
    ctx["notebook"] = {
        "title": "SourceNB",
        "documents": [
            {"id": "d1", "title": "Valid", "content": "Useful text body.", "extractable": True},
            {"id": "d2", "title": "ScanZero", "content": "Placeholder", "extractable": 0},
        ],
    }
    ctx["skipped"] = ["ScanZero", "ScanZero", "OtherMissing", "OtherMissing"]


@when("consolidating the notebook")
def when_consolidating_notebook(ctx: dict[str, Any]) -> None:
    engine = MultiNotebookConsolidationEngine()
    ctx["result"] = engine.consolidate_multi_notebooks(
        [ctx["notebook"]],
        target_notebook_name="MergedTarget",
        skipped_unextractable=ctx["skipped"],
    )


@then("the unextractable document is omitted and warnings contain no duplicates")
def then_zero_extractable_omitted_and_deduped(ctx: dict[str, Any]) -> None:
    res = ctx["result"]
    assert len(res.original_documents) == 1
    assert res.original_documents[0].title == "Valid"
    assert res.skipped_unextractable == ["ScanZero", "OtherMissing"]
    assert len(res.unextractable_warnings) == 2


@given("a MediaTranscriptionWaterfall with a VTT fetcher")
def given_waterfall_with_vtt(ctx: dict[str, Any]) -> None:
    ctx["waterfall"] = MediaTranscriptionWaterfall()
    ctx["fetcher"] = lambda _u: "WEBVTT\n\n00:00:00.000 --> 00:00:02.000\nHello Vimeo\n"


@when("transcribing a Vimeo URL with surrounding whitespace")
def when_transcribe_padded_vimeo(ctx: dict[str, Any]) -> None:
    waterfall: MediaTranscriptionWaterfall = ctx["waterfall"]
    ctx["result"] = waterfall.transcribe(
        "  https://vimeo.com/123456789  ",
        fetcher=ctx["fetcher"],
        allow_jit_auth=False,
    )


@then("native VTT captions are extracted with the trimmed URL")
def then_vimeo_vtt_extracted(ctx: dict[str, Any]) -> None:
    res = ctx["result"]
    assert res.tier_used == TranscriptionTier.NATIVE_CAPTIONS
    assert res.transcript == "Hello Vimeo"
    assert res.direct_url_passthrough == "https://vimeo.com/123456789"

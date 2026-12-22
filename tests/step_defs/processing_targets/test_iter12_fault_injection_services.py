"""BDD tests for Iteration 12 WS-1 fault-injection fixes."""

from __future__ import annotations

import asyncio
import math
import subprocess
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

if TYPE_CHECKING:
    from pathlib import Path

import httpx
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.models import SourceDocument
from notebookbridge.gui.config import AppConfig
from notebookbridge.services.audio_downloader import MediaExtractionError
from notebookbridge.services.notebook_consolidation import MultiNotebookConsolidationEngine
from notebookbridge.services.parallel_extractor import ParallelExtractor
from notebookbridge.services.policy import EthicalCrawlingPolicy
from notebookbridge.services.resource_recommender import ResourceRecommendationEngine
from notebookbridge.services.subprocess_guard import SubprocessGuard
from notebookbridge.services.transcription_waterfall import (
    MediaTranscriptionWaterfall,
    TranscriptionTier,
)

FEATURE = "../../features/processing_targets/iter12_fault_injection_services.feature"


@scenario(
    FEATURE,
    "Notebook consolidation falls back to sources when documents attribute is None",
)
def test_consolidation_falls_back_to_sources() -> None:
    pass


@scenario(
    FEATURE,
    "Transcription waterfall falls back to GEMINI_API_KEY when config key is whitespace",
)
def test_waterfall_env_key_fallback_on_whitespace() -> None:
    pass


@scenario(
    FEATURE,
    "Transcription waterfall rejects spoofed Vimeo hostname substrings",
)
def test_waterfall_rejects_spoofed_vimeo_host() -> None:
    pass


@scenario(
    FEATURE,
    "Transcription waterfall safely skips local file check for overlong HTTP URLs",
)
def test_waterfall_skips_is_file_for_overlong_http_url() -> None:
    pass


@scenario(
    FEATURE,
    "SubprocessGuard rejects NaN default timeout",
)
def test_subprocess_guard_rejects_nan_timeout() -> None:
    pass


@scenario(
    FEATURE,
    "SubprocessGuard terminates the process tree on KeyboardInterrupt",
)
def test_subprocess_guard_terminates_on_keyboard_interrupt() -> None:
    pass


@scenario(
    FEATURE,
    "ParallelExtractor enforces case-insensitive domain crawl delay",
)
def test_parallel_extractor_case_insensitive_crawl_delay() -> None:
    pass


@scenario(
    FEATURE,
    "ResourceRecommendationEngine blocks trailing-dot blacklisted FQDNs",
)
def test_recommender_blocks_trailing_dot_blacklist() -> None:
    pass


@scenario(
    FEATURE,
    "ResourceRecommendationEngine ignores whitespace-only URLs and deduplicates trimmed URLs",
)
def test_recommender_trims_and_dedups_urls() -> None:
    pass


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


class _NotebookWithNullDocs:
    def __init__(self, sources: list[SourceDocument]) -> None:
        self.title = "NullDocsNB"
        self.documents = None
        self.sources = sources


@given("a custom notebook object with documents set to None and populated sources")
def given_null_docs_notebook(ctx: dict[str, Any]) -> None:
    ctx["nb"] = _NotebookWithNullDocs(
        sources=[SourceDocument(id="s1", title="Fallback Doc", content="Valid fallback content")]
    )


@when("multi-notebook consolidation runs in dry-run mode")
def when_consolidation_runs(ctx: dict[str, Any]) -> None:
    engine = MultiNotebookConsolidationEngine()
    ctx["result"] = engine.consolidate_multi_notebooks(
        source_notebooks=[ctx["nb"]],
        target_notebook_name="Merged Iter12",
        dry_run=True,
    )


@then("the consolidated result includes the document from sources")
def then_consolidated_includes_source(ctx: dict[str, Any]) -> None:
    result = ctx["result"]
    assert len(result.original_documents) == 1
    assert result.original_documents[0].id == "s1"


@given("a transcription waterfall with whitespace-only config Gemini key and valid env key")
def given_waterfall_whitespace_key(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    fake_env_key = "fake-iter12-env-key"  # pragma: allowlist secret
    monkeypatch.setenv("GEMINI_API_KEY", fake_env_key)
    seen_keys: list[str] = []

    def _gemini_stub(_url: str, key: str) -> str:
        seen_keys.append(key)
        return "Transcript from env key"

    ctx["seen_keys"] = seen_keys
    ctx["expected_key"] = fake_env_key
    ctx["waterfall"] = MediaTranscriptionWaterfall(
        config=AppConfig(gemini_api_key="   "),
        gemini_client=_gemini_stub,
    )


@when("media transcription runs for an uncaptioned URL")
def when_transcription_runs_uncaptioned(ctx: dict[str, Any]) -> None:
    ctx["result"] = ctx["waterfall"].transcribe(
        "https://example.org/podcast/episode-1",
        allow_jit_auth=False,
    )


@then("the Gemini API tier succeeds using the environment key")
def then_gemini_tier_used_env_key(ctx: dict[str, Any]) -> None:
    assert ctx["result"].tier_used == TranscriptionTier.GEMINI_API
    assert ctx["seen_keys"] == [ctx["expected_key"]]


@given("a transcription waterfall with a stubbed fetcher returning WEBVTT content")
def given_waterfall_vimeo_spoof(ctx: dict[str, Any]) -> None:
    ctx["fetcher_called"] = False

    def _fetcher(_url: str) -> str:
        ctx["fetcher_called"] = True
        return "WEBVTT\n\n00:00:00.000 --> 00:00:02.000\nSpoofed caption\n"

    stt = MagicMock()
    stt.is_available.return_value = False
    ctx["fetcher"] = _fetcher
    ctx["waterfall"] = MediaTranscriptionWaterfall(stt_engine=stt)


@when("media transcription runs for a URL with vimeo.com only in the query string")
def when_transcription_runs_spoofed_url(ctx: dict[str, Any]) -> None:
    ctx["error"] = None
    try:
        ctx["waterfall"].transcribe(
            "https://evil.example/?redirect=https://vimeo.com/12345",
            allow_jit_auth=False,
            fetcher=ctx["fetcher"],
        )
    except MediaExtractionError as exc:
        ctx["error"] = exc


@then("native Vimeo captions are not treated as a match")
def then_vimeo_spoof_rejected(ctx: dict[str, Any]) -> None:
    assert ctx["fetcher_called"] is False
    assert isinstance(ctx["error"], MediaExtractionError)


@given("a transcription waterfall with an available local whisper engine and mock downloader")
def given_waterfall_overlong_url(ctx: dict[str, Any]) -> None:
    downloaded: list[str] = []

    def _downloader(url: str, path: Path) -> None:
        downloaded.append(url)
        path.write_bytes(b"audio")

    stt = MagicMock()
    stt.is_available.return_value = True
    stt.model_size = "tiny"
    stt.transcribe.return_value = "Recovered transcript"
    ctx["downloaded"] = downloaded
    ctx["waterfall"] = MediaTranscriptionWaterfall(
        stt_engine=stt,
        audio_downloader=_downloader,
    )


@when("local whisper transcription runs for an overlong HTTP URL")
def when_local_whisper_overlong_url(ctx: dict[str, Any]) -> None:
    long_url = "https://example.org/media/" + ("a" * 320) + ".mp3"
    ctx["long_url"] = long_url
    ctx["result"] = ctx["waterfall"].transcribe(long_url, allow_jit_auth=False)


@then("the audio downloader is invoked without raising OSError")
def then_downloader_called(ctx: dict[str, Any]) -> None:
    assert ctx["downloaded"] == [ctx["long_url"]]
    assert ctx["result"].tier_used == TranscriptionTier.LOCAL_FASTER_WHISPER


@when("a SubprocessGuard is constructed with NaN default timeout")
def when_guard_nan_timeout(ctx: dict[str, Any]) -> None:
    ctx["error"] = None
    try:
        SubprocessGuard(default_timeout=math.nan)
    except ValueError as exc:
        ctx["error"] = exc


@then("a ValueError is raised")
def then_value_error_raised(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], ValueError)


@given("a SubprocessGuard running a command whose communicate raises KeyboardInterrupt")
def given_guard_keyboard_interrupt(ctx: dict[str, Any]) -> None:
    ctx["guard"] = SubprocessGuard(default_timeout=5.0)
    mock_proc = MagicMock()
    mock_proc.pid = 424242
    mock_proc.communicate.side_effect = KeyboardInterrupt("simulated cancel")
    ctx["mock_proc"] = mock_proc


@when("SubprocessGuard executes the command")
def when_guard_executes_command(ctx: dict[str, Any]) -> None:
    guard: SubprocessGuard = ctx["guard"]
    ctx["error"] = None
    ctx["terminated_pids"] = []

    def _record_terminate(pid: int) -> None:
        ctx["terminated_pids"].append(pid)

    with (
        patch.object(subprocess, "Popen", return_value=ctx["mock_proc"]),
        patch.object(SubprocessGuard, "_terminate_process_tree", side_effect=_record_terminate),
    ):
        try:
            guard.run(["echo", "hello"])
        except KeyboardInterrupt as exc:
            ctx["error"] = exc


@then("the process tree termination hook is called and KeyboardInterrupt propagates")
def then_terminate_called_and_interrupt_propagates(ctx: dict[str, Any]) -> None:
    assert ctx["terminated_pids"] == [424242]
    assert isinstance(ctx["error"], KeyboardInterrupt)


@given("a ParallelExtractor with a crawl delay configured for lowercase example.com")
def given_parallel_extractor_delay(ctx: dict[str, Any]) -> None:
    policy = MagicMock(spec=EthicalCrawlingPolicy)
    policy.get_crawl_delay.return_value = 0.0
    ctx["extractor"] = ParallelExtractor(max_workers=2, policy=policy, use_process_pool=False)
    ctx["delay"] = 0.08


@when("fetch_urls_async requests mixed-case URLs for the same domain")
def when_fetch_mixed_case_urls(ctx: dict[str, Any]) -> None:
    def _handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=f"ok:{request.url}")

    async def _run() -> Any:
        transport = httpx.MockTransport(_handler)
        async with httpx.AsyncClient(transport=transport) as client:
            return await ctx["extractor"].fetch_urls_async(
                ["https://Example.COM/one", "https://example.com/two"],
                crawl_delays={"example.com": ctx["delay"]},
                http_client=client,
            )

    ctx["result"] = asyncio.run(_run())


@then("the second request waits at least the configured crawl delay")
def then_second_request_delayed(ctx: dict[str, Any]) -> None:
    timestamps = sorted(ctx["result"].fetch_timestamps.values())
    assert len(timestamps) == 2
    assert (timestamps[1] - timestamps[0]) >= (ctx["delay"] * 0.8)


def _allow_all_policy() -> MagicMock:
    policy = MagicMock(spec=EthicalCrawlingPolicy)
    policy.can_fetch.return_value = True
    return policy


@given("a ResourceRecommendationEngine with untrusted-spam.example blacklisted")
def given_recommender_blacklist(ctx: dict[str, Any]) -> None:
    candidates = [
        {
            "url": "https://untrusted-spam.example./article",
            "title": "Spam Trailing Dot",
            "snippet": "Should be blocked",
            "relevance_score": 0.95,
        },
        {
            "url": "https://trusted-docs.example/guide",
            "title": "Trusted Guide",
            "snippet": "Should pass",
            "relevance_score": 0.90,
        },
    ]
    ctx["engine"] = ResourceRecommendationEngine(
        domain_blacklist=["untrusted-spam.example"],
        ethical_policy=_allow_all_policy(),
        search_adapter=lambda _q: candidates,
    )


@when("recommend_resources evaluates a candidate URL with a trailing dot hostname")
def when_recommender_evaluates_trailing_dot(ctx: dict[str, Any]) -> None:
    ctx["results"] = ctx["engine"].recommend_resources("Research", "guide")


@then("the trailing-dot blacklisted candidate is excluded")
def then_trailing_dot_blocked(ctx: dict[str, Any]) -> None:
    urls = [item.url for item in ctx["results"]]
    assert urls == ["https://trusted-docs.example/guide"]


@given("a ResourceRecommendationEngine with whitespace-only and padded duplicate candidate URLs")
def given_recommender_whitespace_dups(ctx: dict[str, Any]) -> None:
    candidates = [
        {
            "url": "   ",
            "title": "Blank URL",
            "snippet": "Should be skipped",
            "relevance_score": 0.99,
        },
        {
            "url": "  https://trusted-docs.example/unique  ",
            "title": "Padded URL",
            "snippet": "First copy",
            "relevance_score": 0.90,
        },
        {
            "url": "https://trusted-docs.example/unique",
            "title": "Unpadded Duplicate",
            "snippet": "Second copy",
            "relevance_score": 0.88,
        },
    ]
    ctx["engine"] = ResourceRecommendationEngine(
        ethical_policy=_allow_all_policy(),
        search_adapter=lambda _q: candidates,
    )


@when("recommend_resources filters the candidate list")
def when_recommender_filters_whitespace(ctx: dict[str, Any]) -> None:
    ctx["results"] = ctx["engine"].recommend_resources("Research", "unique")


@then("only one recommendation is returned with the trimmed URL")
def then_single_trimmed_recommendation(ctx: dict[str, Any]) -> None:
    urls = [item.url for item in ctx["results"]]
    assert urls == ["https://trusted-docs.example/unique"]

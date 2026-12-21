"""BDD regression tests for edge cases in high-risk services (WS-5)."""

from __future__ import annotations

import json
import math
import tracemalloc
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import patch

import httpx
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContextMetadata, SourceDocument
from notebookbridge.domain.watchlist import (
    SourceChangeStatus,
    WatchlistEntry,
)
from notebookbridge.services.audio_downloader import MediaExtractionError
from notebookbridge.services.session_recovery import (
    SessionCheckpoint,
    SessionRecoveryEngine,
)
from notebookbridge.services.streaming_compactor import StreamingCompactor
from notebookbridge.services.target_pull import (
    PullConflictPolicy,
    TargetPullService,
    _derive_expected_filename,
)
from notebookbridge.services.transcription_waterfall import MediaTranscriptionWaterfall
from notebookbridge.services.validation import PreflightValidator
from notebookbridge.services.watchlist_monitor import WatchlistMonitorService, _should_poll
from notebookbridge.services.web_discovery import WebResourceDiscoveryService

scenarios("../../features/sources_discovery/high_risk_services_edge_cases.feature")


class _StubTargetProvider:
    def __init__(self, docs: list[SourceDocument]) -> None:
        self._docs = docs
        self.last_pull_warnings: list[str] = []
        self.last_pull_metadata: dict[str, dict[str, str]] = {}

    def target_name(self) -> str:
        return "notebooklm"

    def pull_sources(self, _destination_id: str) -> list[SourceDocument]:
        return list(self._docs)


class _EmptyWhisperEngine:
    model_size = "tiny"

    def is_available(self) -> bool:
        return True

    def transcribe(self, _path: str) -> str:
        return "   "


class _NoneSummarizer:
    def select_notebook(self, name: str) -> str:
        return f"nb_{name}"

    def upload_source(self, _notebook_id: str, _doc: SourceDocument) -> None:
        return None

    def summarize_changes(
        self, _notebook_id: str, _docs: list[SourceDocument], *, prompt: str = ""
    ) -> Any:
        _ = prompt
        return None


# --- SessionRecoveryEngine scenarios ---


@given(
    "a session recovery checkpoint file containing invalid UTF-8 bytes",
    target_fixture="recovery_engine",
)
def given_invalid_utf8_checkpoint(tmp_path: Path) -> SessionRecoveryEngine:
    ckpt_path = tmp_path / "checkpoint.json"
    ckpt_path.write_bytes(b"\xff\xfe\x80\x81")
    return SessionRecoveryEngine(ckpt_path)


@when("I load the checkpoint", target_fixture="loaded_ckpt")
def when_load_checkpoint(recovery_engine: SessionRecoveryEngine) -> SessionCheckpoint | None:
    return recovery_engine.load_checkpoint()


@then("the loaded checkpoint is None and the file is purged")
def then_loaded_none_and_purged(
    recovery_engine: SessionRecoveryEngine,
    loaded_ckpt: SessionCheckpoint | None,
) -> None:
    assert loaded_ckpt is None
    assert not recovery_engine.file_path.exists()


@given("a session recovery engine", target_fixture="recovery_engine")
def given_recovery_engine(tmp_path: Path) -> SessionRecoveryEngine:
    return SessionRecoveryEngine(tmp_path / "checkpoint.json")


@when(
    "I load checkpoints with invalid field types or NaN timestamps",
    target_fixture="malformed_results",
)
def when_load_malformed_checkpoints(
    recovery_engine: SessionRecoveryEngine,
) -> list[tuple[SessionCheckpoint | None, bool]]:
    payloads = [
        {"session_id": "s1", "current_step": "init", "completed_source_ids": "not-a-list"},
        {"session_id": "s1", "current_step": "init", "completed_source_ids": [1, 2]},
        {"session_id": "s1", "current_step": "init", "config_hash": 123},
        {"session_id": "s1", "current_step": "init", "in_flight_source_id": 99},
        {"session_id": "s1", "current_step": "init", "started_at": math.nan},
        {"session_id": "s1", "current_step": "init", "ttl_timestamp": math.nan},
        {"session_id": "s1", "current_step": "init", "ttl_timestamp": math.inf},
    ]
    results: list[tuple[SessionCheckpoint | None, bool]] = []
    for payload in payloads:
        recovery_engine.file_path.write_text(json.dumps(payload), encoding="utf-8")
        loaded = recovery_engine.load_checkpoint()
        results.append((loaded, recovery_engine.file_path.exists()))
    return results


@then("every malformed checkpoint is rejected and purged")
def then_all_malformed_rejected(
    malformed_results: list[tuple[SessionCheckpoint | None, bool]],
) -> None:
    assert len(malformed_results) == 7
    for loaded, exists in malformed_results:
        assert loaded is None
        assert not exists


@given(
    "a session recovery engine whose file replace always raises OSError",
    target_fixture="recovery_engine",
)
def given_failing_replace_engine(tmp_path: Path) -> SessionRecoveryEngine:
    return SessionRecoveryEngine(tmp_path / "checkpoint.json")


@when("I attempt to persist a checkpoint", target_fixture="persist_error")
def when_attempt_persist(recovery_engine: SessionRecoveryEngine) -> Exception | None:
    ckpt = SessionCheckpoint(
        session_id="s1",
        config_hash="abc",
        started_at=100.0,
        current_step="init",
    )
    with (
        patch.object(Path, "replace", side_effect=OSError("locked")),
        patch("notebookbridge.services.session_recovery.time.sleep"),
    ):
        try:
            recovery_engine.persist(ckpt)
        except OSError as exc:
            return exc
    return None


@then("OSError is raised and no orphan temp files remain")
def then_oserror_and_no_tmp(
    recovery_engine: SessionRecoveryEngine,
    persist_error: Exception | None,
) -> None:
    assert isinstance(persist_error, OSError)
    tmp_files = list(recovery_engine.file_path.parent.glob("*.tmp.*"))
    assert tmp_files == []


# --- TargetPullService scenarios ---


@given(
    "a target pull workspace and a provider returning a traversal filename",
    target_fixture="pull_ctx",
)
def given_pull_traversal_ctx(tmp_path: Path) -> dict[str, Any]:
    ws = tmp_path / "ws"
    state = tmp_path / "state"
    ws.mkdir()
    state.mkdir()
    svc = TargetPullService(state_dir=state)
    traversal_doc = SourceDocument(
        id="doc_trav",
        title="Safe Doc",
        content="body",
        metadata=ContextMetadata(title="Safe Doc", filename="../../evil.md"),
    )
    return {"service": svc, "ws": ws, "doc": traversal_doc}


@when("I derive the filename and pull from an empty remote", target_fixture="pull_ctx")
def when_derive_and_pull_empty(pull_ctx: dict[str, Any]) -> dict[str, Any]:
    pull_ctx["safe_name"] = _derive_expected_filename(pull_ctx["doc"])
    pull_ctx["empty_result"] = pull_ctx["service"].preview_pull(
        _StubTargetProvider([]),
        "nb-empty",
        pull_ctx["ws"],
    )
    return pull_ctx


@then("the filename is stripped to a safe basename and empty pull returns no documents")
def then_safe_basename_and_empty_pull(pull_ctx: dict[str, Any]) -> None:
    assert pull_ctx["safe_name"] == "evil.md"
    empty = pull_ctx["empty_result"]
    assert empty.pulled_documents == []
    assert empty.new_documents == []


@given(
    "a target pull workspace with a local conflicting file",
    target_fixture="dup_pull_ctx",
)
def given_dup_pull_ctx(tmp_path: Path) -> dict[str, Any]:
    ws = tmp_path / "ws"
    state = tmp_path / "state"
    ws.mkdir()
    state.mkdir()
    svc = TargetPullService(state_dir=state)
    local_doc = SourceDocument(id="same_id", title="Local Doc", content="local body")
    svc.library_service.write_source(local_doc, ws)
    ident_doc = SourceDocument(id="ident_id", title="Ident Doc", content="same body")
    svc.library_service.write_source(ident_doc, ws)
    return {"service": svc, "ws": ws, "ident_doc": ident_doc}


@when(
    "a remote pull returns duplicate identical IDs and multiple conflicting entries",
    target_fixture="dup_pull_ctx",
)
def when_dup_remote_pull(dup_pull_ctx: dict[str, Any]) -> dict[str, Any]:
    docs = [
        SourceDocument(id="ident_id", title="Ident Doc", content="same body"),
        SourceDocument(id="ident_id", title="Ident Doc", content="same body"),
        SourceDocument(id="same_id", title="Local Doc", content="remote body 1"),
        SourceDocument(id="same_id", title="Local Doc", content="remote body 2"),
    ]
    dup_pull_ctx["result"] = dup_pull_ctx["service"].execute_pull(
        _StubTargetProvider(docs),
        "nb-1",
        dup_pull_ctx["ws"],
        conflict_policy=PullConflictPolicy.KEEP_BOTH,
    )
    return dup_pull_ctx


@then("linked source IDs are unique and each keep-both proposal has a distinct path")
def then_unique_linked_and_distinct_paths(dup_pull_ctx: dict[str, Any]) -> None:
    res = dup_pull_ctx["result"]
    assert res.linked_source_ids.count("ident_id") == 1
    assert len(res.written_paths) == 2
    assert res.written_paths[0] != res.written_paths[1]


# --- WatchlistMonitorService scenarios ---


@given(
    "a watchlist entry checked 10 seconds ago with a 3600 second interval",
    target_fixture="wl_entry",
)
def given_recent_wl_entry() -> WatchlistEntry:
    last = (datetime.now(UTC) - timedelta(seconds=10)).isoformat()
    return WatchlistEntry(
        entry_id="wl_recent",
        target_uri="https://example.com/feed",
        title="Recent",
        interval_seconds=3600,
        last_checked_at=last,
    )


@when("I check if it should poll using a naive UTC datetime", target_fixture="should_poll_res")
def when_should_poll_naive(wl_entry: WatchlistEntry) -> bool:
    naive_now = datetime.now(UTC).replace(tzinfo=None)
    return _should_poll(wl_entry, naive_now, force=False)


@then("it returns False")
def then_returns_false(should_poll_res: bool) -> None:  # noqa: FBT001
    assert should_poll_res is False


@given(
    "a watchlist monitor with a recorded prior cycle",
    target_fixture="wl_monitor",
)
def given_wl_monitor_with_prior(tmp_path: Path) -> WatchlistMonitorService:
    repo = AtomicWatchlistRepository(tmp_path / "watchlist.json")

    def _ok_get(_url: str, **_kwargs: Any) -> httpx.Response:
        return httpx.Response(200, text="hello changed world")

    monitor = WatchlistMonitorService(
        repository=repo,
        http_get=_ok_get,
        archive_dir=tmp_path / "archive",
    )
    monitor.register_entry("https://example.com/a", "A")
    monitor.run_cycle(force=True)
    return monitor


@when(
    "I call summarize_and_notify with an explicit empty list",
    target_fixture="empty_summary_res",
)
def when_summarize_explicit_empty(wl_monitor: WatchlistMonitorService) -> list[Any]:
    return wl_monitor.summarize_and_notify(changed_outcomes=[])


@then("no duplicate summary artifacts are generated")
def then_no_duplicate_artifacts(empty_summary_res: list[Any]) -> None:
    assert empty_summary_res == []


@given(
    "a watchlist monitor with a summarizer returning None",
    target_fixture="wl_mixed_monitor",
)
def given_wl_mixed_monitor(tmp_path: Path) -> WatchlistMonitorService:
    repo = AtomicWatchlistRepository(tmp_path / "watchlist.json")

    def _mixed_get(url: str, **_kwargs: Any) -> httpx.Response:
        if "broken" in url:
            msg = "unreachable"
            raise httpx.ConnectError(msg)
        return httpx.Response(200, text="healthy body")

    monitor = WatchlistMonitorService(
        repository=repo,
        http_get=_mixed_get,
        archive_dir=tmp_path / "archive",
        summarizer=_NoneSummarizer(),
    )
    monitor.register_entry("https://broken.example/feed", "Broken")
    monitor.register_entry("https://healthy.example/feed", "Healthy")
    return monitor


@when(
    "I run a cycle with one unreachable entry and one healthy entry",
    target_fixture="mixed_cycle_res",
)
def when_run_mixed_cycle(wl_mixed_monitor: WatchlistMonitorService) -> Any:
    return wl_mixed_monitor.run_cycle(force=True)


@then("the cycle isolates the error and produces a fallback summary artifact")
def then_cycle_isolates_and_summarizes(mixed_cycle_res: Any) -> None:
    assert mixed_cycle_res.checked_count == 2
    assert len(mixed_cycle_res.error_entry_ids) == 1
    assert len(mixed_cycle_res.changed_outcomes) == 1
    assert mixed_cycle_res.changed_outcomes[0].status == SourceChangeStatus.NEW
    assert len(mixed_cycle_res.summary_artifacts) == 1
    assert "What's New Digest" in mixed_cycle_res.summary_artifacts[0].summary_markdown


# --- PreflightValidator scenarios ---


@given("a preflight validator", target_fixture="validator")
def given_validator() -> PreflightValidator:
    return PreflightValidator(min_disk_gb=0.001)


@when(
    "I supply NaN or infinite min_disk_gb or NaN network_timeout",
    target_fixture="validation_outcomes",
)
def when_supply_non_finite(validator: PreflightValidator, tmp_path: Path) -> dict[str, Any]:
    raised_init_nan = False
    raised_init_inf = False
    raised_env_nan = False
    try:
        PreflightValidator(min_disk_gb=math.nan)
    except ValidationError:
        raised_init_nan = True
    try:
        PreflightValidator(min_disk_gb=math.inf)
    except ValidationError:
        raised_init_inf = True
    try:
        validator.check_environment_health(path=tmp_path, min_disk_gb=math.nan)
    except ValidationError:
        raised_env_nan = True

    with patch("notebookbridge.services.validation.httpx.Client") as mock_client:
        mock_client.return_value.__enter__.return_value.get.side_effect = httpx.ConnectError(
            "offline"
        )
        report = validator.run_health_check(
            workspace_dir=tmp_path / "ws",
            state_dir=tmp_path / "st",
            downloads_dir=tmp_path / "dl",
            user_data_dir=tmp_path / "profile",
            network_timeout=math.nan,
        )
        captured_timeouts = [call.kwargs.get("timeout") for call in mock_client.call_args_list]

    return {
        "raised_init_nan": raised_init_nan,
        "raised_init_inf": raised_init_inf,
        "raised_env_nan": raised_env_nan,
        "report": report,
        "captured_timeouts": captured_timeouts,
    }


@then(
    "non-finite min_disk_gb raises ValidationError and run_health_check completes "
    "with finite bounds"
)
def then_non_finite_rejected_and_clamped(validation_outcomes: dict[str, Any]) -> None:
    assert validation_outcomes["raised_init_nan"] is True
    assert validation_outcomes["raised_init_inf"] is True
    assert validation_outcomes["raised_env_nan"] is True
    assert len(validation_outcomes["report"].probes) == 6
    assert all(
        math.isfinite(t) and 0.1 <= t <= 1.0 for t in validation_outcomes["captured_timeouts"]
    )


# --- MediaTranscriptionWaterfall scenarios ---


@given(
    "a transcription waterfall where Vimeo fetcher returns None and whisper returns empty text",
    target_fixture="waterfall",
)
def given_waterfall_empty_whisper() -> MediaTranscriptionWaterfall:
    return MediaTranscriptionWaterfall(
        stt_engine=_EmptyWhisperEngine(),  # type: ignore[arg-type]
        audio_downloader=lambda _url, path: path.write_bytes(b"fake"),
    )


@when("I transcribe the Vimeo URL", target_fixture="waterfall_error")
def when_transcribe_vimeo(waterfall: MediaTranscriptionWaterfall) -> MediaExtractionError | None:
    try:
        waterfall.transcribe(
            "https://vimeo.com/123456",
            allow_jit_auth=False,
            fetcher=lambda _u: None,  # type: ignore[arg-type,return-value]
        )
    except MediaExtractionError as exc:
        return exc
    return None


@then("MediaExtractionError clearly reports that local faster-whisper returned an empty transcript")
def then_waterfall_error_accurate(waterfall_error: MediaExtractionError | None) -> None:
    assert waterfall_error is not None
    assert "empty transcript" in str(waterfall_error).lower()


# --- WebResourceDiscoveryService scenarios ---


@given(
    'a web discovery service blacklisting "spam.example"',
    target_fixture="discovery_svc",
)
def given_discovery_svc() -> WebResourceDiscoveryService:
    def _adapter(_query: str) -> list[Any]:
        return [
            "not-a-dict",
            {"url": None},
            {"url": "   "},
            {"url": "https://spam.example:8443/ad", "relevance_score": 1.0},
            {
                "url": "https://user:pass@sub.spam.example/ad",  # pragma: allowlist secret
                "relevance_score": 1.0,
            },
            {"url": "https://good.example/doc/", "title": "Good", "relevance_score": 0.9},
            {"url": "https://GOOD.EXAMPLE/doc#frag", "title": "Good Dup", "relevance_score": 0.9},
            {"url": "https://bool.example/item", "title": "Irrelevant", "relevance_score": True},
        ]

    return WebResourceDiscoveryService(
        domain_blacklist=["spam.example"],
        search_adapter=_adapter,
    )


@when(
    "I check blacklisted URLs with ports or userinfo and discover candidates "
    "with malformed entries",
    target_fixture="discovery_out",
)
def when_discover_edge_cases(discovery_svc: WebResourceDiscoveryService) -> dict[str, Any]:
    docs = [SourceDocument(id="d1", title="Quantum Computing", content="quantum qubits circuits")]
    candidates = discovery_svc.discover_candidates(docs, min_relevance=0.6)
    return {
        "port_blocked": discovery_svc.is_blacklisted("https://spam.example:8080/x"),
        "userinfo_blocked": discovery_svc.is_blacklisted("https://a@sub.spam.example/x"),
        "candidates": candidates,
    }


@then(
    "blacklisted variants are blocked, malformed items are skipped, bool scores are ignored, "
    "and canonical URLs are deduplicated"
)
def then_discovery_edge_cases_ok(discovery_out: dict[str, Any]) -> None:
    assert discovery_out["port_blocked"] is True
    assert discovery_out["userinfo_blocked"] is True
    urls = [c.url for c in discovery_out["candidates"]]
    assert urls == ["https://good.example/doc/"]


# --- StreamingCompactor scenarios ---


@given(
    "a streaming compactor initialized with a valid chunk size",
    target_fixture="compactor",
)
def given_compactor() -> StreamingCompactor:
    return StreamingCompactor(chunk_size_bytes=64)


@when(
    "I pass a non-positive chunk size or a stream that raises mid-iteration",
    target_fixture="compactor_err_ctx",
)
def when_compactor_invalid_and_error(compactor: StreamingCompactor) -> dict[str, Any]:
    zero_raised = False
    neg_raised = False
    try:
        StreamingCompactor(chunk_size_bytes=0)
    except ValueError:
        zero_raised = True
    try:
        StreamingCompactor(chunk_size_bytes=-10)
    except ValueError:
        neg_raised = True

    was_tracing = tracemalloc.is_tracing()
    if was_tracing:
        tracemalloc.stop()

    def _failing_stream() -> Any:
        yield SourceDocument(id="d1", title="T", content="hello")
        msg = "boom"
        raise RuntimeError(msg)

    stream_failed = False
    try:
        compactor.process_stream(_failing_stream())
    except RuntimeError:
        stream_failed = True
    tracing_after_error = tracemalloc.is_tracing()

    if was_tracing and not tracemalloc.is_tracing():
        tracemalloc.start()

    return {
        "zero_raised": zero_raised,
        "neg_raised": neg_raised,
        "stream_failed": stream_failed,
        "tracing_after_error": tracing_after_error,
    }


@then("non-positive chunk size raises ValueError and tracemalloc tracing state is preserved")
def then_compactor_error_handled(compactor_err_ctx: dict[str, Any]) -> None:
    assert compactor_err_ctx["zero_raised"] is True
    assert compactor_err_ctx["neg_raised"] is True
    assert compactor_err_ctx["stream_failed"] is True
    assert compactor_err_ctx["tracing_after_error"] is False


@given(
    "a streaming compactor with a 16 byte chunk size",
    target_fixture="small_compactor",
)
def given_small_compactor() -> StreamingCompactor:
    return StreamingCompactor(chunk_size_bytes=16)


@when(
    "I process an empty stream and then repeatedly process a large multi-byte document",
    target_fixture="stream_ctx",
)
def when_process_empty_and_multibyte(small_compactor: StreamingCompactor) -> dict[str, Any]:
    empty_docs, empty_report = small_compactor.process_stream([])
    text = "Unicode café naïve 日本語 🚀 " * 10
    doc = SourceDocument(id="u1", title="UTF8", content=text)
    first_docs, first_report = small_compactor.process_stream([doc])
    second_docs, second_report = small_compactor.process_stream([doc])
    return {
        "empty_docs": empty_docs,
        "empty_report": empty_report,
        "first_docs": first_docs,
        "first_report": first_report,
        "second_docs": second_docs,
        "second_report": second_report,
    }


@then("empty stream yields zero docs and repeated calls are isolated and preserve UTF-8 text")
def then_empty_and_repeated_ok(stream_ctx: dict[str, Any]) -> None:
    assert stream_ctx["empty_docs"] == []
    assert stream_ctx["empty_report"].total_documents_processed == 0
    assert stream_ctx["first_report"].chunks_processed > 1
    assert stream_ctx["first_report"].paragraphs_deduplicated == 0
    assert stream_ctx["second_report"].paragraphs_deduplicated == 0
    assert "café naïve 日本語 🚀" in stream_ctx["first_docs"][0].content
    assert stream_ctx["first_docs"][0].content == stream_ctx["second_docs"][0].content

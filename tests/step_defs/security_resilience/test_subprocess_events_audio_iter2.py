"""BDD step definitions for iteration 2 subprocess, auth, audio, metrics, and event hub fixes."""

from __future__ import annotations

import importlib
import math
import sys
import threading
import time
import warnings
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock, patch

import pytest
from pytest_bdd import given, scenario, then, when

if TYPE_CHECKING:
    import pathlib

from notebookbridge.services.audio_downloader import (
    AudioSTTFallbackPipeline,
    MediaExtractionError,
)
from notebookbridge.services.auth_sessions import (
    AuthSessionManager,
    ProviderKind,
    is_authenticated_provider_url,
)
from notebookbridge.services.event_hub import EventHub, PipelineEvent
from notebookbridge.services.hardened_event_hub import HardenedEventHub
from notebookbridge.services.metrics_service import SystemMetricsCollector
from notebookbridge.services.subprocess_guard import (
    SubprocessGuard,
    SubprocessTimeoutError,
)

FEATURE_FILE = "../../features/security_resilience/subprocess_events_audio_iter2.feature"
SYNTHETIC_SECRET = "SyntheticImapPass123!"  # noqa: S105  # pragma: allowlist secret


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared scenario context dictionary."""
    return {}


@scenario(
    FEATURE_FILE,
    "SubprocessGuard run_func returns timeout promptly without waiting for hung callable",
)
def test_run_func_timeout_returns_promptly() -> None:
    """Scenario: run_func returns promptly on timeout."""


@scenario(
    FEATURE_FILE,
    "SubprocessGuard run decodes UTF-8 output safely in text mode",
)
def test_run_text_mode_utf8_decoding() -> None:
    """Scenario: SubprocessGuard defaults to UTF-8 with replacement in text mode."""


@scenario(
    FEATURE_FILE,
    "is_authenticated_provider_url rejects spoofed lookalike domains",
)
def test_auth_url_rejects_spoofed_domains() -> None:
    """Scenario: is_authenticated_provider_url validates hostname, not substring."""


@scenario(
    FEATURE_FILE,
    "test_imap_connection redacts password from failure message",
)
def test_imap_failure_redacts_password() -> None:
    """Scenario: test_imap_connection never leaks password in status message."""


@scenario(
    FEATURE_FILE,
    "cancel_active_auth safely terminates active process under lock",
)
def test_cancel_active_auth_thread_safe() -> None:
    """Scenario: cancel_active_auth acquires auth lock safely."""


@scenario(
    FEATURE_FILE,
    "AudioSTTFallbackPipeline rejects zero-byte cached audio and re-downloads",
)
def test_audio_downloader_redownloads_zero_byte_file() -> None:
    """Scenario: zero-byte cached audio is replaced by re-downloading."""


@scenario(
    FEATURE_FILE,
    "AudioSTTFallbackPipeline sanitizes traversal and unsafe URL filenames",
)
def test_audio_downloader_sanitizes_paths() -> None:
    """Scenario: URL filename sanitization prevents path traversal."""


@scenario(
    FEATURE_FILE,
    "AudioSTTFallbackPipeline cleans up partial audio file when downloader fails",
)
def test_audio_downloader_cleans_up_partial_file() -> None:
    """Scenario: failed downloads do not leave partial audio files behind."""


@scenario(
    FEATURE_FILE,
    "SystemMetricsCollector handles psutil failure and non-finite fallback values",
)
def test_metrics_collector_handles_failures_and_nan() -> None:
    """Scenario: SystemMetricsCollector handles psutil errors and NaN gracefully."""


@scenario(
    FEATURE_FILE,
    "EventHub respects zero max_history and zero limit without returning all events",
)
def test_event_hub_zero_history_and_limit() -> None:
    """Scenario: EventHub handles max_history=0 and limit=0 without returning all events."""


@scenario(
    FEATURE_FILE,
    "EventHub and HardenedEventHub safely skip coroutine subscribers in publish_sync",
)
def test_event_hubs_skip_coroutines_in_publish_sync() -> None:
    """Scenario: publish_sync does not leak unawaited coroutine objects."""


@scenario(
    FEATURE_FILE,
    "EventHub and HardenedEventHub handle concurrent subscribe and publish_sync safely",
)
def test_event_hubs_thread_safe_subscribe_publish() -> None:
    """Scenario: concurrent subscribe/unsubscribe/publish_sync raises no errors."""


# --- SubprocessGuard steps ---


@given("a SubprocessGuard with a 0.05 second default timeout")
def given_guard_005s(context: dict[str, Any]) -> None:
    context["guard"] = SubprocessGuard(default_timeout=0.05)


@when("invoking run_func on a callable that sleeps for 2 seconds")
def when_run_func_sleeps(context: dict[str, Any]) -> None:
    guard: SubprocessGuard = context["guard"]
    start = time.monotonic()
    with pytest.raises(SubprocessTimeoutError) as exc_info:
        guard.run_func(time.sleep, 2.0, timeout=0.05)
    context["elapsed"] = time.monotonic() - start
    context["timeout_exc"] = exc_info.value


@then("it should raise SubprocessTimeoutError in under 0.5 seconds")
def then_timeout_prompt(context: dict[str, Any]) -> None:
    assert isinstance(context["timeout_exc"], SubprocessTimeoutError)
    assert context["elapsed"] < 0.5


@given("a SubprocessGuard with a 5 second default timeout")
def given_guard_5s(context: dict[str, Any]) -> None:
    context["guard"] = SubprocessGuard(default_timeout=5.0)


@when("running a text-mode Python command that prints UTF-8 characters")
def when_run_utf8_command(context: dict[str, Any]) -> None:
    guard: SubprocessGuard = context["guard"]
    script = "import sys; sys.stdout.buffer.write('cafe \\u00e9\\n'.encode('utf-8'))"
    context["result"] = guard.run([sys.executable, "-c", script], text=True)


@then("the command should succeed and preserve the UTF-8 output")
def then_utf8_output_preserved(context: dict[str, Any]) -> None:
    result = context["result"]
    assert result.returncode == 0
    assert "cafe \u00e9" in result.stdout


# --- AuthSessionManager steps ---


@when("checking authenticated URLs containing spoofed NotebookLM hostnames")
def when_check_spoofed_urls(context: dict[str, Any]) -> None:
    samples = {
        "https://notebooklm.google.com/notebook/123": True,
        "https://evil.example/?next=https://notebooklm.google.com": False,
        "https://notebooklm.google.com.evil.example/": False,
        "https://accounts.google.com/ServiceLogin?continue=https://notebooklm.google.com": False,
    }
    context["url_results"] = {
        url: is_authenticated_provider_url(url, ProviderKind.NOTEBOOKLM) for url in samples
    }
    context["url_expected"] = samples


@then("only genuine NotebookLM hostnames should be accepted")
def then_only_genuine_accepted(context: dict[str, Any]) -> None:
    assert context["url_results"] == context["url_expected"]


@given("an AuthSessionManager with a failing IMAP client that echoes the password")
def given_auth_mgr_failing_imap(context: dict[str, Any]) -> None:
    context["auth_mgr"] = AuthSessionManager()

    def failing_factory(_host: str, _port: int, timeout: float = 10.0) -> Any:  # noqa: ARG001
        client = MagicMock()
        client.login.side_effect = RuntimeError(f"bad credentials for {SYNTHETIC_SECRET}")
        return client

    context["client_factory"] = failing_factory


@when("testing an IMAP connection with a synthetic password")
def when_test_imap_connection(context: dict[str, Any]) -> None:
    mgr: AuthSessionManager = context["auth_mgr"]
    context["imap_status"] = mgr.test_imap_connection(
        "imap.example.com",
        "user@example.com",
        SYNTHETIC_SECRET,
        client_factory=context["client_factory"],
    )


@then("the returned status message should redact the password")
def then_password_redacted(context: dict[str, Any]) -> None:
    status = context["imap_status"]
    assert status.status == "failed"
    assert SYNTHETIC_SECRET not in status.message
    assert "***" in status.message


@given("an AuthSessionManager with an active mock browser process")
def given_auth_mgr_with_process(context: dict[str, Any]) -> None:
    mgr = AuthSessionManager()
    proc = MagicMock()
    proc.poll.return_value = None
    mgr._active_browser_process = proc  # noqa: SLF001
    context["auth_mgr"] = mgr
    context["mock_proc"] = proc


@when("cancel_active_auth is invoked concurrently")
def when_cancel_concurrent(context: dict[str, Any]) -> None:
    mgr: AuthSessionManager = context["auth_mgr"]
    errors: list[Exception] = []

    def worker() -> None:
        try:
            mgr.cancel_active_auth()
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=2.0)
    context["errors"] = errors


@then("the process should be terminated without raising errors")
def then_process_terminated(context: dict[str, Any]) -> None:
    assert context["errors"] == []
    assert context["mock_proc"].terminate.called


# --- AudioSTTFallbackPipeline steps ---


@given("a zero-byte audio file exists in the downloads directory")
def given_zero_byte_audio(context: dict[str, Any], tmp_path: pathlib.Path) -> None:
    downloads_dir = tmp_path / "downloads"
    downloads_dir.mkdir(parents=True, exist_ok=True)
    audio_file = downloads_dir / "ep.mp3"
    audio_file.write_bytes(b"")
    context["downloads_dir"] = downloads_dir
    context["audio_file"] = audio_file
    context["download_calls"] = 0


@when("processing the media URL through AudioSTTFallbackPipeline")
def when_process_audio_url(context: dict[str, Any]) -> None:
    def fake_downloader(_url: str, dest: pathlib.Path) -> None:
        context["download_calls"] = context.get("download_calls", 0) + 1
        dest.write_bytes(b"VALID_AUDIO_BYTES")

    def fake_stt(_path: str) -> str:
        return "transcribed text"

    pipeline = AudioSTTFallbackPipeline(stt_engine=fake_stt, downloader=fake_downloader)
    context["result"] = pipeline.process_audio_fallback(
        "https://example.com/media/ep.mp3",
        context["downloads_dir"],
    )


@then("the downloader should be invoked to replace the empty audio file")
def then_downloader_replaced_empty(context: dict[str, Any]) -> None:
    assert context["download_calls"] == 1
    assert context["audio_file"].read_bytes() == b"VALID_AUDIO_BYTES"


@given("an AudioSTTFallbackPipeline instance")
def given_audio_pipeline(context: dict[str, Any], tmp_path: pathlib.Path) -> None:
    context["pipeline"] = AudioSTTFallbackPipeline()
    context["target_dir"] = (tmp_path / "safe_dir").resolve()
    context["target_dir"].mkdir(parents=True, exist_ok=True)


@when("resolving paths for a media URL containing traversal and unsafe characters")
def when_resolve_unsafe_url_paths(context: dict[str, Any]) -> None:
    pipeline: AudioSTTFallbackPipeline = context["pipeline"]
    target_dir: pathlib.Path = context["target_dir"]
    urls = [
        "https://example.com/%2e%2e/%2e%2e/etc/passwd",
        "https://example.com/sub/..\\\\..\\\\bad:name*?.mp3",
        "https://example.com/..",
    ]
    context["resolved_pairs"] = [pipeline._get_paths(url, target_dir) for url in urls]  # noqa: SLF001


@then("the resolved audio and transcript paths stay inside the target directory")
def then_paths_inside_target_dir(context: dict[str, Any]) -> None:
    target_dir: pathlib.Path = context["target_dir"]
    for audio_path, transcript_path in context["resolved_pairs"]:
        assert audio_path.resolve().parent == target_dir
        assert transcript_path.resolve().parent == target_dir


@given("a downloader that writes partial bytes before raising an error")
def given_partial_failing_downloader(context: dict[str, Any], tmp_path: pathlib.Path) -> None:
    downloads_dir = tmp_path / "partial_downloads"
    downloads_dir.mkdir(parents=True, exist_ok=True)

    def partial_downloader(_url: str, dest: pathlib.Path) -> None:
        dest.write_bytes(b"PARTIAL")
        msg = "connection reset"
        raise OSError(msg)

    context["downloads_dir"] = downloads_dir
    context["audio_file"] = downloads_dir / "broken.mp3"
    context["pipeline"] = AudioSTTFallbackPipeline(
        stt_engine=lambda _p: "unused",
        downloader=partial_downloader,
    )


@when("processing the failing media URL through AudioSTTFallbackPipeline")
def when_process_failing_audio_url(context: dict[str, Any]) -> None:
    pipeline: AudioSTTFallbackPipeline = context["pipeline"]
    with pytest.raises(MediaExtractionError) as exc_info:
        pipeline.process_audio_fallback(
            "https://example.com/media/broken.mp3",
            context["downloads_dir"],
        )
    context["extraction_error"] = exc_info.value


@then("MediaExtractionError is raised and no partial audio file remains")
def then_partial_file_cleaned_up(context: dict[str, Any]) -> None:
    assert isinstance(context["extraction_error"], MediaExtractionError)
    assert not context["audio_file"].exists()


# --- SystemMetricsCollector steps ---


@given("a SystemMetricsCollector instance")
def given_metrics_collector(context: dict[str, Any]) -> None:
    context["collector"] = SystemMetricsCollector()


@when("psutil fails or load average returns NaN")
def when_metrics_faults(context: dict[str, Any]) -> None:
    collector: SystemMetricsCollector = context["collector"]
    bad_psutil = MagicMock()
    bad_psutil.cpu_percent.side_effect = OSError("psutil failure")
    bad_psutil.Process.side_effect = OSError("psutil process failure")
    with patch("notebookbridge.services.metrics_service.importlib.import_module") as mock_imp:
        mock_imp.return_value = bad_psutil
        context["psutil_fail_metrics"] = collector.collect_metrics()

    real_import = importlib.import_module

    def fake_import(name: str, package: str | None = None) -> Any:
        if name == "psutil":
            msg = "no psutil"
            raise ImportError(msg)
        return real_import(name, package)

    with (
        patch("os.getloadavg", return_value=(float("nan"), 0.0, 0.0), create=True),
        patch(
            "notebookbridge.services.metrics_service.importlib.import_module",
            side_effect=fake_import,
        ),
    ):
        context["nan_metrics"] = collector.collect_metrics()


@then("collected metrics return finite non-negative values")
def then_metrics_finite_non_negative(context: dict[str, Any]) -> None:
    for key in ("psutil_fail_metrics", "nan_metrics"):
        m = context[key]
        assert math.isfinite(m.cpu_percent)
        assert 0.0 <= m.cpu_percent <= 100.0
        assert math.isfinite(m.ram_usage_mb)
        assert m.ram_usage_mb >= 0.0


# --- EventHub & HardenedEventHub steps ---


@given("an EventHub with max_history set to 0")
def given_event_hub_zero_history(context: dict[str, Any]) -> None:
    context["hub"] = EventHub(max_history=0)


@when("publishing 3 events synchronously")
def when_publish_three_events(context: dict[str, Any]) -> None:
    hub: EventHub = context["hub"]
    for i in range(3):
        hub.publish_event_sync(f"evt_{i}")


@then("recent events should remain empty")
def then_recent_events_empty(context: dict[str, Any]) -> None:
    assert (
        context["events"] == []
        if "events" in context
        else (context["hub"].get_recent_events() == [])
    )


@given("an EventHub with max_history set to 10 and 3 published events")
def given_event_hub_with_three_events(context: dict[str, Any]) -> None:
    hub = EventHub(max_history=10)
    for i in range(3):
        hub.publish_event_sync(f"evt_{i}")
    context["hub"] = hub


@when("requesting get_recent_events with limit 0")
def when_get_recent_limit_zero(context: dict[str, Any]) -> None:
    context["events"] = context["hub"].get_recent_events(limit=0)


@given("an EventHub and HardenedEventHub with both sync and async subscribers")
def given_hubs_with_sync_and_async(context: dict[str, Any]) -> None:
    received: list[str] = []

    def sync_sub(evt: PipelineEvent) -> None:
        received.append(evt.event_type)

    async def async_sub(_evt: PipelineEvent) -> None:
        return None

    hubs = [EventHub(), HardenedEventHub()]
    for hub in hubs:
        hub.subscribe(sync_sub)
        hub.subscribe(async_sub)
    context["hubs"] = hubs
    context["received"] = received


@when("publishing an event via publish_sync")
def when_publish_sync_with_warnings(context: dict[str, Any]) -> None:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        for hub in context["hubs"]:
            hub.publish_sync(PipelineEvent(event_type="ping"))
    context["caught_warnings"] = caught


@then("sync subscribers receive the event with no unawaited coroutine warnings")
def then_no_coroutine_warnings(context: dict[str, Any]) -> None:
    assert context["received"] == ["ping", "ping"]
    coro_warnings = [w for w in context["caught_warnings"] if "never awaited" in str(w.message)]
    assert coro_warnings == []


@given("an EventHub and HardenedEventHub instance")
def given_hub_instances(context: dict[str, Any]) -> None:
    context["hubs"] = [EventHub(), HardenedEventHub()]


@when("multiple threads concurrently subscribe, unsubscribe, and publish_sync")
def when_concurrent_hub_ops(context: dict[str, Any]) -> None:
    errors: list[Exception] = []

    def subscriber(_evt: PipelineEvent) -> None:
        return None

    def worker(hub: EventHub) -> None:
        try:
            for i in range(50):
                hub.subscribe(subscriber)
                hub.publish_sync(PipelineEvent(event_type=f"e_{i}"))
                hub.unsubscribe(subscriber)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [
        threading.Thread(target=worker, args=(hub,)) for hub in context["hubs"] for _ in range(4)
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=5.0)
    context["errors"] = errors


@then("no thread raises an exception")
def then_no_thread_errors(context: dict[str, Any]) -> None:
    assert context["errors"] == []

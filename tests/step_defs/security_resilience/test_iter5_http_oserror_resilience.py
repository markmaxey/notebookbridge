"""Step definitions for Iteration 5 HTTP retry/backoff/malformed-response & OSError resilience."""

from __future__ import annotations

import errno
import http.server
import math
import pathlib
import threading
import time
from email.utils import formatdate
from typing import Any, Self

import httpx
import pytest
from pytest_bdd import given, parsers, scenario, then, when

from notebookbridge.adapters.cloud_storage import (
    CloudDriveBrowserService,
    CloudDriveItem,
    DropboxScraper,
    GoogleDriveScraper,
    OneDriveScraper,
)
from notebookbridge.adapters.cloud_sync import AccountProfile, CloudSyncGateway
from notebookbridge.adapters.webhook_relay import (
    RetryPolicy,
    WebhookEndpoint,
    WebhookRelayHub,
)
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.services.audio_downloader import (
    AudioSTTFallbackPipeline,
    MediaExtractionError,
)
from notebookbridge.services.resilience import ResilientExecutionEngine
from notebookbridge.services.web_discovery import WebResourceDiscoveryService

FEATURE_FILE = "../../features/security_resilience/iter5_http_oserror_resilience.feature"
SYNTH_SECRET = "iter5-ws4-test-secret"  # noqa: S105  # pragma: allowlist secret
TEST_HOOK_URL = "https://hooks.example.test/iter5"


@scenario(
    FEATURE_FILE,
    "WebhookRelayHub retries HTTP 429 with integer Retry-After seconds and recovers",
)
def test_webhook_429_integer_retry_after() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "WebhookRelayHub clamps zero and negative Retry-After values without error",
)
def test_webhook_429_zero_negative_retry_after() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "WebhookRelayHub falls back to exponential backoff for non-numeric Retry-After",
)
def test_webhook_429_non_numeric_retry_after() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "WebhookRelayHub caps huge Retry-After values to a safe maximum",
)
def test_webhook_429_huge_retry_after_capped() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "WebhookRelayHub parses HTTP-date Retry-After headers safely",
)
def test_webhook_429_http_date_retry_after() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "WebhookRelayHub recovers across transient 500, 502, 503, and 504 responses",
)
def test_webhook_5xx_recovery() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "WebhookRelayHub exhausts retries on persistent HTTP 503",
)
def test_webhook_503_exhaustion() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "WebhookRelayHub does not retry non-retryable 4xx status codes",
)
def test_webhook_non_retryable_4xx() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "WebhookRelayHub retries connection errors and read timeouts until recovery",
)
def test_webhook_connection_and_timeout_recovery() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "WebhookRelayHub does not retry TooManyRedirects errors",
)
def test_webhook_no_retry_too_many_redirects() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "WebhookRelayHub handles HTTP 200 with invalid UTF-8, empty body, and wrong Content-Type",
)
def test_webhook_malformed_200_responses() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "WebhookRelayHub handles extreme backoff exponent without OverflowError",
)
def test_webhook_extreme_backoff_no_overflow() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "WebhookRelayHub handles RetryPolicy max_retries 0 and negative backoff_factor",
)
def test_webhook_zero_retries_negative_backoff() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "WebhookRelayHub succeeds against a loopback server returning 429 then 200",
)
def test_webhook_loopback_server_429_then_200() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "ResilientExecutionEngine rejects invalid max_attempts and clamps negative delays",
)
def test_resilience_invalid_attempts_negative_delays() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "ResilientExecutionEngine does not retry non-retryable exceptions",
)
def test_resilience_non_retryable_exception() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CloudStorageScraper wraps bogus charset Content-Type in ValidationError",
)
def test_cloud_scraper_bogus_charset() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Cloud storage scrapers survive malformed JSON items field shapes",
)
def test_cloud_scrapers_malformed_json_shapes() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CloudDriveBrowserService handles invalid UTF-8 bytes and ENOSPC on HTTP download",
)
def test_cloud_browser_invalid_utf8_and_enospc() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CloudDriveBrowserService handles infinite size_bytes in remote item metadata",
)
def test_cloud_browser_infinite_size_bytes() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CloudDriveBrowserService wraps HTTP redirect loops and timeouts in ValidationError",
)
def test_cloud_browser_redirects_and_timeouts() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CloudSyncGateway handles archive_dir that is a regular file instead of directory",
)
def test_cloud_sync_archive_dir_is_file() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CloudSyncGateway cleans up temp files on PermissionError, ENOSPC, and IsADirectoryError",
)
def test_cloud_sync_atomic_copy_oserrors() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AudioSTTFallbackPipeline recovers from corrupt UTF-8 cached transcript",
)
def test_audio_corrupt_utf8_cached_transcript() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AudioSTTFallbackPipeline handles cached transcript path that is a directory",
)
def test_audio_transcript_path_is_directory() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AudioSTTFallbackPipeline does not leave truncated transcript on ENOSPC",
)
def test_audio_transcript_write_enospc() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AudioSTTFallbackPipeline cleans up partial file on empty urllib response or ENOSPC",
)
def test_audio_urllib_empty_and_enospc() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "WebResourceDiscoveryService handles None metadata fields and adapter OSError",
)
def test_web_discovery_none_fields_and_oserror() -> None:
    pass


@pytest.fixture
def ctx(tmp_path: pathlib.Path) -> dict[str, Any]:
    return {"tmp_path": tmp_path, "sleeps": []}


def _run_webhook_with_transport(
    ctx: dict[str, Any],
    handler: Any,
    monkeypatch: pytest.MonkeyPatch,
    *,
    url: str = TEST_HOOK_URL,
    allow_local: bool = False,
) -> Any:
    sleeps: list[float] = []
    ctx["sleeps"] = sleeps
    monkeypatch.setattr(
        "notebookbridge.adapters.webhook_relay.time.sleep",
        sleeps.append,
    )
    transport = httpx.MockTransport(handler)
    with httpx.Client(transport=transport) as client:
        hub = WebhookRelayHub(
            secret=SYNTH_SECRET,
            retry_policy=ctx["policy"],
            http_client=client,
            allow_local=allow_local,
        )
        try:
            event = hub.create_event("iter5.test", {"ok": True})
            return hub.dispatch_to_endpoint(WebhookEndpoint(url=url), event)
        finally:
            hub.close()


# --- WebhookRelayHub steps ---


@given(
    parsers.parse(
        "a WebhookRelayHub with RetryPolicy max_retries {max_retries:d} "
        "and backoff_factor {backoff:f}"
    )
)
def given_retry_policy(ctx: dict[str, Any], max_retries: int, backoff: float) -> None:
    ctx["policy"] = RetryPolicy(max_retries=max_retries, backoff_factor=backoff)


@when(
    parsers.parse(
        'the endpoint returns HTTP 429 with Retry-After "{retry_after}" and then HTTP 200'
    )
)
def when_429_then_200(
    ctx: dict[str, Any], retry_after: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": retry_after})
        return httpx.Response(200, text="ok")

    ctx["result"] = _run_webhook_with_transport(ctx, handler, monkeypatch)


@when(
    parsers.parse(
        'the endpoint returns HTTP 429 with Retry-After "{first}", then "{second}", then HTTP 200'
    )
)
def when_two_429_then_200(
    ctx: dict[str, Any], first: str, second: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": first})
        if calls == 2:
            return httpx.Response(429, headers={"Retry-After": second})
        return httpx.Response(200, text="ok")

    ctx["result"] = _run_webhook_with_transport(ctx, handler, monkeypatch)


@when(
    parsers.parse(
        "the endpoint returns HTTP 429 with an HTTP-date Retry-After "
        "{delta:d} seconds in the future and then HTTP 200"
    )
)
def when_429_http_date_then_200(
    ctx: dict[str, Any], delta: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = 0
    date_header = formatdate(time.time() + delta, usegmt=True)

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(429, headers={"Retry-After": date_header})
        return httpx.Response(200, text="ok")

    ctx["result"] = _run_webhook_with_transport(ctx, handler, monkeypatch)


@when(parsers.parse('the endpoint returns statuses "{statuses_csv}"'))
def when_statuses_csv(
    ctx: dict[str, Any], statuses_csv: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    statuses = [int(s.strip()) for s in statuses_csv.split(",")]
    idx = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal idx
        code = statuses[min(idx, len(statuses) - 1)]
        idx += 1
        return httpx.Response(code, text=f"status-{code}")

    ctx["result"] = _run_webhook_with_transport(ctx, handler, monkeypatch)


@when("the endpoint raises ConnectError then ReadTimeout then returns HTTP 200")
def when_connect_timeout_then_200(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            msg = "refused"
            raise httpx.ConnectError(msg, request=request)
        if calls == 2:
            msg = "timed out"
            raise httpx.ReadTimeout(msg, request=request)
        return httpx.Response(200, text="ok")

    ctx["result"] = _run_webhook_with_transport(ctx, handler, monkeypatch)


@when("the endpoint raises TooManyRedirects")
def when_too_many_redirects(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        msg = "Exceeded maximum allowed redirects"
        raise httpx.TooManyRedirects(msg, request=request)

    ctx["result"] = _run_webhook_with_transport(ctx, handler, monkeypatch)


@when(
    parsers.parse(
        'the endpoint returns HTTP 200 with invalid UTF-8 bytes and Content-Type "{ctype}"'
    )
)
def when_200_invalid_utf8(ctx: dict[str, Any], ctype: str, monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"\xff\xfe\x80\x81", headers={"Content-Type": ctype})

    ctx["result"] = _run_webhook_with_transport(ctx, handler, monkeypatch)


@when(parsers.parse('the endpoint returns HTTP 200 with an empty body and Content-Type "{ctype}"'))
def when_200_empty_body(ctx: dict[str, Any], ctype: str, monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"", headers={"Content-Type": ctype})

    ctx["result"] = _run_webhook_with_transport(ctx, handler, monkeypatch)


@when("the endpoint returns HTTP 503 repeatedly")
def when_503_repeatedly(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(503, text="down")

    try:
        ctx["result"] = _run_webhook_with_transport(ctx, handler, monkeypatch)
        ctx["exc"] = None
    except Exception as exc:  # noqa: BLE001
        ctx["exc"] = exc


@when("dispatching an event to a mock endpoint returning HTTP 200")
def when_dispatch_to_200(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="ok")

    ctx["result"] = _run_webhook_with_transport(ctx, handler, monkeypatch)


@given(
    parsers.parse('a local loopback webhook server returning 429 with Retry-After "{ra}" then 200')
)
def given_loopback_server(ctx: dict[str, Any], ra: str) -> None:
    state = {"count": 0}

    class _Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            _ = self.rfile.read(length)
            state["count"] += 1
            if state["count"] == 1:
                self.send_response(429)
                self.send_header("Retry-After", ra)
                self.end_headers()
                self.wfile.write(b"rate limited")
            else:
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    ctx["server"] = server
    ctx["server_url"] = f"http://127.0.0.1:{port}/hook"


@when("dispatching an event via WebhookRelayHub with allow_local enabled")
def when_dispatch_loopback(ctx: dict[str, Any]) -> None:
    server = ctx["server"]
    try:
        hub = WebhookRelayHub(
            secret=SYNTH_SECRET,
            retry_policy=RetryPolicy(max_retries=3, backoff_factor=0.01),
            allow_local=True,
        )
        try:
            event = hub.create_event("loopback.test", {"hello": "world"})
            ctx["result"] = hub.dispatch_to_endpoint(WebhookEndpoint(url=ctx["server_url"]), event)
        finally:
            hub.close()
    finally:
        server.shutdown()
        server.server_close()


@then(parsers.parse("the webhook dispatch should succeed on attempt {attempt:d}"))
def then_dispatch_succeeds(ctx: dict[str, Any], attempt: int) -> None:
    res = ctx["result"]
    assert res.success is True, f"Expected success, got: {res}"
    assert res.attempts == attempt, f"Expected {attempt} attempts, got {res.attempts}"


@then(parsers.parse('the recorded sleep durations should equal "{expected_csv}"'))
def then_sleeps_equal(ctx: dict[str, Any], expected_csv: str) -> None:
    expected = [float(x.strip()) for x in expected_csv.split(",")]
    assert len(ctx["sleeps"]) == len(expected), f"Sleeps mismatch: {ctx['sleeps']} vs {expected}"
    for got, exp in zip(ctx["sleeps"], expected, strict=True):
        assert math.isclose(got, exp, abs_tol=1e-6), f"Sleep {got} != {exp}"


@then("all recorded sleep durations should be non-negative")
def then_sleeps_non_negative(ctx: dict[str, Any]) -> None:
    assert ctx["sleeps"], "Expected at least one sleep call"
    assert all(s >= 0.0 for s in ctx["sleeps"]), f"Negative sleep found: {ctx['sleeps']}"


@then("the recorded sleep duration should be at most 60.0 seconds and at least 1.0")
def then_sleep_capped(ctx: dict[str, Any]) -> None:
    assert len(ctx["sleeps"]) == 1
    assert 1.0 <= ctx["sleeps"][0] <= 60.0, f"Sleep not capped: {ctx['sleeps'][0]}"


@then("the recorded sleep duration should be greater than 0.0 and at most 60.0")
def then_sleep_http_date(ctx: dict[str, Any]) -> None:
    assert len(ctx["sleeps"]) == 1
    assert 0.0 < ctx["sleeps"][0] <= 60.0, f"Unexpected HTTP-date sleep: {ctx['sleeps'][0]}"


@then(
    parsers.parse(
        "the webhook dispatch should fail with status {status:d} and attempts {attempts:d}"
    )
)
def then_dispatch_fails_status(ctx: dict[str, Any], status: int, attempts: int) -> None:
    res = ctx["result"]
    assert res.success is False
    assert res.status_code == status
    assert res.attempts == attempts


@then(
    parsers.parse(
        "the webhook dispatch should fail with attempts {attempts:d} "
        'and error containing "{needle}"'
    )
)
def then_dispatch_fails_error(ctx: dict[str, Any], attempts: int, needle: str) -> None:
    res = ctx["result"]
    assert res.success is False
    assert res.attempts == attempts
    assert needle.lower() in (res.error or "").lower(), f"Error {res.error!r} missing {needle!r}"


@then("the webhook dispatch should fail cleanly without OverflowError")
def then_no_overflow(ctx: dict[str, Any]) -> None:
    assert ctx["exc"] is None, f"Unexpected exception: {ctx['exc']!r}"
    assert ctx["result"].success is False


@then("all recorded sleep durations should be finite and at most 60.0")
def then_sleeps_finite_capped(ctx: dict[str, Any]) -> None:
    assert ctx["sleeps"]
    assert all(math.isfinite(s) and 0.0 <= s <= 60.0 for s in ctx["sleeps"])


@then(parsers.parse("the webhook dispatch should fail cleanly with attempts {attempts:d}"))
def then_dispatch_fails_attempts(ctx: dict[str, Any], attempts: int) -> None:
    res = ctx["result"]
    assert res.success is False
    assert res.attempts == attempts


# --- ResilientExecutionEngine steps ---


@when(parsers.parse("constructing ResilientExecutionEngine with max_attempts {attempts:d}"))
def when_construct_max_attempts(ctx: dict[str, Any], attempts: int) -> None:
    ctx["attempts_arg"] = attempts


@then("construction or execution should raise ValueError")
def then_raises_value_error(ctx: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="max_attempts"):
        ResilientExecutionEngine(max_attempts=ctx["attempts_arg"])


@when(
    parsers.parse(
        "constructing ResilientExecutionEngine with min_delay {min_d:f} and max_delay {max_d:f}"
    )
)
def when_construct_negative_delays(ctx: dict[str, Any], min_d: float, max_d: float) -> None:
    ctx["engine"] = ResilientExecutionEngine(max_attempts=3, min_delay=min_d, max_delay=max_d)


@then("executing a function that fails once with OSError should still succeed after 2 calls")
def then_exec_recovers_after_2(ctx: dict[str, Any]) -> None:
    calls = 0

    def flaky() -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            msg = "transient"
            raise OSError(msg)
        return "recovered"

    assert ctx["engine"].execute(flaky) == "recovered"
    assert calls == 2


@given("a ResilientExecutionEngine with max_attempts 3 and default retry_exceptions")
def given_default_resilience_engine(ctx: dict[str, Any]) -> None:
    ctx["engine"] = ResilientExecutionEngine(max_attempts=3, min_delay=0.0, max_delay=0.0)


@when("executing a function that raises ValueError")
def when_exec_value_error(ctx: dict[str, Any]) -> None:
    calls = 0

    def bad() -> None:
        nonlocal calls
        calls += 1
        msg = "not retryable"
        raise ValueError(msg)

    try:
        ctx["engine"].execute(bad)
    except ValueError as exc:
        ctx["exc"] = exc
    ctx["calls"] = calls


@then("ValueError should be raised after 1 invocation")
def then_value_error_once(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["exc"], ValueError)
    assert ctx["calls"] == 1


# --- CloudStorage steps ---


@when(parsers.parse('GoogleDriveScraper fetches HTTP 200 with invalid charset header "{charset}"'))
def when_gdrive_bogus_charset(
    ctx: dict[str, Any], charset: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    resp = httpx.Response(
        200,
        content=b"hello world",
        headers={"Content-Type": f"text/plain; charset={charset}"},
    )
    monkeypatch.setattr("notebookbridge.adapters.cloud_storage.httpx.get", lambda *_a, **_k: resp)
    scraper = GoogleDriveScraper()
    try:
        scraper.extract_sources("https://drive.google.com/file/d/abc/view")
        ctx["exc"] = None
    except Exception as exc:  # noqa: BLE001
        ctx["exc"] = exc


@then("ValidationError should be raised")
def then_validation_error_raised(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["exc"], ValidationError), f"Expected ValidationError, got {ctx['exc']!r}"


@when(parsers.parse("{scraper_name} receives HTTP 200 with malformed JSON '{payload}'"))
def when_scraper_malformed_json(ctx: dict[str, Any], scraper_name: str, payload: str) -> None:
    mapping = {
        "GoogleDriveScraper": (GoogleDriveScraper, "https://drive.google.com/drive/folders/123"),
        "OneDriveScraper": (OneDriveScraper, "https://onedrive.live.com/?id=123"),
        "DropboxScraper": (DropboxScraper, "https://www.dropbox.com/sh/123/abc"),
    }
    cls, url = mapping[scraper_name]
    scraper = cls(fetcher=lambda _u: payload)
    try:
        ctx["docs"] = scraper.extract_sources(url)
        ctx["exc"] = None
    except Exception as exc:  # noqa: BLE001
        ctx["exc"] = exc


@then("the scraper should return without raising TypeError or AttributeError")
def then_scraper_no_type_attr_error(ctx: dict[str, Any]) -> None:
    assert ctx["exc"] is None, f"Scraper crashed with {ctx['exc']!r}"


@when("CloudDriveBrowserService downloads an HTTP 200 response containing invalid UTF-8 bytes")
def when_browser_invalid_utf8(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    dest = ctx["tmp_path"] / "dl_utf8"
    req = httpx.Request("GET", "https://example.test/note.txt")
    resp = httpx.Response(200, content=b"caf\xe9", request=req)
    monkeypatch.setattr("notebookbridge.adapters.cloud_storage.httpx.get", lambda *_a, **_k: resp)
    service = CloudDriveBrowserService()
    item = CloudDriveItem(
        item_id="i1",
        name="note.txt",
        item_type="file",
        path="/note.txt",
        download_url="https://example.test/note.txt",
    )
    ctx["docs"] = service.download_items("google_drive", [item], dest)
    ctx["dl_dest"] = dest


@then("the download succeeds with Latin-1 decoded text and valid saved file")
def then_download_latin1_ok(ctx: dict[str, Any]) -> None:
    assert len(ctx["docs"]) == 1
    assert "caf" in ctx["docs"][0].content
    assert (ctx["dl_dest"] / "note.txt").exists()


@when("CloudDriveBrowserService encounters ENOSPC while writing a downloaded file")
def when_browser_enospc(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    dest = ctx["tmp_path"] / "dl_enospc"
    dest.mkdir(parents=True, exist_ok=True)
    req = httpx.Request("GET", "https://example.test/big.txt")
    resp = httpx.Response(200, content=b"payload", request=req)
    monkeypatch.setattr("notebookbridge.adapters.cloud_storage.httpx.get", lambda *_a, **_k: resp)

    real_open = pathlib.Path.open

    def fail_enospc(self: pathlib.Path, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        if ".tmp." in self.name and "w" in mode:
            raise OSError(errno.ENOSPC, "No space left on device")
        return real_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(pathlib.Path, "open", fail_enospc)
    service = CloudDriveBrowserService()
    item = CloudDriveItem(
        item_id="i2",
        name="big.txt",
        item_type="file",
        path="/big.txt",
        download_url="https://example.test/big.txt",
    )
    try:
        service.download_items("google_drive", [item], dest)
        ctx["exc"] = None
    except Exception as exc:  # noqa: BLE001
        ctx["exc"] = exc
    ctx["dl_dest"] = dest


@then("OSError is raised and no temporary files remain in the destination directory")
def then_oserror_no_tmp(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["exc"], OSError), f"Expected OSError, got {ctx['exc']!r}"
    leftovers = list(ctx["dl_dest"].glob("*.tmp.*"))
    assert not leftovers, f"Temp files leaked: {leftovers}"


@when("parsing a remote folder item with infinite size_bytes")
def when_parse_inf_size(ctx: dict[str, Any]) -> None:
    try:
        ctx["item"] = CloudDriveBrowserService._parse_single_remote_item(  # noqa: SLF001
            {"id": "x1", "name": "huge.bin", "size_bytes": float("inf")},
            "/",
        )
        ctx["exc"] = None
    except Exception as exc:  # noqa: BLE001
        ctx["exc"] = exc


@then("the parsed item size_bytes should equal 0")
def then_item_size_zero(ctx: dict[str, Any]) -> None:
    assert ctx["exc"] is None, f"Unexpected exception: {ctx['exc']!r}"
    assert ctx["item"].size_bytes == 0


@when("CloudDriveBrowserService downloads an item whose HTTP client raises TooManyRedirects")
def when_browser_too_many_redirects(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_a: Any, **_k: Any) -> Any:
        msg = "loop"
        raise httpx.TooManyRedirects(msg)

    monkeypatch.setattr("notebookbridge.adapters.cloud_storage.httpx.get", boom)
    service = CloudDriveBrowserService()
    item = CloudDriveItem(
        item_id="r1",
        name="loop.txt",
        item_type="file",
        path="/loop.txt",
        download_url="https://example.test/loop.txt",
    )
    try:
        service.download_items("google_drive", [item], ctx["tmp_path"] / "r1")
        ctx["exc"] = None
    except Exception as exc:  # noqa: BLE001
        ctx["exc"] = exc


@when("CloudDriveBrowserService downloads an item whose HTTP client raises ReadTimeout")
def when_browser_read_timeout(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*_a: Any, **_k: Any) -> Any:
        msg = "timeout"
        raise httpx.ReadTimeout(msg)

    monkeypatch.setattr("notebookbridge.adapters.cloud_storage.httpx.get", boom)
    service = CloudDriveBrowserService()
    item = CloudDriveItem(
        item_id="r2",
        name="slow.txt",
        item_type="file",
        path="/slow.txt",
        download_url="https://example.test/slow.txt",
    )
    try:
        service.download_items("google_drive", [item], ctx["tmp_path"] / "r2")
        ctx["exc"] = None
    except Exception as exc:  # noqa: BLE001
        ctx["exc"] = exc


# --- CloudSyncGateway steps ---


@given("a CloudSyncGateway profile whose archive_dir is a regular file")
def given_sync_archive_is_file(ctx: dict[str, Any]) -> None:
    archive_file = ctx["tmp_path"] / "not_a_dir.txt"
    archive_file.write_text("oops", encoding="utf-8")
    target_dir = ctx["tmp_path"] / "cloud_target"
    gw = CloudSyncGateway()
    gw.register_profile(
        AccountProfile(
            account_id="acc1",
            display_name="Acc 1",
            archive_dir=archive_file,
            cloud_target_dir=target_dir,
            sync_enabled=True,
        )
    )
    ctx["gw"] = gw


@when("sync_archive_to_cloud is invoked")
def when_sync_invoked(ctx: dict[str, Any]) -> None:
    ctx["sync_result"] = ctx["gw"].sync_archive_to_cloud("acc1")


@then('the sync result status should not be "SUCCESS"')
def then_sync_not_success(ctx: dict[str, Any]) -> None:
    assert ctx["sync_result"].status != "SUCCESS", f"Got unexpected SUCCESS: {ctx['sync_result']}"


@given("a CloudSyncGateway profile with a valid archive file")
def given_sync_valid_file(ctx: dict[str, Any]) -> None:
    src = ctx["tmp_path"] / "src_file.txt"
    src.write_text("important data", encoding="utf-8")
    dest_dir = ctx["tmp_path"] / "sync_dest"
    dest_dir.mkdir(parents=True, exist_ok=True)
    ctx["sync_src"] = src
    ctx["sync_dest_dir"] = dest_dir


@when("_atomic_copy_file encounters PermissionError on source open")
def when_atomic_copy_perm(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    dest = ctx["sync_dest_dir"] / "copied.txt"
    real_open = pathlib.Path.open

    def fail_perm(self: pathlib.Path, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        if self == ctx["sync_src"]:
            raise PermissionError(errno.EACCES, "Permission denied")
        return real_open(self, mode, *args, **kwargs)

    with monkeypatch.context() as mp:
        mp.setattr(pathlib.Path, "open", fail_perm)
        try:
            CloudSyncGateway._atomic_copy_file(ctx["sync_src"], dest)  # noqa: SLF001
            ctx["exc"] = None
        except Exception as exc:  # noqa: BLE001
            ctx["exc"] = exc


@then("PermissionError is raised and no temporary files remain")
def then_perm_no_tmp(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["exc"], PermissionError)
    assert not list(ctx["sync_dest_dir"].glob("*.tmp.*"))


@when("_atomic_copy_file encounters ENOSPC during copy")
def when_atomic_copy_enospc(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    dest = ctx["sync_dest_dir"] / "copied_enospc.txt"

    def fail_copy(*_a: Any, **_k: Any) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    with monkeypatch.context() as mp:
        mp.setattr("notebookbridge.adapters.cloud_sync.shutil.copyfileobj", fail_copy)
        try:
            CloudSyncGateway._atomic_copy_file(ctx["sync_src"], dest)  # noqa: SLF001
            ctx["exc"] = None
        except Exception as exc:  # noqa: BLE001
            ctx["exc"] = exc


@then("OSError is raised and no temporary files remain")
def then_enospc_no_tmp(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["exc"], OSError)
    assert not list(ctx["sync_dest_dir"].glob("*.tmp.*"))


@when("_atomic_copy_file targets an existing directory")
def when_atomic_copy_is_dir(ctx: dict[str, Any]) -> None:
    target_dir = ctx["sync_dest_dir"] / "existing_dir"
    target_dir.mkdir(exist_ok=True)
    try:
        CloudSyncGateway._atomic_copy_file(ctx["sync_src"], target_dir)  # noqa: SLF001
        ctx["exc"] = None
    except Exception as exc:  # noqa: BLE001
        ctx["exc"] = exc


@then("IsADirectoryError is raised and no temporary files remain")
def then_isdir_no_tmp(ctx: dict[str, Any]) -> None:
    # On Windows, opening/replacing a directory raises PermissionError(13).
    assert isinstance(ctx["exc"], IsADirectoryError | PermissionError)
    assert not list(ctx["sync_dest_dir"].glob("*.tmp.*"))


# --- AudioSTTFallbackPipeline steps ---


@given("a downloads directory containing a corrupt non-UTF-8 cached transcript file")
def given_corrupt_transcript(ctx: dict[str, Any]) -> None:
    dl = ctx["tmp_path"] / "audio_corrupt"
    dl.mkdir(parents=True, exist_ok=True)
    url = "https://cdn.example.test/episode1.mp3"
    pipeline = AudioSTTFallbackPipeline()
    _, transcript_path = pipeline._get_paths(url, dl)  # noqa: SLF001
    transcript_path.write_bytes(b"\xff\xfe\x80\x81corrupt")
    ctx["audio_dl"] = dl
    ctx["audio_url"] = url
    ctx["transcript_path"] = transcript_path


@when("process_audio_fallback runs with a working downloader and STT engine")
def when_audio_fallback_runs(ctx: dict[str, Any]) -> None:
    def dl(_url: str, path: pathlib.Path) -> None:
        path.write_bytes(b"fake-audio-bytes")

    class _FakeSTT:
        def transcribe(self, _audio_path: str) -> str:
            return "recovered transcript"

    pipeline = AudioSTTFallbackPipeline(stt_engine=_FakeSTT(), downloader=dl)
    try:
        ctx["audio_res"] = pipeline.process_audio_fallback(ctx["audio_url"], ctx["audio_dl"])
        ctx["exc"] = None
    except Exception as exc:  # noqa: BLE001
        ctx["exc"] = exc


@then("it should recover cleanly and write a valid UTF-8 transcript")
def then_audio_recovered(ctx: dict[str, Any]) -> None:
    assert ctx["exc"] is None, f"Unexpected exception: {ctx['exc']!r}"
    assert ctx["audio_res"].transcript == "recovered transcript"
    assert ctx["transcript_path"].read_text(encoding="utf-8") == "recovered transcript"


@given("a downloads directory where the transcript path is an existing directory")
def given_transcript_is_dir(ctx: dict[str, Any]) -> None:
    dl = ctx["tmp_path"] / "audio_dir"
    dl.mkdir(parents=True, exist_ok=True)
    url = "https://cdn.example.test/episode2.mp3"
    pipeline = AudioSTTFallbackPipeline()
    _, transcript_path = pipeline._get_paths(url, dl)  # noqa: SLF001
    transcript_path.mkdir(parents=True, exist_ok=True)
    ctx["audio_dl"] = dl
    ctx["audio_url"] = url
    ctx["transcript_path"] = transcript_path


@then("MediaExtractionError should be raised instead of IsADirectoryError")
def then_media_err_not_isdir(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["exc"], MediaExtractionError), f"Got {ctx['exc']!r}"


@given("a clean downloads directory and an STT engine returning text")
def given_clean_audio_dir(ctx: dict[str, Any]) -> None:
    dl = ctx["tmp_path"] / "audio_enospc"
    dl.mkdir(parents=True, exist_ok=True)
    url = "https://cdn.example.test/episode3.mp3"
    pipeline = AudioSTTFallbackPipeline()
    _, transcript_path = pipeline._get_paths(url, dl)  # noqa: SLF001
    ctx["audio_dl"] = dl
    ctx["audio_url"] = url
    ctx["transcript_path"] = transcript_path


@when("writing the transcript fails with ENOSPC")
def when_transcript_write_enospc(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    def dl(_url: str, path: pathlib.Path) -> None:
        path.write_bytes(b"fake-audio-bytes")

    class _FakeSTT:
        def transcribe(self, _audio_path: str) -> str:
            return "full transcript text"

    real_ntf = __import__("tempfile").NamedTemporaryFile

    def fail_ntf(*args: Any, **kwargs: Any) -> Any:
        tmp = real_ntf(*args, **kwargs)

        def boom(_data: Any) -> int:
            raise OSError(errno.ENOSPC, "No space left on device")

        tmp.write = boom  # type: ignore[method-assign]
        return tmp

    with monkeypatch.context() as mp:
        mp.setattr("notebookbridge.services.audio_downloader.tempfile.NamedTemporaryFile", fail_ntf)
        pipeline = AudioSTTFallbackPipeline(stt_engine=_FakeSTT(), downloader=dl)
        try:
            pipeline.process_audio_fallback(ctx["audio_url"], ctx["audio_dl"])
            ctx["exc"] = None
        except Exception as exc:  # noqa: BLE001
            ctx["exc"] = exc


@then("OSError should be raised and no transcript or temp file should remain")
def then_no_truncated_transcript(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["exc"], OSError), f"Got {ctx['exc']!r}"
    assert not ctx["transcript_path"].exists(), "Truncated transcript file was left behind!"
    assert not list(ctx["audio_dl"].glob("*.tmp*"))


@when("_download_with_urllib receives an empty response body")
def when_urllib_empty(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    dl = ctx["tmp_path"] / "urllib_empty"
    dl.mkdir(parents=True, exist_ok=True)
    audio_path = dl / "empty.mp3"

    class _EmptyResp:
        def read(self) -> bytes:
            return b""

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            pass

    monkeypatch.setattr(
        "notebookbridge.services.audio_downloader.urllib.request.urlopen",
        lambda *_a, **_k: _EmptyResp(),
    )
    pipeline = AudioSTTFallbackPipeline()
    try:
        pipeline._download_with_urllib("https://cdn.example.test/empty.mp3", audio_path)  # noqa: SLF001
        ctx["exc"] = None
    except Exception as exc:  # noqa: BLE001
        ctx["exc"] = exc
    ctx["urllib_dir"] = dl


@when("_download_with_urllib encounters ENOSPC while writing temp file")
def when_urllib_enospc(ctx: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    dl = ctx["tmp_path"] / "urllib_enospc"
    dl.mkdir(parents=True, exist_ok=True)
    audio_path = dl / "full.mp3"

    class _BytesResp:
        def read(self) -> bytes:
            return b"some-audio-data"

        def __enter__(self) -> Self:
            return self

        def __exit__(self, *args: object) -> None:
            pass

    monkeypatch.setattr(
        "notebookbridge.services.audio_downloader.urllib.request.urlopen",
        lambda *_a, **_k: _BytesResp(),
    )

    real_ntf = __import__("tempfile").NamedTemporaryFile

    def fail_ntf(*args: Any, **kwargs: Any) -> Any:
        tmp = real_ntf(*args, **kwargs)

        def boom(data: Any) -> int:
            _ = data
            msg = "No space left on device"
            raise OSError(errno.ENOSPC, msg)

        tmp.write = boom  # type: ignore[method-assign]
        return tmp

    monkeypatch.setattr(
        "notebookbridge.services.audio_downloader.tempfile.NamedTemporaryFile", fail_ntf
    )
    pipeline = AudioSTTFallbackPipeline()
    try:
        pipeline._download_with_urllib("https://cdn.example.test/full.mp3", audio_path)  # noqa: SLF001
        ctx["exc"] = None
    except Exception as exc:  # noqa: BLE001
        ctx["exc"] = exc
    ctx["urllib_dir"] = dl


@then("MediaExtractionError should be raised and no partial file should remain")
def then_media_err_no_partial(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["exc"], MediaExtractionError), f"Got {ctx['exc']!r}"
    assert not list(ctx["urllib_dir"].glob("*.part")), "Partial .part file leaked!"


# --- WebResourceDiscoveryService steps ---


@when("WebResourceDiscoveryService receives a candidate dict with None title and snippet")
def when_web_disc_none_fields(ctx: dict[str, Any]) -> None:
    doc = SourceDocument(
        id="d1", title="Python Resilience", content="python retry backoff resilience"
    )
    svc = WebResourceDiscoveryService(
        search_adapter=lambda _q: [
            {"url": "https://example.test/a", "title": None, "snippet": None}
        ]
    )
    try:
        ctx["candidates"] = svc.discover_candidates([doc], min_relevance=0.0)
        ctx["exc"] = None
    except Exception as exc:  # noqa: BLE001
        ctx["exc"] = exc


@then("it should process the candidate cleanly without raising")
def then_web_disc_ok(ctx: dict[str, Any]) -> None:
    assert ctx["exc"] is None, f"Unexpected exception: {ctx['exc']!r}"
    assert len(ctx["candidates"]) == 1
    assert ctx["candidates"][0].title != "None"


@when("WebResourceDiscoveryService search adapter raises OSError")
def when_web_disc_adapter_oserror(ctx: dict[str, Any]) -> None:
    doc = SourceDocument(
        id="d2", title="Python Resilience", content="python retry backoff resilience"
    )

    def boom(_q: str) -> list[dict[str, Any]]:
        msg = "network unreachable"
        raise OSError(msg)

    svc = WebResourceDiscoveryService(search_adapter=boom)
    ctx["candidates"] = svc.discover_candidates(
        [doc],
        min_relevance=0.0,
        external_urls=["https://example.test/fallback"],
    )


@then("it should fall back cleanly to external URLs")
def then_web_disc_fallback(ctx: dict[str, Any]) -> None:
    assert any(c.url == "https://example.test/fallback" for c in ctx["candidates"])

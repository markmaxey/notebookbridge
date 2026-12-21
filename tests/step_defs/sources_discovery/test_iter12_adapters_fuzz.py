"""BDD step definitions for Iteration 12 WS-4 adapter fuzzing and hardening."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, Any

import httpx
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.cloud_storage import (
    CloudDriveBrowserService,
    CloudDriveItem,
    DropboxScraper,
    GoogleDriveScraper,
    OneDriveScraper,
)
from notebookbridge.adapters.json_state import JsonStateRepository
from notebookbridge.adapters.target_provider import (
    AnythingLLMProvider,
    LocalRAGProvider,
    validate_destination_name,
)
from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.adapters.webhook_relay import (
    WebhookDispatchResult,
    WebhookEndpoint,
    WebhookEvent,
    WebhookRelayHub,
    verify_signature,
)
from notebookbridge.domain.exceptions import StateError, ValidationError

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/sources_discovery/iter12_adapters_fuzz.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(FEATURE_FILE, "JsonStateRepository rejects non-string entry fields")
def test_json_state_rejects_non_string_fields() -> None:
    pass


@scenario(FEATURE_FILE, "AtomicWatchlistRepository wraps invalid entry validation as StateError")
def test_watchlist_wraps_invalid_entry_as_state_error() -> None:
    pass


@scenario(FEATURE_FILE, "AtomicWatchlistRepository refuses to read a symlinked baseline snapshot")
def test_watchlist_refuses_symlinked_baseline() -> None:
    pass


@scenario(FEATURE_FILE, "verify_signature returns False for non-ASCII signatures and NaN payloads")
def test_verify_signature_handles_non_ascii_and_nan() -> None:
    pass


@scenario(FEATURE_FILE, "WebhookRelayHub rejects malformed IPv6 URLs without crashing")
def test_webhook_rejects_malformed_ipv6() -> None:
    pass


@scenario(FEATURE_FILE, "WebhookRelayHub rejects CRLF header injection")
def test_webhook_rejects_crlf_headers() -> None:
    pass


@scenario(FEATURE_FILE, "Cloud storage scrapers reject spoofed hostnames")
def test_cloud_scrapers_reject_spoofed_hosts() -> None:
    pass


@scenario(FEATURE_FILE, "Cloud storage scrapers coerce null and non-string JSON fields safely")
def test_cloud_scrapers_coerce_null_fields() -> None:
    pass


@scenario(FEATURE_FILE, "CloudDriveBrowserService rejects boolean and negative remote item sizes")
def test_cloud_browser_normalizes_bool_and_negative_sizes() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CloudDriveBrowserService rejects null bytes in local folder and item paths",
)
def test_cloud_browser_rejects_null_bytes() -> None:
    pass


@scenario(FEATURE_FILE, "validate_destination_name rejects control characters and null bytes")
def test_validate_destination_rejects_control_chars() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "AnythingLLM and LocalRAG providers percent-encode path segments and ignore bool counts",
)
def test_target_providers_encode_paths_and_ignore_bool_counts() -> None:
    pass


# --- Steps: JsonStateRepository ---


@given("a state JSON file with a non-string entry field")
def given_state_non_string(tmp_path: Path, ctx: dict[str, Any]) -> None:
    path = tmp_path / "state.json"
    path.write_text(
        json.dumps(
            {
                "entries": {
                    "doc1": {
                        "source_id": 123,
                        "content_hash": None,
                        "notebooklm_id": True,
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    ctx["state_repo"] = JsonStateRepository(path)


@when("the state repository loads the file")
def when_load_state(ctx: dict[str, Any]) -> None:
    try:
        ctx["state_repo"].load()
    except Exception as exc:  # noqa: BLE001
        ctx["error"] = exc


@then("a StateError is raised")
def then_state_error_raised(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx.get("error"), StateError)


# --- Steps: AtomicWatchlistRepository ---


@given("a watchlist JSON file with a boolean interval_seconds")
def given_watchlist_bool_interval(tmp_path: Path, ctx: dict[str, Any]) -> None:
    path = tmp_path / "watchlist.json"
    path.write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "entry_id": "e1",
                        "target_uri": "https://example.com",
                        "title": "Example",
                        "interval_seconds": True,
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    ctx["watchlist_repo"] = AtomicWatchlistRepository(path)


@when("the watchlist repository loads entries")
def when_load_watchlist_entries(ctx: dict[str, Any]) -> None:
    try:
        ctx["watchlist_repo"].load_entries()
    except Exception as exc:  # noqa: BLE001
        ctx["error"] = exc


@given("a baseline snapshot path that is a symlink to an external file")
def given_symlinked_baseline(tmp_path: Path, ctx: dict[str, Any]) -> None:
    repo = AtomicWatchlistRepository(tmp_path / "watchlist.json", tmp_path / "snapshots")
    repo.snapshots_dir.mkdir(parents=True, exist_ok=True)
    external = tmp_path / "external.txt"
    external.write_text("outside", encoding="utf-8")
    link = repo.snapshots_dir / repo._safe_entry_filename("entry_1")  # noqa: SLF001
    link.symlink_to(external)
    ctx["watchlist_repo"] = repo


@when("the watchlist repository loads the baseline snapshot")
def when_load_baseline(ctx: dict[str, Any]) -> None:
    try:
        ctx["watchlist_repo"].load_baseline("entry_1")
    except Exception as exc:  # noqa: BLE001
        ctx["error"] = exc


# --- Steps: WebhookRelay ---


@given("a webhook event dictionary with a non-ASCII signature or NaN payload")
def given_hostile_webhook_sigs(ctx: dict[str, Any]) -> None:
    ctx["events"] = [
        {"event_id": "1", "event_type": "sync", "payload": {}, "signature": "caf\u00e9"},
        {"event_id": "2", "event_type": "sync", "payload": {"x": float("nan")}, "signature": "abc"},
    ]


@when("the webhook signature is verified")
def when_verify_sigs(ctx: dict[str, Any]) -> None:
    secret = "test_signing_key"  # pragma: allowlist secret  # noqa: S105
    ctx["sig_results"] = [verify_signature(ev, secret) for ev in ctx["events"]]


@then("verification returns False without raising")
def then_sigs_false(ctx: dict[str, Any]) -> None:
    assert ctx["sig_results"] == [False, False]


@given("a webhook endpoint URL with malformed IPv6 brackets")
def given_malformed_ipv6(ctx: dict[str, Any]) -> None:
    ctx["endpoint"] = WebhookEndpoint(url="http://[invalid/hook")


@given("a webhook endpoint with CRLF characters in a custom header")
def given_crlf_header(ctx: dict[str, Any]) -> None:
    ctx["endpoint"] = WebhookEndpoint(
        url="https://example.com/hook",
        headers={"X-Custom": "ok\r\nX-Injected: bad"},
    )


@when("the webhook hub dispatches an event to the endpoint")
def when_dispatch_endpoint(ctx: dict[str, Any]) -> None:
    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="ok")

    client = httpx.Client(transport=httpx.MockTransport(handler))
    event = WebhookEvent(event_type="sync", payload={"ok": True})
    with WebhookRelayHub(http_client=client) as hub:
        ctx["dispatch_result"] = hub.dispatch_to_endpoint(ctx["endpoint"], event)
    client.close()


@then("the dispatch result reports failure with zero attempts")
def then_dispatch_failed_zero(ctx: dict[str, Any]) -> None:
    res: WebhookDispatchResult = ctx["dispatch_result"]
    assert res.success is False
    assert res.attempts == 0
    assert res.error


# --- Steps: Cloud storage scrapers ---


@given("spoofed Google Drive, OneDrive, and Dropbox URLs")
def given_spoofed_urls(ctx: dict[str, Any]) -> None:
    ctx["checks"] = [
        (GoogleDriveScraper, "https://drive.google.com.evil.com/x", False),
        (GoogleDriveScraper, "https://drive.google.com@127.0.0.1/x", False),
        (GoogleDriveScraper, "https://drive.google.com/file/d/1", True),
        (OneDriveScraper, "https://evil-sharepoint.com/x", False),
        (OneDriveScraper, "https://tenant.sharepoint.com/doc", True),
        (DropboxScraper, "https://notdropbox.com/x", False),
        (DropboxScraper, "https://www.dropbox.com/s/abc", True),
    ]


@when("scraper can_handle checks are evaluated")
def when_eval_can_handle(ctx: dict[str, Any]) -> None:
    ctx["results"] = [(cls.can_handle(url), expected, url) for cls, url, expected in ctx["checks"]]


@then("every spoofed URL is rejected while valid URLs are accepted")
def then_spoofed_rejected(ctx: dict[str, Any]) -> None:
    for actual, expected, url in ctx["results"]:
        assert actual is expected, f"{url} -> {actual} != {expected}"


@given("a Google Drive JSON payload with null title and null content")
def given_gdrive_null_json(ctx: dict[str, Any]) -> None:
    payload = json.dumps({"id": None, "title": None, "content": None, "author": None})
    ctx["scraper"] = GoogleDriveScraper(fetcher=lambda _url: payload)


@when("sources are extracted from the payload")
def when_extract_sources(ctx: dict[str, Any]) -> None:
    ctx["docs"] = ctx["scraper"].extract_sources("https://drive.google.com/file/d/1")


@then("a SourceDocument is returned with safe string fields")
def then_safe_source_doc(ctx: dict[str, Any]) -> None:
    docs = ctx["docs"]
    assert len(docs) == 1
    assert isinstance(docs[0].id, str)
    assert isinstance(docs[0].title, str)
    assert isinstance(docs[0].content, str)
    assert isinstance(docs[0].metadata.author, str)


# --- Steps: CloudDriveBrowserService ---


@given("remote item payloads with boolean True and negative size_bytes")
def given_bad_size_items(ctx: dict[str, Any]) -> None:
    ctx["raw_items"] = [
        {"id": "1", "name": "a.txt", "size_bytes": True},
        {"id": "2", "name": "b.txt", "size_bytes": -42},
    ]


@when("the remote items are parsed")
def when_parse_remote_items(ctx: dict[str, Any]) -> None:
    ctx["parsed_items"] = [
        CloudDriveBrowserService._parse_single_remote_item(it, "/")  # noqa: SLF001
        for it in ctx["raw_items"]
    ]


@then("size_bytes is normalized to zero")
def then_sizes_zero(ctx: dict[str, Any]) -> None:
    assert all(item.size_bytes == 0 for item in ctx["parsed_items"])


@given("a local sync folder and paths containing an embedded null byte")
def given_null_byte_paths(tmp_path: Path, ctx: dict[str, Any]) -> None:
    sync_dir = tmp_path / "sync"
    sync_dir.mkdir()
    ctx["sync_dir"] = sync_dir
    ctx["target_file"] = tmp_path / "out.txt"
    ctx["service"] = CloudDriveBrowserService(local_folders={"gdrive": sync_dir})


@when("listing the folder or fetching local item content")
def when_null_byte_ops(ctx: dict[str, Any]) -> None:
    errors: list[Exception] = []
    try:
        ctx["service"]._list_local_folder(ctx["sync_dir"], "sub\x00dir")  # noqa: SLF001
    except Exception as exc:  # noqa: BLE001
        errors.append(exc)
    bad_item = CloudDriveItem(
        item_id="1",
        name="bad.txt",
        item_type="file",
        path="sub\x00bad.txt",
    )
    try:
        ctx["service"]._fetch_local_item_content(  # noqa: SLF001
            bad_item,
            ctx["target_file"],
            ctx["sync_dir"],
        )
    except Exception as exc:  # noqa: BLE001
        errors.append(exc)
    ctx["errors"] = errors


@then("a ValidationError is raised")
def then_validation_errors(ctx: dict[str, Any]) -> None:
    if "errors" in ctx:
        assert len(ctx["errors"]) == 2
        assert all(isinstance(err, ValidationError) for err in ctx["errors"])
    else:
        assert isinstance(ctx.get("error"), ValidationError)


# --- Steps: target_provider ---


@given("a destination title containing a null byte or newline")
def given_bad_destination(ctx: dict[str, Any]) -> None:
    ctx["titles"] = ["foo\x00bar", "foo\nbar"]


@when("validate_destination_name is called")
def when_validate_destination(ctx: dict[str, Any]) -> None:
    errors: list[Exception] = []
    for title in ctx["titles"]:
        try:
            validate_destination_name(title)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
    ctx["errors"] = errors


@given("mocked AnythingLLM and LocalRAG HTTP clients")
def given_mock_providers(ctx: dict[str, Any]) -> None:
    paths: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        paths.append(request.url.raw_path.decode("ascii"))
        if request.url.path == "/api/v1/workspaces":
            return httpx.Response(200, json={"workspaces": [{"id": "w1", "source_count": True}]})
        if request.url.path == "/api/v1/rag/collections":
            return httpx.Response(200, json={"collections": [{"id": "c1", "document_count": True}]})
        return httpx.Response(200, json={})

    client = httpx.Client(base_url="http://mock", transport=httpx.MockTransport(handler))
    ctx["paths"] = paths
    ctx["client"] = client
    ctx["anythingllm"] = AnythingLLMProvider(base_url="http://mock", client=client)
    ctx["localrag"] = LocalRAGProvider(base_url="http://mock", client=client)


@when("deleting traversal IDs and listing notebooks with boolean counts")
def when_provider_ops(ctx: dict[str, Any]) -> None:
    ctx["allm_books"] = ctx["anythingllm"].list_notebooks()
    ctx["rag_books"] = ctx["localrag"].list_notebooks()
    ctx["anythingllm"].delete_source("../ws", "doc?a=1")
    ctx["localrag"].delete_source("../col", "doc#frag")
    ctx["client"].close()


@then("path segments are percent-encoded and boolean counts do not render as True")
def then_encoded_and_no_bool(ctx: dict[str, Any]) -> None:
    assert ctx["allm_books"][0]["source_count"] == "0"
    assert ctx["rag_books"][0]["source_count"] == "0"
    joined = "\n".join(ctx["paths"])
    assert "..%2Fws/doc%3Fa%3D1" in joined
    assert "..%2Fcol/documents/doc%23frag" in joined

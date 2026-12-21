"""pytest-bdd step definitions for cap42_dashboard_emit_error_handling.feature."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Any

import pytest
from fastapi.testclient import TestClient
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.state import GuiWorkspaceState
from notebookbridge.gui.web_dashboard import create_app

if TYPE_CHECKING:
    from pathlib import Path

FEATURE_FILE = "../../features/monitoring_diagnostics/cap42_dashboard_emit_error_handling.feature"


@pytest.fixture
def context() -> dict[str, Any]:
    """Shared BDD scenario context."""
    return {}


@scenario(
    FEATURE_FILE,
    "Catch fetch rejections in emit-event-form submit handler",
)
def test_catch_fetch_rejections_in_emit_event_form_submit_handler() -> None:
    """Verify /api/v1/events/emit fetch rejections are caught and reported."""


@scenario(
    FEATURE_FILE,
    "Persist watchlist webhook_url and secret reference across state reloads",
)
def test_persist_watchlist_webhook_url_and_secret_reference_across_state_reloads() -> None:
    """Verify webhook_url and webhook_secret_ref persist without plaintext secrets."""


@given("the Web Dashboard HTML template returned by get_dashboard_html")
def given_dashboard_html(context: dict[str, Any]) -> None:
    """Fetch dashboard HTML served by get_dashboard_html."""
    client = TestClient(create_app())
    response = client.get("/")
    assert response.status_code == 200
    context["html"] = response.text


@when("the #emit-event-form submit handler invokes fetch for /api/v1/events/emit")
def when_locate_emit_submit_handler(context: dict[str, Any]) -> None:
    """Extract the #emit-event-form submit handler body from the dashboard HTML."""
    html_text: str = context["html"]
    match = re.search(
        r'emitForm\.addEventListener\("submit",\s*async function \(e\)\s*\{(.*?)\n {12}\}\);',
        html_text,
        re.DOTALL,
    )
    assert match is not None, "emitForm submit handler not found"
    handler_body = match.group(1)
    assert 'fetch("/api/v1/events/emit"' in handler_body
    context["handler_body"] = handler_body


@then("the fetch call is wrapped in a try...catch block matching hydrateInitialState")
def then_fetch_wrapped_in_try_catch(context: dict[str, Any]) -> None:
    """Assert fetch call is inside a try...catch (_err) block."""
    handler_body: str = context["handler_body"]
    try_catch_match = re.search(
        r'try\s*\{\s*const res = await fetch\("/api/v1/events/emit"'
        r"[\s\S]*?\}\s*catch\s*\(_err\)\s*\{([\s\S]*?)\}",
        handler_body,
    )
    assert try_catch_match is not None, (
        "fetch('/api/v1/events/emit') must be wrapped in try { ... } catch (_err) { ... }"
    )
    context["catch_body"] = try_catch_match.group(1)


@then("network rejections update emitFeedbackEl with a user-visible failure message")
def then_catch_updates_emit_feedback(context: dict[str, Any]) -> None:
    """Assert catch block sets emitFeedbackEl.textContent with a failure message."""
    catch_body: str = context["catch_body"]
    assert "emitFeedbackEl.textContent" in catch_body
    assert "Publish failed" in catch_body


@given("a GuiWorkspaceState registering a watchlist entry with webhook_url and webhook_secret_ref")
def given_gui_state_with_webhook_entry(context: dict[str, Any], tmp_path: Path) -> None:
    """Create a GuiWorkspaceState and register a watchlist entry with webhook fields."""
    state = GuiWorkspaceState(state_dir=tmp_path)
    webhook_url = "https://hooks.example.test/notebookbridge"
    webhook_secret_ref = "keyring://notebookbridge/hooks/primary"  # noqa: S105  # pragma: allowlist secret
    plaintext_secret = "do-not-persist-plaintext-secret"  # noqa: S105  # pragma: allowlist secret

    entry = state.register_watchlist_entry(
        target_uri="https://example.test/feed",
        title="Example Feed",
        entry_id="wl_cap42_test",
        webhook_url=webhook_url,
        webhook_secret=plaintext_secret,
        webhook_secret_ref=webhook_secret_ref,
    )
    context["state"] = state
    context["state_dir"] = tmp_path
    context["entry_id"] = entry["entry_id"]
    context["webhook_url"] = webhook_url
    context["webhook_secret_ref"] = webhook_secret_ref
    context["plaintext_secret"] = plaintext_secret


@when("sync_state_dir reloads watchlist.json from disk")
def when_sync_state_dir_reloads(context: dict[str, Any]) -> None:
    """Reload state from disk using a fresh GuiWorkspaceState instance."""
    state_dir: Path = context["state_dir"]
    reloaded = GuiWorkspaceState(state_dir=state_dir)
    reloaded.sync_state_dir(state_dir)
    context["reloaded_state"] = reloaded


@then("webhook_url and webhook_secret_ref are preserved on the reloaded entry")
def then_webhook_fields_preserved(context: dict[str, Any]) -> None:
    """Verify webhook_url and webhook_secret_ref round-trip through watchlist.json."""
    reloaded: GuiWorkspaceState = context["reloaded_state"]
    entry_id: str = context["entry_id"]
    matches = [e for e in reloaded.watchlist_entries if e.get("entry_id") == entry_id]
    assert len(matches) == 1
    entry = matches[0]
    assert entry["webhook_url"] == context["webhook_url"]
    assert entry["webhook_secret_ref"] == context["webhook_secret_ref"]


@then("no plaintext webhook_secret value is written to watchlist.json")
def then_no_plaintext_secret_written(context: dict[str, Any]) -> None:
    """Verify watchlist.json contains neither plaintext secret nor webhook_secret key."""
    watchlist_path: Path = context["state_dir"] / "watchlist.json"
    raw_text = watchlist_path.read_text(encoding="utf-8")
    assert context["plaintext_secret"] not in raw_text
    parsed = json.loads(raw_text)
    for item in parsed.get("entries", []):
        assert "webhook_secret" not in item

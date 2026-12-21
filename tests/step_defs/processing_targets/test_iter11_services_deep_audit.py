"""Step definitions for Iteration 11 services deep audit BDD scenarios."""

from __future__ import annotations

import ast
import asyncio
import json
import logging
import sqlite3
from typing import TYPE_CHECKING, Any
from unittest.mock import MagicMock

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.domain.exceptions import StateError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.services.ast_security_service import ASTSecurityService
from notebookbridge.services.hardened_event_hub import HardenedEventHub
from notebookbridge.services.notebook_sync_coordinator import (
    LocalDeletionResult,
    NotebookSyncCoordinator,
)
from notebookbridge.services.source_library import SourceLibraryService
from notebookbridge.services.sync_ledger import (
    BundleManifest,
    SyncLedgerEntry,
    SyncLedgerService,
)
from notebookbridge.services.validation import _extract_cookies_from_sqlite
from notebookbridge.services.web_discovery import WebResourceDiscoveryService

if TYPE_CHECKING:
    from pathlib import Path

    from notebookbridge.services.event_hub import PipelineEvent

FEATURE_FILE = "../../features/processing_targets/iter11_services_deep_audit.feature"


@scenario(
    FEATURE_FILE,
    "Multi-notebook remote deletion aggregates results across all linked notebooks",
)
def test_multi_notebook_remote_deletion_aggregates_results() -> None:
    """Verify delete_local_sources merges SelectiveRemovalResult across notebooks."""


@scenario(
    FEATURE_FILE,
    "SQLite cookie extraction handles paths containing URI-special characters",
)
def test_sqlite_cookie_extraction_uri_special_chars() -> None:
    """Verify _extract_cookies_from_sqlite handles '#', '?', and '%' in paths."""


@scenario(
    FEATURE_FILE,
    "AST auto-fix preserves future imports and module docstring ordering",
)
def test_ast_autofix_preserves_future_imports() -> None:
    """Verify auto_fix_code inserts imports after docstrings and __future__ imports."""


@scenario(
    FEATURE_FILE,
    "Web discovery rejects candidates with non-finite relevance scores",
)
def test_web_discovery_rejects_non_finite_scores() -> None:
    """Verify discover_candidates filters out NaN and infinite relevance scores."""


@scenario(
    FEATURE_FILE,
    "SyncLedgerService rejects boolean schema version and preserves clean lock state",
)
def test_sync_ledger_rejects_boolean_schema_version() -> None:
    """Verify SyncLedgerService.load_ledger rejects bool schema_version."""


@scenario(
    FEATURE_FILE,
    "HardenedEventHub prunes failing subscribers and scrubs secrets from warnings",
)
def test_hardened_event_hub_prunes_and_scrubs() -> None:
    """Verify HardenedEventHub isolates failures, prunes, and redacts tokens."""


@given("a workspace with a source linked to two remote notebooks", target_fixture="ctx")
def given_multi_notebook_workspace(tmp_path: Path) -> dict[str, Any]:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    src_file = workspace / "shared-doc.md"
    src_file.write_text("# Shared Doc\n\nBody text.\n", encoding="utf-8")

    state_dir = tmp_path / "state"
    ledger_service = SyncLedgerService(state_dir)
    for slug, remote_id in (("alpha-nb", "rem-alpha-1"), ("beta-nb", "rem-beta-2")):
        entry = SyncLedgerEntry(
            source_id="shared-doc",
            part_index=0,
            title="Shared Doc",
            content_hash="abc123",
            logical_hash="abc123",
            target_type="notebooklm",
            notebook_slug=slug,
            bundle_id=f"bundle-{slug}",
            remote_source_id=remote_id,
            last_synced_at="2026-01-01T00:00:00+00:00",
        )
        bundle = BundleManifest(
            bundle_id=f"bundle-{slug}",
            generation=1,
            remote_source_id=remote_id,
            member_source_ids=["shared-doc"],
            member_content_hashes={"shared-doc": "abc123"},
            word_count=3,
            pending_delete=False,
        )
        ledger_service.commit_export_mapping(
            notebook_slug=slug,
            target_type="notebooklm",
            entries=[entry],
            bundles=[bundle],
        )

    provider = MagicMock()
    provider.ensure_notebook_exists.side_effect = lambda slug: f"nb-{slug}"
    provider.delete_source.return_value = True

    coordinator = NotebookSyncCoordinator(
        library_service=SourceLibraryService(),
        ledger_service=ledger_service,
    )
    return {
        "coordinator": coordinator,
        "workspace": workspace,
        "src_file": src_file,
        "provider": provider,
    }


@when("the local source is deleted with remote removal enabled")
def when_delete_local_source_remote(ctx: dict[str, Any]) -> None:
    result: LocalDeletionResult = ctx["coordinator"].delete_local_sources(
        paths=[ctx["src_file"]],
        workspace_dir=ctx["workspace"],
        remove_remote=True,
        target_provider=ctx["provider"],
    )
    ctx["result"] = result


@then("the aggregated remote removal result contains deleted remote IDs from both notebooks")
def then_aggregated_remote_ids(ctx: dict[str, Any]) -> None:
    result: LocalDeletionResult = ctx["result"]
    assert result.remote_result is not None
    assert sorted(result.remote_result.deleted_remote_ids) == ["rem-alpha-1", "rem-beta-2"]


@given(
    "a Chrome profile directory containing a hash character and a Google cookie database",
    target_fixture="ctx",
)
def given_profile_with_hash_char(tmp_path: Path) -> dict[str, Any]:
    profile_dir = tmp_path / "profile#1%test"
    profile_dir.mkdir(parents=True)
    db_path = profile_dir / "Cookies"
    conn = sqlite3.connect(str(db_path))
    try:
        conn.execute("CREATE TABLE cookies (host_key TEXT, name TEXT, value TEXT)")
        conn.execute(
            "INSERT INTO cookies (host_key, name, value) VALUES (?, ?, ?)",
            (".google.com", "SID", "fake-cookie-val"),
        )
        conn.commit()
    finally:
        conn.close()
    return {"profile_dir": profile_dir}


@when("cookies are extracted from the profile directory")
def when_extract_cookies(ctx: dict[str, Any]) -> None:
    ctx["cookies"] = _extract_cookies_from_sqlite(ctx["profile_dir"])


@then("the Google cookie is returned accurately")
def then_google_cookie_returned(ctx: dict[str, Any]) -> None:
    assert ctx["cookies"] == {"SID": "fake-cookie-val"}


@given(
    "Python source code with a module docstring, a future import, and an eval call",
    target_fixture="ctx",
)
def given_code_with_future_import() -> dict[str, Any]:
    code = (
        '"""Sample module docstring."""\n'
        "from __future__ import annotations\n\n"
        "def parse(raw: str) -> object:\n"
        "    return eval(raw)\n"
    )
    return {"code": code, "service": ASTSecurityService()}


@when("ASTSecurityService auto-fixes the code")
def when_ast_autofix(ctx: dict[str, Any]) -> None:
    repaired, report = ctx["service"].auto_fix_code(ctx["code"])
    ctx["repaired"] = repaired
    ctx["report"] = report


@then("the repaired code remains syntactically valid Python")
def then_repaired_code_valid_python(ctx: dict[str, Any]) -> None:
    tree = ast.parse(ctx["repaired"])
    assert tree is not None


@then("the repaired code replaces eval with ast.literal_eval after the future import")
def then_eval_replaced_after_future(ctx: dict[str, Any]) -> None:
    repaired: str = ctx["repaired"]
    assert "ast.literal_eval(raw)" in repaired
    future_idx = repaired.index("from __future__ import annotations")
    import_idx = repaired.index("import ast")
    assert import_idx > future_idx


@given(
    "a search adapter returning a NaN score, an infinity score, and a valid score",
    target_fixture="ctx",
)
def given_adapter_with_non_finite_scores() -> dict[str, Any]:
    def adapter(_query: str) -> list[dict[str, Any]]:
        return [
            {
                "url": "https://example.com/nan",
                "title": "NaN item",
                "relevance_score": float("nan"),
            },
            {
                "url": "https://example.com/inf",
                "title": "Inf item",
                "relevance_score": float("inf"),
            },
            {"url": "https://example.com/ok", "title": "Valid item", "relevance_score": 0.9},
        ]

    doc = SourceDocument(id="d1", title="Python Testing", content="pytestbdd testing guide")
    service = WebResourceDiscoveryService(search_adapter=adapter)
    return {"service": service, "docs": [doc]}


@when("WebResourceDiscoveryService discovers candidates")
def when_discover_candidates(ctx: dict[str, Any]) -> None:
    ctx["candidates"] = ctx["service"].discover_candidates(ctx["docs"], min_relevance=0.6)


@then("only the candidate with the valid finite score is returned")
def then_only_valid_candidate_returned(ctx: dict[str, Any]) -> None:
    urls = [c.url for c in ctx["candidates"]]
    assert urls == ["https://example.com/ok"]


@given("a temporary sync ledger file with a boolean schema version", target_fixture="ctx")
def given_ledger_with_bool_schema_version(tmp_path: Path) -> dict[str, Any]:
    state_dir = tmp_path / "bad_ledger"
    state_dir.mkdir()
    ledger_file = state_dir / "sync_ledger.json"
    ledger_file.write_text(
        json.dumps({"schema_version": True, "entries": {}, "bundles": {}}),
        encoding="utf-8",
    )
    return {"service": SyncLedgerService(state_dir)}


@when("SyncLedgerService loads the ledger")
def when_load_bad_ledger(ctx: dict[str, Any]) -> None:
    with pytest.raises(StateError) as exc_info:
        ctx["service"].load_ledger()
    ctx["exc"] = exc_info.value


@then("a StateError is raised")
def then_state_error_raised(ctx: dict[str, Any]) -> None:
    assert "boolean" in str(ctx["exc"]).lower()


@given(
    "a HardenedEventHub with a failing subscriber that leaks a Bearer token "
    "and a healthy subscriber",
    target_fixture="ctx",
)
def given_hardened_event_hub() -> dict[str, Any]:
    hub = HardenedEventHub()
    received: list[PipelineEvent] = []

    def bad_listener(_event: PipelineEvent) -> None:
        header_val = "sk_live_secret_token_99999"  # pragma: allowlist secret
        msg = f"Upstream rejected Authorization: Bearer {header_val}"
        raise RuntimeError(msg)

    def good_listener(event: PipelineEvent) -> None:
        received.append(event)

    hub.subscribe(bad_listener)
    hub.subscribe(good_listener)
    return {"hub": hub, "received": received}


@when("an event is published asynchronously")
def when_publish_event_async(ctx: dict[str, Any], caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.WARNING, logger="notebookbridge.services.hardened_event_hub"):
        asyncio.run(ctx["hub"].publish_event("test_event", {"ok": True}))
    ctx["logs"] = caplog.text


@then("the healthy subscriber receives the event")
def then_healthy_receives_event(ctx: dict[str, Any]) -> None:
    assert len(ctx["received"]) == 1
    assert ctx["received"][0].event_type == "test_event"


@then("the failing subscriber is pruned")
def then_failing_is_pruned(ctx: dict[str, Any]) -> None:
    assert ctx["hub"].subscriber_count == 1


@then("the warning log redacts the Bearer token")
def then_warning_redacts_token(ctx: dict[str, Any]) -> None:
    assert "sk_live_secret_token_99999" not in ctx["logs"]  # pragma: allowlist secret
    assert "Bearer [REDACTED]" in ctx["logs"]

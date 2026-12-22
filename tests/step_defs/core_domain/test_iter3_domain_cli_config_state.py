"""BDD step definitions for Iteration 3 WS-3 domain, CLI, config, and state fixes."""

from __future__ import annotations

import json
import urllib.parse
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge import cli
from notebookbridge.cli.bug_reporter import GitHubBugReporter
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import ContextMetadata, MutationMetrics, SourceDocument
from notebookbridge.domain.watchlist import WatchlistEntry
from notebookbridge.gui.config import AppConfig, AppConfigStore

if TYPE_CHECKING:
    from pathlib import Path

    from _pytest.capture import CaptureFixture
    from _pytest.monkeypatch import MonkeyPatch

FEATURE_FILE = "../../features/core_domain/iter3_domain_cli_config_state.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Per-scenario mutable context dictionary."""
    return {}


@scenario(
    FEATURE_FILE,
    "Truncated GitHub issue URL scrubs secrets and cookies from title and body",
)
def test_truncated_issue_url_scrubs_title() -> None:
    """Verify truncated issue URLs never leak raw title secrets."""


@scenario(
    FEATURE_FILE,
    "Direct build_github_issue_url call scrubs Cookie headers and session cookies",
)
def test_direct_issue_url_scrubs_cookies() -> None:
    """Verify direct build_github_issue_url calls scrub cookie tokens."""


@scenario(
    FEATURE_FILE,
    "CLI setup show redacts gemini_api_key and primary_email",
)
def test_cli_setup_show_redacts_api_key() -> None:
    """Verify CLI setup --show redacts gemini_api_key alongside primary_email."""


@scenario(
    FEATURE_FILE,
    "CLI consolidate compact honors dry_run ingestion mode without archiving",
)
def test_cli_consolidate_compact_honors_dry_run() -> None:
    """Verify --compact --replace-in-place --confirm --ingestion-mode dry_run stays dry."""


@scenario(
    FEATURE_FILE,
    "SourceDocument preserves all ContextMetadata fields when backfilling source_url",
)
def test_source_document_preserves_metadata_fields() -> None:
    """Verify SourceDocument.__post_init__ preserves all ContextMetadata fields."""


@scenario(
    FEATURE_FILE,
    "WatchlistEntry rejects non-integer and infinite interval_seconds values",
)
def test_watchlist_entry_rejects_bad_float_intervals() -> None:
    """Verify WatchlistEntry.from_dict rejects fractional, NaN, and infinite intervals."""


@given("a GitHubBugReporter with a title containing PII and an API key and a long body")
def given_reporter_long_body(ctx: dict[str, Any]) -> None:
    ctx["reporter"] = GitHubBugReporter()
    ctx["email"] = "leakuser@example.com"
    ctx["api_key"] = "AIzaSyFAKEKEY0123456789ABCDEFGH"  # pragma: allowlist secret
    ctx["title"] = f"Crash for {ctx['email']} key={ctx['api_key']}"
    ctx["body"] = "stack line detail " * 300


@when("build_github_issue_url truncates the issue URL to fit MAX_ISSUE_URL_CHARS")
def when_build_truncated_url(ctx: dict[str, Any]) -> None:
    reporter: GitHubBugReporter = ctx["reporter"]
    ctx["url"] = reporter.build_github_issue_url(title=ctx["title"], body=ctx["body"])


@then("the resulting URL length does not exceed MAX_ISSUE_URL_CHARS")
def then_url_within_limit(ctx: dict[str, Any]) -> None:
    reporter: GitHubBugReporter = ctx["reporter"]
    assert len(ctx["url"]) <= reporter.MAX_ISSUE_URL_CHARS


@then("the URL does not leak the raw email or API key from the title")
def then_url_no_title_leak(ctx: dict[str, Any]) -> None:
    decoded = urllib.parse.unquote_plus(ctx["url"])
    assert ctx["email"] not in decoded
    assert ctx["api_key"] not in decoded


@given("a GitHubBugReporter with a body containing Set-Cookie and SID session tokens")
def given_reporter_with_cookies(ctx: dict[str, Any]) -> None:
    ctx["reporter"] = GitHubBugReporter()
    ctx["set_cookie_val"] = "secret_set_cookie_999"  # pragma: allowlist secret
    ctx["sid_val"] = "secret_sid_value_888"  # pragma: allowlist secret
    ctx["body"] = f"Set-Cookie: {ctx['set_cookie_val']}\nSID={ctx['sid_val']}"


@when("build_github_issue_url constructs a short issue URL")
def when_build_short_url(ctx: dict[str, Any]) -> None:
    reporter: GitHubBugReporter = ctx["reporter"]
    ctx["url"] = reporter.build_github_issue_url(title="Cookie test", body=ctx["body"])


@then("the resulting URL does not leak the cookie token values")
def then_url_no_cookie_leak(ctx: dict[str, Any]) -> None:
    decoded = urllib.parse.unquote_plus(ctx["url"])
    assert ctx["set_cookie_val"] not in decoded
    assert ctx["sid_val"] not in decoded
    assert "[REDACTED_COOKIE]" in decoded


@given("an AppConfig file containing both primary_email and gemini_api_key")
def given_config_with_secrets(ctx: dict[str, Any], tmp_path: Path) -> None:
    config_path = tmp_path / "config.json"
    ctx["email"] = "owner@example.com"
    ctx["api_key"] = "AIzaSyCONFIGSECRET0123456789XYZ"  # pragma: allowlist secret
    store = AppConfigStore(config_path=config_path)
    store.save(
        AppConfig(
            workspace_dir=str(tmp_path / "ws"),
            state_dir=str(tmp_path / "state"),
            downloads_dir=str(tmp_path / "dl"),
            primary_email=ctx["email"],
            gemini_api_key=ctx["api_key"],
        )
    )
    ctx["config_path"] = config_path


@when("the user runs CLI setup with --show")
def when_run_setup_show(ctx: dict[str, Any], capsys: CaptureFixture[str]) -> None:
    code = cli.main(["setup", "--config-path", str(ctx["config_path"]), "--show"])
    captured = capsys.readouterr()
    ctx["exit_code"] = code
    ctx["stdout"] = captured.out


@then("stdout contains redacted placeholders for primary_email and gemini_api_key")
def then_stdout_redacted(ctx: dict[str, Any]) -> None:
    assert ctx["exit_code"] == 0
    payload = json.loads(ctx["stdout"])
    assert payload["primary_email"] == "[REDACTED]"
    assert payload["gemini_api_key"] == "[REDACTED]"


@then("stdout does not contain the raw email or API key")
def then_stdout_no_raw_secrets(ctx: dict[str, Any]) -> None:
    assert ctx["email"] not in ctx["stdout"]
    assert ctx["api_key"] not in ctx["stdout"]


@given(
    "a source JSON file and a CLI consolidate compact command with "
    "replace-in-place and confirm and dry_run mode"
)
def given_consolidate_compact_dry_run(ctx: dict[str, Any], tmp_path: Path) -> None:
    src_file = tmp_path / "docs.json"
    src_file.write_text(
        json.dumps([{"id": "d1", "title": "Doc 1", "content": "Hello world"}]),
        encoding="utf-8",
    )
    ctx["tmp_path"] = tmp_path
    ctx["args"] = SimpleNamespace(
        source_file=str(src_file),
        bookmarks=None,
        notebook_name="nb-dry",
        max_words=500_000,
        compact=True,
        replace_in_place=True,
        confirm=True,
        new_notebook=None,
        backup_dir=str(tmp_path / "archives"),
        workspace_dir=str(tmp_path / "ws"),
        vault_dir=None,
        to_disk=False,
        to_obsidian=False,
        auto_fix_metadata=False,
        ingestion_mode="dry_run",
    )


@when("handle_consolidate executes")
def when_handle_consolidate_executes(
    ctx: dict[str, Any],
    monkeypatch: MonkeyPatch,
) -> None:
    recorded: dict[str, Any] = {}
    ctx["recorded"] = recorded

    class FakeCompactionResult:
        consolidated_sources: tuple[Any, ...] = ()
        mutation_metrics: MutationMetrics = MutationMetrics(added_count=0)
        target_notebook_name = "nb-dry"

        def format_metrics_summary(self) -> str:
            return "summary"

    class FakeEngine:
        def compact_notebook(self, **kwargs: Any) -> FakeCompactionResult:
            recorded.update(kwargs)
            return FakeCompactionResult()

    fake_mod = SimpleNamespace(
        CompactionTargetMode=SimpleNamespace(
            REPLACE_IN_PLACE="replace_in_place",
            CREATE_NEW_NOTEBOOK="create_new_notebook",
        ),
        SingleNotebookCompactionEngine=FakeEngine,
    )
    real_import = cli.importlib.import_module

    def fake_import(name: str, package: str | None = None) -> Any:
        if name == "notebookbridge.services.notebook_compaction":
            return fake_mod
        return real_import(name, package)

    fake_cfg = AppConfig(
        workspace_dir=str(ctx["tmp_path"] / "ws"),
        state_dir=str(ctx["tmp_path"] / "state"),
        downloads_dir=str(ctx["tmp_path"] / "dl"),
    )
    monkeypatch.setattr(cli.importlib, "import_module", fake_import)
    monkeypatch.setattr(cli, "_load_config_safe", lambda: (fake_cfg, 0))
    monkeypatch.setattr(cli, "_audit_consolidate_docs_if_needed", lambda _a, d: (d, 0))
    ctx["exit_code"] = cli.handle_consolidate(ctx["args"])


@then("compact_notebook is invoked with dry_run True and archive_dir None")
def then_compact_invoked_dry_run(ctx: dict[str, Any]) -> None:
    assert ctx["recorded"]["dry_run"] is True
    assert ctx["recorded"]["archive_dir"] is None


@then("the command exits with status 0")
def then_exit_zero(ctx: dict[str, Any]) -> None:
    assert ctx["exit_code"] == 0


@given(
    "a ContextMetadata instance with email, attachment, cache, and local flags "
    "set and no source_url"
)
def given_rich_metadata(ctx: dict[str, Any]) -> None:
    ctx["meta"] = ContextMetadata(
        sender="alice@example.com",
        subject="Quarterly Update",
        date="2026-01-15",
        is_attachment=True,
        is_cached=True,
        is_local=True,
        filename="report.pdf",
    )


@when("a SourceDocument is created with a url and that ContextMetadata")
def when_create_source_doc(ctx: dict[str, Any]) -> None:
    ctx["doc"] = SourceDocument(
        id="doc-1",
        title="Report",
        content="Body text",
        url="https://example.com/report",
        metadata=ctx["meta"],
    )


@then("source_url is backfilled and all email, attachment, cache, and local fields are preserved")
def then_metadata_preserved(ctx: dict[str, Any]) -> None:
    meta: ContextMetadata = ctx["doc"].metadata
    assert meta.source_url == "https://example.com/report"
    assert meta.sender == "alice@example.com"
    assert meta.subject == "Quarterly Update"
    assert meta.date == "2026-01-15"
    assert meta.is_attachment is True
    assert meta.is_cached is True
    assert meta.is_local is True


@given("raw watchlist entry dictionaries with fractional, NaN, and infinite interval_seconds")
def given_bad_watchlist_dicts(ctx: dict[str, Any]) -> None:
    ctx["payloads"] = [
        {"entry_id": "w1", "target_uri": "https://example.com/1", "interval_seconds": 60.5},
        {
            "entry_id": "w2",
            "target_uri": "https://example.com/2",
            "interval_seconds": float("nan"),
        },
        {
            "entry_id": "w3",
            "target_uri": "https://example.com/3",
            "interval_seconds": float("inf"),
        },
        {
            "entry_id": "w4",
            "target_uri": "https://example.com/4",
            "interval_seconds": float("-inf"),
        },
    ]


@when("WatchlistEntry.from_dict parses each dictionary")
def when_parse_bad_watchlist_dicts(ctx: dict[str, Any]) -> None:
    errors: list[type[BaseException] | None] = []
    for payload in ctx["payloads"]:
        try:
            WatchlistEntry.from_dict(payload)
            errors.append(None)
        except Exception as exc:  # noqa: BLE001
            errors.append(type(exc))
    ctx["errors"] = errors


@then("each parse raises ValidationError")
def then_all_validation_errors(ctx: dict[str, Any]) -> None:
    assert ctx["errors"] == [ValidationError] * len(ctx["payloads"])

"""Step definitions for Iteration 13 adversarial fuzz audit (WS-5)."""

from __future__ import annotations

import json
import math
from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.watchlist import WatchlistSourceKind
from notebookbridge.services.notebook_sync_coordinator import NotebookSyncCoordinator
from notebookbridge.services.payload_cache import PayloadCache
from notebookbridge.services.source_library import (
    SourceFilterCriteria,
    SourceLibraryEntry,
    SourceLibraryService,
)
from notebookbridge.services.sync_ledger import (
    SyncLedgerEntry,
    SyncLedgerService,
    SyncMappingLedger,
)
from notebookbridge.services.validation import PreflightValidator
from notebookbridge.services.watchlist_monitor import WatchlistMonitorService

if TYPE_CHECKING:
    from pathlib import Path

FEATURE = "../../features/security_resilience/iter13_adversarial_fuzz_audit.feature"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(FEATURE, "PayloadCache evicts digest-mismatched JSON cache envelope on disk")
def test_payload_cache_evicts_mismatched_digest() -> None:
    pass


@scenario(FEATURE, "PreflightValidator rejects boolean min_disk_gb and handles null-byte paths")
def test_validation_rejects_bool_and_null_byte() -> None:
    pass


@scenario(FEATURE, "PreflightValidator rejects invalid session health timeout values")
def test_validation_rejects_invalid_session_timeout() -> None:
    pass


@scenario(FEATURE, "WatchlistMonitorService rejects control characters in HTTP target URIs")
def test_watchlist_rejects_control_chars_in_uri() -> None:
    pass


@scenario(
    FEATURE,
    "WatchlistMonitorService blocks symlink escapes and catches null-byte local paths",
)
def test_watchlist_blocks_symlink_escape_and_null_path() -> None:
    pass


@scenario(
    FEATURE,
    "SourceLibraryService blocks traversal hashes during tombstone_and_vacuum",
)
def test_source_library_blocks_traversal_vacuum() -> None:
    pass


@scenario(
    FEATURE,
    "SourceLibraryService skips symlinks during legacy notebook migration",
)
def test_source_library_skips_symlinks_on_migration() -> None:
    pass


@scenario(
    FEATURE,
    "SourceLibraryService sorts extreme ISO timestamps without OverflowError",
)
def test_source_library_sorts_extreme_timestamps() -> None:
    pass


@scenario(
    FEATURE,
    "NotebookSyncCoordinator blocks sibling path traversal and unreadable UTF-8 files",
)
def test_coordinator_blocks_sibling_traversal() -> None:
    pass


@given("a PayloadCache backed by a temporary directory")
def given_payload_cache(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["cache"] = PayloadCache(cache_dir=tmp_path / "cache")


@when("a JSON cache file is poisoned with a mismatched digest envelope")
def when_poison_cache_file(ctx: dict[str, Any]) -> None:
    cache: PayloadCache = ctx["cache"]
    expected_digest = cache.compute_digest("legit content")
    poison_path = cache.cache_dir / f"{expected_digest}.json"
    poison_path.write_text(
        json.dumps({"digest": "0" * 64, "payload": {"evil": True}}),
        encoding="utf-8",
    )
    ctx["poison_path"] = poison_path
    ctx["lookup"] = cache.get("legit content")


@then("reading that entry returns a cache miss and removes the poisoned file")
def then_cache_miss_and_evicted(ctx: dict[str, Any]) -> None:
    assert ctx["lookup"].hit is False
    assert ctx["lookup"].cached_result is None
    assert not ctx["poison_path"].exists()


@given("a PreflightValidator instance")
def given_validator(ctx: dict[str, Any]) -> None:
    ctx["validator"] = PreflightValidator(min_disk_gb=0.001)


@when("I pass boolean min_disk_gb values or a path with an embedded null byte")
def when_bool_and_null_byte(ctx: dict[str, Any]) -> None:
    validator: PreflightValidator = ctx["validator"]
    bool_errors = 0
    for bad in (True, False):
        try:
            PreflightValidator(min_disk_gb=bad)  # type: ignore[arg-type]
        except ValidationError:
            bool_errors += 1
        try:
            validator.check_environment_health(min_disk_gb=bad)  # type: ignore[arg-type]
        except ValidationError:
            bool_errors += 1
    ctx["bool_errors"] = bool_errors
    ctx["null_result"] = validator.check_environment_health(path="bad\x00path")


@then("boolean min_disk_gb raises ValidationError and null-byte path returns invalid")
def then_bool_and_null_byte(ctx: dict[str, Any]) -> None:
    assert ctx["bool_errors"] == 4
    assert ctx["null_result"].is_valid is False
    assert len(ctx["null_result"].errors) == 1


@when("I call check_session_health with NaN, non-positive, or boolean timeouts")
def when_invalid_timeouts(ctx: dict[str, Any]) -> None:
    validator: PreflightValidator = ctx["validator"]
    rejected = 0
    for bad in (math.nan, math.inf, -1.0, 0.0, True, False):
        try:
            validator.check_session_health(timeout=bad)  # type: ignore[arg-type]
        except ValidationError:
            rejected += 1
    ctx["rejected_timeouts"] = rejected


@then("each invalid timeout raises ValidationError")
def then_invalid_timeouts(ctx: dict[str, Any]) -> None:
    assert ctx["rejected_timeouts"] == 6


@given("a WatchlistMonitorService with a temporary repository")
def given_watchlist_service(ctx: dict[str, Any], tmp_path: Path) -> None:
    repo = AtomicWatchlistRepository(tmp_path / "watchlist.json")
    ctx["watchlist"] = WatchlistMonitorService(repository=repo)


@when("I register an HTTP watchlist entry containing CRLF control characters")
def when_register_crlf_uri(ctx: dict[str, Any]) -> None:
    service: WatchlistMonitorService = ctx["watchlist"]
    errors: list[str] = []
    for bad_uri in (
        "https://example.com\r\nX-Injected: 1",
        "https://example.com/path\x00",
        "https://example.com/\nfoo",
    ):
        try:
            service.register_entry(
                target_uri=bad_uri,
                title="Bad URI",
                source_kind=WatchlistSourceKind.WEB_PAGE,
            )
        except ValidationError as exc:
            errors.append(str(exc))
    ctx["uri_errors"] = errors


@then("registration raises ValidationError")
def then_register_raises(ctx: dict[str, Any]) -> None:
    assert len(ctx["uri_errors"]) == 3


@given("a WatchlistMonitorService monitoring a local directory with an escaping symlink")
def given_watchlist_symlink_dir(ctx: dict[str, Any], tmp_path: Path) -> None:
    repo = AtomicWatchlistRepository(tmp_path / "watchlist.json")
    ctx["watchlist"] = WatchlistMonitorService(repository=repo)
    monitored = tmp_path / "monitored"
    monitored.mkdir()
    (monitored / "inside.md").write_text("safe content", encoding="utf-8")
    outside_secret = tmp_path / "outside_secret.txt"
    outside_secret.write_text("TOP_SECRET_DATA", encoding="utf-8")
    (monitored / "escape.md").symlink_to(outside_secret)
    ctx["monitored"] = monitored


@when("I read local content for the directory and for a null-byte path")
def when_read_local_content(ctx: dict[str, Any]) -> None:
    service: WatchlistMonitorService = ctx["watchlist"]
    ctx["dir_content"], ctx["dir_err"] = service._read_local_content(ctx["monitored"])  # noqa: SLF001
    from pathlib import Path as _Path

    ctx["null_content"], ctx["null_err"] = service._read_local_content(_Path("foo\x00bar"))  # noqa: SLF001


@then("the escaping symlink target is excluded and the null-byte path returns an error")
def then_symlink_excluded_and_null_err(ctx: dict[str, Any]) -> None:
    assert ctx["dir_err"] == ""
    assert "safe content" in ctx["dir_content"]
    assert "TOP_SECRET_DATA" not in ctx["dir_content"]
    assert ctx["null_content"] is None
    assert ctx["null_err"] != ""


@given("a workspace with a file outside the CAS blobs directory and a traversal ledger hash")
def given_traversal_vacuum_workspace(ctx: dict[str, Any], tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    blobs_dir = ws / ".library" / "blobs"
    blobs_dir.mkdir(parents=True)
    precious = ws / "precious.txt"
    precious.write_text("do not delete", encoding="utf-8")
    ledger = SyncMappingLedger(
        entries={
            "evil_key": SyncLedgerEntry(
                source_id="evil_src",
                part_index=0,
                title="Evil",
                content_hash="../../precious.txt",
                logical_hash="a" * 64,
                target_type="notebooklm",
                notebook_slug="nb",
            )
        }
    )
    ctx["ws"] = ws
    ctx["precious"] = precious
    ctx["ledger"] = ledger
    ctx["lib"] = SourceLibraryService()


@when("I run tombstone_and_vacuum for the malicious source ID")
def when_run_traversal_vacuum(ctx: dict[str, Any]) -> None:
    ctx["deleted"] = ctx["lib"].tombstone_and_vacuum(
        source_ids=["evil_src"],
        active_ledger=ctx["ledger"],
        workspace_dir=ctx["ws"],
    )


@then("the outside file remains intact and is not deleted")
def then_outside_file_intact(ctx: dict[str, Any]) -> None:
    assert ctx["precious"].exists()
    assert ctx["precious"].read_text(encoding="utf-8") == "do not delete"
    assert ctx["deleted"] == []


@given("a legacy notebooks directory containing a symlink to an outside markdown file")
def given_legacy_symlink_workspace(ctx: dict[str, Any], tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    slug_dir = ws / "notebooks" / "demo"
    slug_dir.mkdir(parents=True)
    outside = tmp_path / "outside.md"
    outside.write_text("# Outside\n\nSecret note.", encoding="utf-8")
    (slug_dir / "linked.md").symlink_to(outside)
    ctx["ws"] = ws
    ctx["outside"] = outside
    ctx["lib"] = SourceLibraryService()
    ctx["ledger_svc"] = SyncLedgerService(state_dir=ws / ".library")


@when("I run migrate_legacy_notebook_dirs")
def when_run_migration(ctx: dict[str, Any]) -> None:
    ctx["migrated_count"] = ctx["lib"].migrate_legacy_notebook_dirs(
        ctx["ws"],
        ctx["ledger_svc"],
    )


@then("the symlinked file is not migrated and the outside file remains intact")
def then_symlink_not_migrated(ctx: dict[str, Any]) -> None:
    assert ctx["migrated_count"] == 0
    assert ctx["outside"].exists()
    assert not (ctx["ws"] / "imported" / "demo" / "linked.md").exists()


@given("library entries containing extreme boundary ISO timestamps")
def given_extreme_timestamp_entries(ctx: dict[str, Any], tmp_path: Path) -> None:
    ctx["lib"] = SourceLibraryService()
    ctx["entries"] = [
        SourceLibraryEntry(
            source_id="s1",
            title="Min Boundary",
            path=tmp_path / "s1.md",
            content_hash="a" * 64,
            logical_hash="a" * 64,
            original_timestamp="0001-01-01T00:00:00-12:00",
            processed_timestamp="2026-01-01T00:00:00Z",
            original_source_location="s1.md",
            original_content_type="text/markdown",
            author="",
            tags=(),
            linked_notebooks=(),
            word_count=1,
        ),
        SourceLibraryEntry(
            source_id="s2",
            title="Max Boundary",
            path=tmp_path / "s2.md",
            content_hash="b" * 64,
            logical_hash="b" * 64,
            original_timestamp="9999-12-31T23:59:59+12:00",
            processed_timestamp="2026-01-01T00:00:00Z",
            original_source_location="s2.md",
            original_content_type="text/markdown",
            author="",
            tags=(),
            linked_notebooks=(),
            word_count=1,
        ),
        SourceLibraryEntry(
            source_id="s3",
            title="Normal",
            path=tmp_path / "s3.md",
            content_hash="c" * 64,
            logical_hash="c" * 64,
            original_timestamp="2026-06-01T12:00:00Z",
            processed_timestamp="2026-06-01T12:00:00Z",
            original_source_location="s3.md",
            original_content_type="text/markdown",
            author="",
            tags=(),
            linked_notebooks=(),
            word_count=1,
        ),
    ]


@when("I filter and sort by original_timestamp")
def when_filter_and_sort_extreme(ctx: dict[str, Any]) -> None:
    criteria = SourceFilterCriteria(sort_by="original_timestamp", descending=True)
    ctx["sorted"] = ctx["lib"].filter_and_sort(ctx["entries"], criteria)


@then("sorting succeeds without raising OverflowError")
def then_sort_succeeds(ctx: dict[str, Any]) -> None:
    assert len(ctx["sorted"]) == 3


@given("a workspace with an outside secret file and an invalid UTF-8 sibling file")
def given_sibling_traversal_workspace(ctx: dict[str, Any], tmp_path: Path) -> None:
    ws = tmp_path / "ws"
    ws.mkdir()
    outside_secret = tmp_path / "secret.md"
    outside_secret.write_text("SECRET_CONTENT", encoding="utf-8")
    bad_utf8 = ws / "bad_utf8.md"
    bad_utf8.write_bytes(b"\xff\xfe\xfd\x80")
    lib = SourceLibraryService()
    ledger = SyncLedgerService(state_dir=ws / ".library")
    ctx["ws"] = ws
    ctx["outside_secret"] = outside_secret
    ctx["coordinator"] = NotebookSyncCoordinator(library_service=lib, ledger_service=ledger)


@when("I resolve surviving siblings using traversal IDs and the corrupt filename")
def when_resolve_hostile_siblings(ctx: dict[str, Any]) -> None:
    coord: NotebookSyncCoordinator = ctx["coordinator"]
    ws: Path = ctx["ws"]
    outside: Path = ctx["outside_secret"]
    ctx["can_rel"] = coord._can_resolve_sibling("../secret", "", ws)  # noqa: SLF001
    ctx["can_abs"] = coord._can_resolve_sibling(str(outside), "", ws)  # noqa: SLF001
    ctx["doc_rel"] = coord._resolve_sibling_doc("../secret", "", ws)  # noqa: SLF001
    ctx["doc_abs"] = coord._resolve_sibling_doc(str(outside), "", ws)  # noqa: SLF001
    ctx["doc_null"] = coord._resolve_sibling_doc("bad\x00id", "", ws)  # noqa: SLF001
    ctx["doc_utf8"] = coord._resolve_sibling_doc("bad_utf8", "", ws)  # noqa: SLF001


@then("traversal IDs are rejected and invalid UTF-8 returns None without crashing")
def then_siblings_safe(ctx: dict[str, Any]) -> None:
    assert ctx["can_rel"] is False
    assert ctx["can_abs"] is False
    assert ctx["doc_rel"] is None
    assert ctx["doc_abs"] is None
    assert ctx["doc_null"] is None
    assert ctx["doc_utf8"] is None

"""BDD step definitions for Cap 43.1 persisted two-tier scan cache."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import shutil
from contextlib import suppress
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.services.source_library import (
    SCAN_CACHE_SCHEMA_VERSION,
    SourceLibraryService,
)

FEATURE_FILE = "../../features/sources_discovery/cap43_two_tier_scan_cache.feature"
MESSY_CORPUS_DIR = Path(__file__).resolve().parents[2] / "fixtures" / "messy_corpus"


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@scenario(
    FEATURE_FILE,
    "Reuse persisted scan cache entry when mtime_ns and size are unchanged",
)
def test_reuse_persisted_scan_cache_entry() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Recompute SHA-256 and metadata when force_rescan bypasses same-timestamp overwrite",
)
def test_recompute_on_force_rescan_same_timestamp() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Degrade cleanly to fresh scan on corrupt JSON or mismatched cache schema version",
)
def test_degrade_cleanly_on_corrupt_or_mismatched_cache() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Prune deleted files and handle missing symlinks and Unicode filenames safely",
)
def test_prune_deleted_and_handle_symlinks_unicode() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Persist scan cache atomically across restarts without leaving partial temp files",
)
def test_persist_scan_cache_atomically() -> None:
    pass


@given("a workspace containing deterministic Markdown and metadata fixtures from the messy corpus")
def given_workspace_with_messy_corpus(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ws = tmp_path / "workspace"
    ws.mkdir()
    for name in ("dup_alpha.md", "dup_beta.md", "unicode cafe note.md"):
        src = MESSY_CORPUS_DIR / name
        shutil.copy2(src, ws / name)
    ctx["ws"] = ws


@given(
    "an initial workspace scan has persisted scan_cache.json with "
    "schema_version, mtime_ns, size, sha256, and metadata"
)
def given_initial_scan_persisted(ctx: dict[str, Any]) -> None:
    ws: Path = ctx["ws"]
    service = SourceLibraryService()
    entries = service.index_workspace(ws)
    assert entries
    cache_path = ws / ".library" / "scan_cache.json"
    assert cache_path.is_file()
    payload = json.loads(cache_path.read_text(encoding="utf-8"))
    assert payload["schema_version"] == SCAN_CACHE_SCHEMA_VERSION
    assert payload["entries"]
    for record in payload["entries"].values():
        assert {"mtime_ns", "size", "sha256", "metadata", "schema_version"} <= set(record)
    ctx["initial_entries"] = {str(e.path.resolve()): e for e in entries}


@when("a new SourceLibraryService instance scans the workspace with force_rescan disabled")
def when_new_service_scans_without_force(ctx: dict[str, Any]) -> None:
    ws: Path = ctx["ws"]
    new_service = SourceLibraryService()
    with patch.object(
        new_service,
        "_parse_library_entry",
        side_effect=AssertionError("Tier 1 cache hit must not re-parse unchanged files"),
    ):
        ctx["entries"] = new_service.index_workspace(ws, force_rescan=False)


@then("unchanged files return cached metadata and sha256 without recomputing file hashes")
def then_unchanged_files_reuse_cached_metadata(ctx: dict[str, Any]) -> None:
    entries = ctx["entries"]
    initial = ctx["initial_entries"]
    assert len(entries) == len(initial)
    for entry in entries:
        prev = initial[str(entry.path.resolve())]
        assert entry.title == prev.title
        assert entry.content_hash == prev.content_hash
        assert entry.file_sha256 == prev.file_sha256
        assert len(entry.file_sha256) == 64


@then("each reused entry reports a cache hit status")
def then_entries_report_hit(ctx: dict[str, Any]) -> None:
    assert all(e.cache_status == "hit" for e in ctx["entries"])


@given("a workspace file whose initial scan is stored in scan_cache.json")
def given_single_file_cached(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ws = tmp_path / "workspace"
    ws.mkdir()
    target = ws / "note.md"
    target.write_text(
        "---\ntitle: Original\n---\nHello world alpha!\n", encoding="utf-8", newline="\n"
    )
    service = SourceLibraryService()
    initial = service.index_workspace(ws)
    assert len(initial) == 1
    ctx["ws"] = ws
    ctx["target"] = target
    ctx["orig_stat"] = target.stat()
    ctx["orig_sha256"] = initial[0].file_sha256


@given("the file bytes are overwritten while preserving the exact same mtime_ns and byte size")
def given_overwrite_same_mtime_and_size(ctx: dict[str, Any]) -> None:
    target: Path = ctx["target"]
    orig_stat: os.stat_result = ctx["orig_stat"]
    new_text = "---\ntitle: Overwrit\n---\nHello world bravo!\n"
    assert len(new_text.encode("utf-8")) == orig_stat.st_size
    target.write_bytes(new_text.encode("utf-8"))
    os.utime(target, ns=(orig_stat.st_atime_ns, orig_stat.st_mtime_ns))
    new_stat = target.stat()
    assert new_stat.st_size == orig_stat.st_size
    assert new_stat.st_mtime_ns == orig_stat.st_mtime_ns
    ctx["expected_sha256"] = hashlib.sha256(new_text.encode("utf-8")).hexdigest()


@when("SourceLibraryService scans the workspace with force_rescan enabled")
def when_scan_with_force_rescan(ctx: dict[str, Any]) -> None:
    service = SourceLibraryService()
    ctx["entries"] = service.index_workspace(ctx["ws"], force_rescan=True)


@then("the fast-path is bypassed and a fresh SHA-256 digest and metadata payload are computed")
def then_fast_path_bypassed(ctx: dict[str, Any]) -> None:
    entries = ctx["entries"]
    assert len(entries) == 1
    entry = entries[0]
    assert entry.cache_status == "forced"
    assert entry.title == "Overwrit"
    assert entry.file_sha256 == ctx["expected_sha256"]
    assert entry.file_sha256 != ctx["orig_sha256"]


@then("scan_cache.json is updated with the new digest")
def then_cache_file_updated(ctx: dict[str, Any]) -> None:
    cache_path = ctx["ws"] / ".library" / "scan_cache.json"
    payload = json.loads(cache_path.read_text(encoding="utf-8"))
    key = str(ctx["target"].resolve())
    assert payload["entries"][key]["sha256"] == ctx["expected_sha256"]


@given("a workspace whose scan_cache.json contains corrupt JSON or an outdated schema_version")
def given_corrupt_and_mismatched_caches(tmp_path: Path, ctx: dict[str, Any]) -> None:
    corrupt_ws = tmp_path / "corrupt_ws"
    (corrupt_ws / ".library").mkdir(parents=True)
    (corrupt_ws / "doc.md").write_text("---\ntitle: Good Doc\n---\nBody text.\n", encoding="utf-8")
    (corrupt_ws / ".library" / "scan_cache.json").write_text("{not valid json", encoding="utf-8")

    mismatch_ws = tmp_path / "mismatch_ws"
    (mismatch_ws / ".library").mkdir(parents=True)
    (mismatch_ws / "doc.md").write_text("---\ntitle: Good Doc\n---\nBody text.\n", encoding="utf-8")
    (mismatch_ws / ".library" / "scan_cache.json").write_text(
        json.dumps({"schema_version": SCAN_CACHE_SCHEMA_VERSION + 99, "entries": {}}),
        encoding="utf-8",
    )
    ctx["workspaces"] = [corrupt_ws, mismatch_ws]


@when("SourceLibraryService scans the workspace")
def when_service_scans_workspaces(ctx: dict[str, Any], caplog: pytest.LogCaptureFixture) -> None:
    service = SourceLibraryService()
    caplog.set_level(logging.WARNING)
    if "workspaces" in ctx:
        ctx["results"] = [service.index_workspace(ws) for ws in ctx["workspaces"]]
    else:
        ctx["entries"] = service.index_workspace(ctx["ws"])
    ctx["warnings"] = [r.getMessage() for r in caplog.records if r.levelno >= logging.WARNING]


@then("a warning is logged without crashing startup or raising an unhandled exception")
def then_warning_logged(ctx: dict[str, Any]) -> None:
    assert len(ctx["warnings"]) >= 2


@then("a fresh scan succeeds and persists a valid scan_cache.json using the current schema_version")
def then_fresh_scan_persists_valid_cache(ctx: dict[str, Any]) -> None:
    for ws, entries in zip(ctx["workspaces"], ctx["results"], strict=True):
        assert len(entries) == 1
        assert entries[0].title == "Good Doc"
        cache_path = ws / ".library" / "scan_cache.json"
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
        assert payload["schema_version"] == SCAN_CACHE_SCHEMA_VERSION
        assert len(payload["entries"]) == 1


@given(
    "a workspace with a previously cached deleted file, a dangling symlink, "
    "and a Unicode filename with spaces"
)
def given_workspace_with_deleted_symlink_unicode(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ws = tmp_path / "workspace"
    ws.mkdir()
    deleted_file = ws / "ephemeral.md"
    deleted_file.write_text("---\ntitle: Ephemeral\n---\nBye.\n", encoding="utf-8")
    unicode_file = ws / "unicode café note.md"
    unicode_file.write_text("---\ntitle: Cafe Note\n---\nUnicode content.\n", encoding="utf-8")

    service = SourceLibraryService()
    service.index_workspace(ws)

    deleted_file.unlink()
    dangling = ws / "dangling.md"
    with suppress(OSError):
        # Windows without symlink privilege: simulate stale missing path handled in walk.
        dangling.symlink_to(ws / "does_not_exist.md")

    ctx["ws"] = ws
    ctx["deleted_key"] = str(deleted_file.resolve())
    ctx["unicode_file"] = unicode_file


@then("the deleted file key is pruned from scan_cache.json")
def then_deleted_key_pruned(ctx: dict[str, Any]) -> None:
    cache_path = ctx["ws"] / ".library" / "scan_cache.json"
    payload = json.loads(cache_path.read_text(encoding="utf-8"))
    assert ctx["deleted_key"] not in payload["entries"]


@then("the dangling symlink is skipped without error")
def then_dangling_symlink_skipped(ctx: dict[str, Any]) -> None:
    names = {e.path.name for e in ctx["entries"]}
    assert "dangling.md" not in names


@then("the Unicode filename is indexed and cached accurately under its normalized path")
def then_unicode_filename_cached(ctx: dict[str, Any]) -> None:
    unicode_key = str(ctx["unicode_file"].resolve())
    cache_path = ctx["ws"] / ".library" / "scan_cache.json"
    payload = json.loads(cache_path.read_text(encoding="utf-8"))
    assert unicode_key in payload["entries"]
    assert payload["entries"][unicode_key]["metadata"]["title"] == "Cafe Note"


@given("a workspace undergoing a scan that updates scan_cache.json")
def given_workspace_for_atomic_test(tmp_path: Path, ctx: dict[str, Any]) -> None:
    ws = tmp_path / "workspace"
    ws.mkdir()
    note = ws / "atomic.md"
    note.write_text("---\ntitle: Version One\n---\nContent 1.\n", encoding="utf-8")
    service = SourceLibraryService()
    service.index_workspace(ws)
    ctx["ws"] = ws
    ctx["note"] = note
    ctx["previous_cache"] = (ws / ".library" / "scan_cache.json").read_text(encoding="utf-8")


@when("the atomic write completes or encounters a simulated write failure before replacement")
def when_atomic_write_fails_then_succeeds(ctx: dict[str, Any]) -> None:
    note: Path = ctx["note"]
    note.write_text("---\ntitle: Version Two Updated\n---\nContent 2 longer.\n", encoding="utf-8")
    service = SourceLibraryService()
    with (
        patch(
            "notebookbridge.services.source_library.atomic_replace_with_retry",
            side_effect=OSError("simulated disk failure"),
        ),
        pytest.raises(OSError, match="simulated disk failure"),
    ):
        service.index_workspace(ctx["ws"])
    ctx["cache_after_failure"] = (ctx["ws"] / ".library" / "scan_cache.json").read_text(
        encoding="utf-8"
    )
    ctx["entries_after_restart"] = SourceLibraryService().index_workspace(ctx["ws"])


@then("the cache directory contains no leftover .tmp partial files")
def then_no_leftover_tmp_files(ctx: dict[str, Any]) -> None:
    cache_dir = ctx["ws"] / ".library"
    tmp_files = list(cache_dir.glob("*.tmp"))
    assert tmp_files == []


@then(
    "a subsequent SourceLibraryService restart reads either the complete previous "
    "or complete updated scan_cache.json"
)
def then_restart_reads_complete_cache(ctx: dict[str, Any]) -> None:
    assert ctx["cache_after_failure"] == ctx["previous_cache"]
    payload = json.loads((ctx["ws"] / ".library" / "scan_cache.json").read_text(encoding="utf-8"))
    assert payload["schema_version"] == SCAN_CACHE_SCHEMA_VERSION
    assert ctx["entries_after_restart"][0].title == "Version Two Updated"

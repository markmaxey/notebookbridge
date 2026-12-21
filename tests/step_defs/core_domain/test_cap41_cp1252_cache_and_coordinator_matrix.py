"""BDD matrix tests for Cap 41 CLI cp1252 safety, SourceLibrary, and coordinator isolation."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from pytest_bdd import given, parsers, scenario, then, when

from notebookbridge.cli import main as cli_main
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.services.notebook_sync_coordinator import NotebookSyncCoordinator
from notebookbridge.services.source_library import (
    SourceFilterCriteria,
    SourceLibraryEntry,
    SourceLibraryService,
)
from notebookbridge.services.sync_ledger import (
    BundleManifest,
    SyncLedgerEntry,
    SyncLedgerService,
)

FEATURE_FILE = "../../features/core_domain/cap41_cp1252_cache_and_coordinator_matrix.feature"

_UNICODE_TITLE = "日本語タイトル 🚀→Alpha"
_UNICODE_SOURCE_ID = "ソース→α1"  # noqa: RUF001
_UNICODE_FILENAME = "doc_café_日本語.md"
_UNICODE_NOTEBOOK = "ノート🚀→β"


class _FakeTargetProvider:
    """Minimal in-memory TargetProvider for coordinator isolation tests."""

    def __init__(self, *, fail_upload: bool = False) -> None:
        self._fail_upload = fail_upload
        self.deleted_calls: list[tuple[str, str]] = []
        self.uploaded_calls: list[tuple[str, str]] = []

    def target_name(self) -> str:
        return "notebooklm"

    def ensure_notebook_exists(self, title: str) -> str:
        return f"nb-{title}"

    def upload_document(self, notebook_id: str, document: SourceDocument) -> str:
        self.uploaded_calls.append((notebook_id, document.title))
        if self._fail_upload:
            msg = f"simulated upload failure for {notebook_id}"
            raise RuntimeError(msg)
        return f"remote-{notebook_id}-{document.source_id}"

    def list_notebooks(self) -> list[dict[str, str]]:
        return []

    def list_sources(self, notebook_id: str) -> list[dict[str, str]]:
        _ = notebook_id
        return []

    def delete_source(self, notebook_id: str, remote_source_id: str) -> bool:
        self.deleted_calls.append((notebook_id, remote_source_id))
        return True


@dataclass
class _FakeSession:
    extracted_documents: list[SourceDocument] = field(default_factory=list)


@dataclass
class _FakeWorkspaceState:
    active_notebook: str
    sessions: dict[str, _FakeSession]
    extracted_documents: list[SourceDocument] = field(default_factory=list)


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


def _write_md(path: Path, frontmatter_lines: list[str], body: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fm = "\n".join(frontmatter_lines)
    path.write_text(f"---\n{fm}\n---\n\n{body}\n", encoding="utf-8")


def _run_cli_cp1252(args: list[str]) -> subprocess.CompletedProcess[bytes]:
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "cp1252"
    return subprocess.run(  # noqa: S603
        [sys.executable, "-m", "notebookbridge.cli", *args],
        capture_output=True,
        env=env,
        check=False,
    )


def _make_coordinator(tmp_path: Path) -> tuple[NotebookSyncCoordinator, SyncLedgerService, Path]:
    ws = tmp_path / "workspace"
    ws.mkdir(parents=True, exist_ok=True)
    state_dir = tmp_path / "state"
    state_dir.mkdir(parents=True, exist_ok=True)
    ledger_svc = SyncLedgerService(state_dir=state_dir)
    lib_svc = SourceLibraryService()
    coord = NotebookSyncCoordinator(ledger_service=ledger_svc, library_service=lib_svc)
    return coord, ledger_svc, ws


def _add_ledger_entry(
    ledger_svc: SyncLedgerService,
    *,
    source_id: str,
    title: str,
    notebook_slug: str,
    remote_source_id: str,
    content_hash: str = "h1",
) -> None:
    ledger = ledger_svc.load_ledger()
    key = f"notebooklm::{notebook_slug}::{source_id}::0"
    ledger.entries[key] = SyncLedgerEntry(
        source_id=source_id,
        part_index=0,
        title=title,
        content_hash=content_hash,
        logical_hash=content_hash,
        target_type="notebooklm",
        notebook_slug=notebook_slug,
        remote_source_id=remote_source_id,
    )
    ledger_svc.save_ledger(ledger)


# --- Scenario bindings ---


@scenario(
    FEATURE_FILE,
    "CLI library list prints Unicode titles and paths safely under cp1252",
)
def test_cli_library_list_unicode_cp1252() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CLI library list json outputs ASCII-safe JSON for Unicode titles and paths under cp1252",
)
def test_cli_library_list_json_unicode_cp1252() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CLI library prune emits ASCII-safe errors for Unicode notebook names "
    "and source IDs under cp1252",
)
def test_cli_library_prune_unicode_error_cp1252() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CLI library list emits ASCII-safe error on corrupt ledger at Unicode path under cp1252",
)
def test_cli_library_list_corrupt_ledger_unicode_path_cp1252() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "CLI main prints library list safely to strict cp1252 TextIOWrapper streams",
)
def test_cli_main_strict_cp1252_text_io_wrapper() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SourceLibraryService invalidates cache on same-size rewrite with new mtime_ns",
)
def test_source_library_cache_invalidation_same_size_rewrite() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SourceLibraryService evicts deleted files from index cache",
)
def test_source_library_cache_eviction_on_delete() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SourceLibraryService handles corrupt YAML frontmatter without crashing",
)
def test_source_library_corrupt_yaml_frontmatter() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SourceLibraryService skips symlinked markdown files during workspace indexing",
)
def test_source_library_skips_symlinks() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SourceLibraryService filters naive and timezone-aware ISO-8601 dates accurately",
)
def test_source_library_naive_and_aware_date_filtering() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "SourceLibraryService validates inverted date ranges across timezone offsets",
)
def test_source_library_inverted_date_ranges_across_timezones() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Coordinator delete_local_sources propagates partial PermissionError failures in failed_paths",
)
def test_coordinator_delete_partial_permission_error() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Coordinator delete_local_sources captures vacuum OSError into failed_paths",
)
def test_coordinator_delete_vacuum_oserror() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Coordinator execute_merge isolates partial remote failure without corrupting ledger",
)
def test_coordinator_merge_partial_failure_ledger_isolation() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Coordinator execute_compaction isolates cross-notebook sources and "
    "preserves unrelated ledger entries on failure",
)
def test_coordinator_compaction_cross_notebook_isolation() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Coordinator isolates cross-notebook slug collisions during remove_sources_from_notebook",
)
def test_coordinator_remove_cross_notebook_slug_collision() -> None:
    pass


# --- Given steps ---


@given("a workspace containing a markdown source with Unicode title, source ID, and filename")
def given_unicode_workspace(tmp_path: Path, context: dict[str, Any]) -> None:
    ws = tmp_path / "ws_café_日本語"
    ws.mkdir(parents=True, exist_ok=True)
    _write_md(
        ws / _UNICODE_FILENAME,
        [
            f'source_id: "{_UNICODE_SOURCE_ID}"',
            f'title: "{_UNICODE_TITLE}"',
            'original_content_type: "text/markdown"',
        ],
        "Hello Unicode world body content.",
    )
    context["ws"] = ws


@given("an empty library workspace directory")
def given_empty_workspace(tmp_path: Path, context: dict[str, Any]) -> None:
    ws = tmp_path / "empty_ws"
    ws.mkdir(parents=True, exist_ok=True)
    context["ws"] = ws


@given("a workspace at a Unicode path with a corrupt sync_ledger.json file")
def given_unicode_corrupt_ledger_workspace(tmp_path: Path, context: dict[str, Any]) -> None:
    ws = tmp_path / "ws_café_日本語"
    ws.mkdir(parents=True, exist_ok=True)
    state_dir = tmp_path / "state_café_日本語"
    state_dir.mkdir(parents=True, exist_ok=True)
    (state_dir / "sync_ledger.json").write_text("{corrupt json", encoding="utf-8")
    context["ws"] = ws
    context["state_dir"] = state_dir


@given("a SourceLibraryService and workspace with an indexed markdown source")
def given_indexed_single_source(tmp_path: Path, context: dict[str, Any]) -> None:
    svc = SourceLibraryService()
    ws = tmp_path / "ws"
    doc = ws / "doc.md"
    _write_md(doc, ['source_id: "s1"', 'title: "AlphaTitle"'], "Body alpha.")
    entries = svc.index_workspace(ws)
    assert len(entries) == 1
    assert entries[0].title == "AlphaTitle"
    context["svc"] = svc
    context["ws"] = ws
    context["doc"] = doc
    context["old_stat"] = doc.stat()
    context["old_hash"] = entries[0].content_hash


@given("a SourceLibraryService and workspace with two indexed markdown sources")
def given_indexed_two_sources(tmp_path: Path, context: dict[str, Any]) -> None:
    svc = SourceLibraryService()
    ws = tmp_path / "ws"
    keep = ws / "keep.md"
    drop = ws / "drop.md"
    _write_md(keep, ['source_id: "keep"', 'title: "Keep"'], "Keep body.")
    _write_md(drop, ['source_id: "drop"', 'title: "Drop"'], "Drop body.")
    entries = svc.index_workspace(ws)
    assert {e.source_id for e in entries} == {"keep", "drop"}
    context["svc"] = svc
    context["ws"] = ws
    context["drop"] = drop


@given(
    "a SourceLibraryService and workspace with a markdown source containing "
    "corrupt YAML frontmatter"
)
def given_corrupt_yaml_source(tmp_path: Path, context: dict[str, Any]) -> None:
    svc = SourceLibraryService()
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    corrupt = ws / "corrupt_note.md"
    corrupt.write_text(
        "---\ntitle: [unclosed\n  : : bad\n---\n\nOne two three four.\n",
        encoding="utf-8",
    )
    context["svc"] = svc
    context["ws"] = ws


@given(
    "a SourceLibraryService and workspace with a real markdown file and a "
    "symlinked external markdown file"
)
def given_workspace_with_symlink(tmp_path: Path, context: dict[str, Any]) -> None:
    svc = SourceLibraryService()
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)
    ext = tmp_path / "external"
    ext.mkdir(parents=True, exist_ok=True)
    real_doc = ws / "real.md"
    ext_doc = ext / "secret.md"
    _write_md(real_doc, ['source_id: "real"', 'title: "Real"'], "Real content.")
    _write_md(ext_doc, ['source_id: "secret"', 'title: "Secret"'], "External secret content.")
    link_doc = ws / "linked.md"
    link_doc.symlink_to(ext_doc)
    context["svc"] = svc
    context["ws"] = ws


@given(
    "a SourceLibraryService and entries with UTC, positive offset, negative "
    "offset, and naive timestamps"
)
def given_mixed_tz_entries(tmp_path: Path, context: dict[str, Any]) -> None:
    svc = SourceLibraryService()
    ws = tmp_path / "ws"
    ws.mkdir(parents=True, exist_ok=True)

    def _entry(sid: str, orig_ts: str, proc_ts: str) -> SourceLibraryEntry:
        return SourceLibraryEntry(
            source_id=sid,
            title=sid,
            path=ws / f"{sid}.md",
            content_hash=f"hash-{sid}",
            logical_hash=f"logical-{sid}",
            original_timestamp=orig_ts,
            processed_timestamp=proc_ts,
            original_source_location=f"{sid}.md",
            original_content_type="text/markdown",
            author="",
            tags=(),
            linked_notebooks=(),
            word_count=10,
        )

    context["svc"] = svc
    context["entries"] = [
        # 2026-06-01 07:00 UTC (outside start 08:00Z)
        _entry("early_plus2", "2026-06-01T09:00:00+02:00", "2026-06-02T10:00:00"),
        # 2026-06-01 09:00 UTC (inside [08:00Z, 12:00Z])
        _entry("in_utc", "2026-06-01T09:00:00Z", "2026-06-02T11:00:00Z"),
        # 2026-06-01 11:00 UTC (inside [08:00Z, 12:00Z])
        _entry("in_minus5", "2026-06-01T06:00:00-05:00", "2026-06-02T12:00:00"),
        # 2026-06-01 10:00 naive -> treated as UTC (inside [08:00Z, 12:00Z]), proc outside
        _entry("naive_proc_late", "2026-06-01T10:00:00", "2026-06-03T15:00:00"),
        # 2026-06-01 14:00 UTC (outside end 12:00Z)
        _entry("late_utc", "2026-06-01T14:00:00Z", "2026-06-02T11:00:00"),
    ]


@given("a SourceLibraryService and an empty entry list")
def given_empty_entries(context: dict[str, Any]) -> None:
    context["svc"] = SourceLibraryService()
    context["entries"] = []


@given("a NotebookSyncCoordinator with two local source files and matching ledger entries")
def given_coord_two_files(tmp_path: Path, context: dict[str, Any]) -> None:
    coord, ledger_svc, ws = _make_coordinator(tmp_path)
    ok_file = ws / "ok_doc.md"
    fail_file = ws / "fail_doc.md"
    _write_md(ok_file, ['source_id: "ok_doc"', 'title: "OK"'], "OK body.")
    _write_md(fail_file, ['source_id: "fail_doc"', 'title: "Fail"'], "Fail body.")
    _add_ledger_entry(
        ledger_svc,
        source_id="ok_doc",
        title="OK",
        notebook_slug="nb-alpha",
        remote_source_id="r-ok",
    )
    _add_ledger_entry(
        ledger_svc,
        source_id="fail_doc",
        title="Fail",
        notebook_slug="nb-alpha",
        remote_source_id="r-fail",
    )
    context.update(coord=coord, ledger_svc=ledger_svc, ws=ws, ok_file=ok_file, fail_file=fail_file)


@given("a NotebookSyncCoordinator with one local source file and a matching ledger entry")
def given_coord_one_file(tmp_path: Path, context: dict[str, Any]) -> None:
    coord, ledger_svc, ws = _make_coordinator(tmp_path)
    doc = ws / "vac_doc.md"
    _write_md(doc, ['source_id: "vac_doc"', 'title: "Vac"'], "Vac body.")
    _add_ledger_entry(
        ledger_svc,
        source_id="vac_doc",
        title="Vac",
        notebook_slug="nb-alpha",
        remote_source_id="r-vac",
    )
    context.update(coord=coord, ledger_svc=ledger_svc, ws=ws, doc=doc)


@given("a NotebookSyncCoordinator with an existing ledger entry for an unrelated notebook")
def given_coord_with_unrelated_ledger(tmp_path: Path, context: dict[str, Any]) -> None:
    coord, ledger_svc, ws = _make_coordinator(tmp_path)
    _add_ledger_entry(
        ledger_svc,
        source_id="keep-src",
        title="Keep Source",
        notebook_slug="unrelated-nb",
        remote_source_id="r-keep",
    )
    context.update(coord=coord, ledger_svc=ledger_svc, ws=ws)


@given(
    "a NotebookSyncCoordinator with workspace sessions for two notebooks and "
    "an unrelated ledger entry"
)
def given_coord_sessions_and_ledger(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, context: dict[str, Any]
) -> None:
    monkeypatch.chdir(tmp_path)
    coord, ledger_svc, ws = _make_coordinator(tmp_path)
    _add_ledger_entry(
        ledger_svc,
        source_id="unrelated-src",
        title="Unrelated",
        notebook_slug="notebook-beta",
        remote_source_id="r-unrelated",
    )
    doc_a = SourceDocument(id="doc-a", title="Doc A", content="Alpha content words here.")
    doc_a2 = SourceDocument(id="doc-a2", title="Doc A2", content="Second alpha content words.")
    doc_b = SourceDocument(id="doc-b", title="Doc B", content="Beta content words here.")
    state = _FakeWorkspaceState(
        active_notebook="notebook-alpha",
        sessions={
            "notebook-alpha": _FakeSession(extracted_documents=[doc_a, doc_a2]),
            "notebook-beta": _FakeSession(extracted_documents=[doc_b]),
        },
        extracted_documents=[doc_a, doc_a2],
    )
    context.update(coord=coord, ledger_svc=ledger_svc, ws=ws, state=state)


@given("a NotebookSyncCoordinator with identical source_id entries across two distinct notebooks")
def given_coord_slug_collision(tmp_path: Path, context: dict[str, Any]) -> None:
    coord, ledger_svc, ws = _make_coordinator(tmp_path)
    _add_ledger_entry(
        ledger_svc,
        source_id="shared-doc",
        title="Shared Title",
        notebook_slug="nb-one",
        remote_source_id="r-one-shared",
    )
    _add_ledger_entry(
        ledger_svc,
        source_id="shared-doc",
        title="Shared Title",
        notebook_slug="nb-two",
        remote_source_id="r-two-shared",
    )
    ledger = ledger_svc.load_ledger()
    ledger.bundles["notebooklm::nb-one::b1"] = BundleManifest(
        bundle_id="b1",
        generation=1,
        remote_source_id="r-one-shared",
        member_source_ids=["shared-doc"],
        member_content_hashes={"shared-doc": "h1"},
        word_count=10,
    )
    ledger.bundles["notebooklm::nb-two::b1"] = BundleManifest(
        bundle_id="b1",
        generation=1,
        remote_source_id="r-two-shared",
        member_source_ids=["shared-doc"],
        member_content_hashes={"shared-doc": "h1"},
        word_count=10,
    )
    ledger_svc.save_ledger(ledger)
    context.update(coord=coord, ledger_svc=ledger_svc, ws=ws)


# --- When steps ---


@when(
    parsers.parse('I run the CLI "{subcmd}" command in a subprocess with PYTHONIOENCODING=cp1252')
)
def when_run_cli_subcmd_cp1252(subcmd: str, context: dict[str, Any]) -> None:
    ws: Path = context["ws"]
    args = [*subcmd.split(), "--workspace", str(ws)]
    if "state_dir" in context:
        args.extend(["--state-dir", str(context["state_dir"])])
    context["proc"] = _run_cli_cp1252(args)


@when(
    'I run the CLI "library prune" with Unicode notebook and source ID '
    "under PYTHONIOENCODING=cp1252"
)
def when_run_cli_prune_unicode_cp1252(context: dict[str, Any]) -> None:
    ws: Path = context["ws"]
    args = [
        "library",
        "prune",
        "--notebook",
        _UNICODE_NOTEBOOK,
        "--source-id",
        _UNICODE_SOURCE_ID,
        "--workspace",
        str(ws),
        "--target-type",
        "unknown_provider_xyz",
    ]
    context["proc"] = _run_cli_cp1252(args)


@when("I invoke CLI main for library list with strict cp1252 TextIOWrapper stdout and stderr")
def when_invoke_cli_main_strict_wrapper(context: dict[str, Any]) -> None:
    ws: Path = context["ws"]
    out_buf = io.BytesIO()
    err_buf = io.BytesIO()
    out_wrapper = io.TextIOWrapper(out_buf, encoding="cp1252", errors="strict")
    err_wrapper = io.TextIOWrapper(err_buf, encoding="cp1252", errors="strict")
    with redirect_stdout(out_wrapper), redirect_stderr(err_wrapper):
        code = cli_main(["library", "list", "--workspace", str(ws)])
    out_wrapper.flush()
    err_wrapper.flush()
    context["exit_code"] = code
    context["out_text"] = out_buf.getvalue().decode("cp1252")
    context["err_text"] = err_buf.getvalue().decode("cp1252")


@when("the source is rewritten with identical byte length and a newer mtime_ns")
def when_rewrite_same_size_new_mtime(context: dict[str, Any]) -> None:
    doc: Path = context["doc"]
    old_stat: os.stat_result = context["old_stat"]
    _write_md(doc, ['source_id: "s1"', 'title: "OmegaTitle"'], "Body omega.")
    assert doc.stat().st_size == old_stat.st_size
    new_mtime_ns = old_stat.st_mtime_ns + 5_000_000_000
    os.utime(doc, ns=(old_stat.st_atime_ns, new_mtime_ns))
    context["new_entries"] = context["svc"].index_workspace(context["ws"])


@when("one markdown source is deleted from disk and the workspace is re-indexed")
def when_delete_and_reindex(context: dict[str, Any]) -> None:
    drop: Path = context["drop"]
    drop.unlink()
    context["new_entries"] = context["svc"].index_workspace(context["ws"])


@when("the workspace is indexed")
def when_index_workspace(context: dict[str, Any]) -> None:
    context["entries"] = context["svc"].index_workspace(context["ws"])


@when("filtering with timezone-aware original dates and naive processed dates")
def when_filter_mixed_tz(context: dict[str, Any]) -> None:
    svc: SourceLibraryService = context["svc"]
    criteria = SourceFilterCriteria(
        original_start="2026-06-01T08:00:00Z",
        original_end="2026-06-01T12:00:00Z",
        processed_start="2026-06-02T09:00:00",
        processed_end="2026-06-02T23:59:59",
    )
    context["filtered"] = svc.filter_and_sort(context["entries"], criteria)


@when("validating inverted naive, inverted cross-offset, and valid cross-offset date ranges")
def when_validate_date_ranges(context: dict[str, Any]) -> None:
    svc: SourceLibraryService = context["svc"]
    entries: list[SourceLibraryEntry] = context["entries"]

    results: dict[str, str] = {}
    cases = {
        "naive_inverted": SourceFilterCriteria(
            processed_start="2026-06-10", processed_end="2026-06-05"
        ),
        "cross_offset_inverted": SourceFilterCriteria(
            # 10:00 UTC > 09:00 UTC
            original_start="2026-06-01T10:00:00Z",
            original_end="2026-06-01T11:00:00+02:00",
        ),
        "cross_offset_valid": SourceFilterCriteria(
            # 07:00 UTC < 08:00 UTC
            original_start="2026-06-01T12:00:00+05:00",
            original_end="2026-06-01T08:00:00Z",
        ),
    }
    for name, crit in cases.items():
        try:
            svc.filter_and_sort(entries, crit)
            results[name] = "ok"
        except ValidationError:
            results[name] = "validation_error"
    context["range_results"] = results


@when("deleting both files where one raises PermissionError on unlink")
def when_delete_partial_permission_error(context: dict[str, Any]) -> None:
    coord: NotebookSyncCoordinator = context["coord"]
    ok_file: Path = context["ok_file"]
    fail_file: Path = context["fail_file"]
    real_unlink = Path.unlink

    def _patched_unlink(self: Path, missing_ok: bool = False) -> None:  # noqa: FBT001, FBT002
        if self == fail_file:
            msg = f"denied: {self}"
            raise PermissionError(msg)
        real_unlink(self, missing_ok=missing_ok)

    with patch.object(Path, "unlink", _patched_unlink):
        context["result"] = coord.delete_local_sources(
            paths=[ok_file, fail_file],
            workspace_dir=context["ws"],
        )


@when("tombstone_and_vacuum raises OSError during local deletion")
def when_vacuum_raises_oserror(context: dict[str, Any]) -> None:
    coord: NotebookSyncCoordinator = context["coord"]
    doc: Path = context["doc"]
    with patch.object(
        coord.library_service,
        "tombstone_and_vacuum",
        side_effect=OSError("disk full"),
    ):
        context["result"] = coord.delete_local_sources(paths=[doc], workspace_dir=context["ws"])


@when("execute_merge fails during remote upload_document")
def when_merge_fails_remote(context: dict[str, Any]) -> None:
    coord: NotebookSyncCoordinator = context["coord"]
    provider = _FakeTargetProvider(fail_upload=True)
    src_a = SourceDocument(id="m1", title="Merge A", content="Merge alpha content.")
    src_b = SourceDocument(id="m2", title="Merge B", content="Merge beta content.")
    try:
        coord.execute_merge(
            source_notebooks=[("nb-a", [src_a]), ("nb-b", [src_b])],
            target_notebook_name="merged-target",
            target_provider=provider,
            sync_anyway=True,
        )
        context["merge_exc"] = None
    except Exception as exc:  # noqa: BLE001
        context["merge_exc"] = exc


@when(
    "compacting a third notebook with no session docs and failing compaction on the first notebook"
)
def when_compaction_isolated_and_fails(context: dict[str, Any]) -> None:
    coord: NotebookSyncCoordinator = context["coord"]
    state: _FakeWorkspaceState = context["state"]
    provider = _FakeTargetProvider(fail_upload=True)

    gamma_preview = coord.preview_compaction(
        notebook_name="notebook-gamma",
        workspace_state=state,
    )
    context["gamma_preview"] = gamma_preview

    try:
        coord.execute_compaction(
            notebook_name="notebook-alpha",
            target_provider=provider,
            workspace_state=state,
            sync_anyway=True,
        )
        context["alpha_exc"] = None
    except Exception as exc:  # noqa: BLE001
        context["alpha_exc"] = exc


@when("remove_sources_from_notebook removes that source from only the first notebook")
def when_remove_from_first_notebook(context: dict[str, Any]) -> None:
    coord: NotebookSyncCoordinator = context["coord"]
    provider = _FakeTargetProvider()
    context["provider"] = provider
    context["removal"] = coord.remove_sources_from_notebook(
        notebook_slug="nb-one",
        source_ids=["shared-doc"],
        workspace_dir=context["ws"],
        target_provider=provider,
        target_type="notebooklm",
    )


# --- Then steps ---


@then(parsers.parse("the subprocess exits with code {expected:d}"))
def then_subprocess_exit_code(expected: int, context: dict[str, Any]) -> None:
    proc: subprocess.CompletedProcess[bytes] = context["proc"]
    assert proc.returncode == expected, (
        f"Expected exit code {expected}, got {proc.returncode}.\n"
        f"stdout={proc.stdout!r}\nstderr={proc.stderr!r}"
    )


@then("stdout and stderr contain no UnicodeEncodeError and are strictly ASCII-safe")
def then_streams_ascii_safe(context: dict[str, Any]) -> None:
    proc: subprocess.CompletedProcess[bytes] = context["proc"]
    stdout_text = proc.stdout.decode("cp1252")
    stderr_text = proc.stderr.decode("cp1252")
    assert "UnicodeEncodeError" not in stdout_text
    assert "UnicodeEncodeError" not in stderr_text
    stdout_text.encode("ascii")
    stderr_text.encode("ascii")


@then("the JSON output preserves the exact Unicode title")
def then_json_preserves_unicode(context: dict[str, Any]) -> None:
    proc: subprocess.CompletedProcess[bytes] = context["proc"]
    payload = json.loads(proc.stdout.decode("ascii"))
    assert len(payload) == 1
    assert payload[0]["title"] == _UNICODE_TITLE


@then("stderr mentions sync ledger")
def then_stderr_mentions_sync_ledger(context: dict[str, Any]) -> None:
    proc: subprocess.CompletedProcess[bytes] = context["proc"]
    stderr_text = proc.stderr.decode("cp1252").lower()
    assert "sync ledger" in stderr_text


@then(parsers.parse("the in-process CLI exit code is {expected:d}"))
def then_in_process_exit_code(expected: int, context: dict[str, Any]) -> None:
    assert context["exit_code"] == expected


@then("the strict cp1252 streams decode to strictly ASCII-safe output")
def then_strict_wrapper_ascii_safe(context: dict[str, Any]) -> None:
    out_text: str = context["out_text"]
    err_text: str = context["err_text"]
    assert "UnicodeEncodeError" not in out_text
    assert "UnicodeEncodeError" not in err_text
    out_text.encode("ascii")
    err_text.encode("ascii")


@then("re-indexing returns the updated title and a different content hash")
def then_cache_invalidated(context: dict[str, Any]) -> None:
    entries: list[SourceLibraryEntry] = context["new_entries"]
    assert len(entries) == 1
    assert entries[0].title == "OmegaTitle"
    assert entries[0].content_hash != context["old_hash"]


@then("the deleted source is absent from both results and internal cache")
def then_deleted_evicted(context: dict[str, Any]) -> None:
    entries: list[SourceLibraryEntry] = context["new_entries"]
    svc: SourceLibraryService = context["svc"]
    drop: Path = context["drop"]
    assert [e.source_id for e in entries] == ["keep"]
    assert str(drop.resolve()) not in svc._index_cache  # noqa: SLF001


@then("the source entry falls back to its filename stem and accurate body word count")
def then_corrupt_yaml_fallback(context: dict[str, Any]) -> None:
    entries: list[SourceLibraryEntry] = context["entries"]
    assert len(entries) == 1
    assert entries[0].source_id == "corrupt_note"
    assert entries[0].title == "corrupt_note"
    assert entries[0].word_count == 4


@then("only the real markdown file is indexed and the symlink is skipped")
def then_symlink_skipped(context: dict[str, Any]) -> None:
    entries: list[SourceLibraryEntry] = context["entries"]
    assert [e.source_id for e in entries] == ["real"]


@then("only matching chronological entries are returned without TypeError")
def then_mixed_tz_matched(context: dict[str, Any]) -> None:
    filtered: list[SourceLibraryEntry] = context["filtered"]
    assert {e.source_id for e in filtered} == {"in_utc", "in_minus5"}


@then(
    "truly inverted ranges raise ValidationError and chronologically valid "
    "cross-offset ranges succeed"
)
def then_date_range_validation(context: dict[str, Any]) -> None:
    results: dict[str, str] = context["range_results"]
    assert results["naive_inverted"] == "validation_error"
    assert results["cross_offset_inverted"] == "validation_error"
    assert results["cross_offset_valid"] == "ok"


@then(
    "the succeeded file is deleted and marked locally_deleted while the "
    "failed file is recorded in failed_paths"
)
def then_partial_delete_result(context: dict[str, Any]) -> None:
    res = context["result"]
    ok_file: Path = context["ok_file"]
    fail_file: Path = context["fail_file"]
    ledger = context["ledger_svc"].load_ledger()
    assert res.deleted_paths == [ok_file]
    assert fail_file in res.failed_paths
    assert "denied" in res.failed_paths[fail_file]
    assert not ok_file.exists()
    assert fail_file.exists()
    assert ledger.entries["notebooklm::nb-alpha::ok_doc::0"].locally_deleted is True
    assert ledger.entries["notebooklm::nb-alpha::fail_doc::0"].locally_deleted is False


@then("the deleted file path is captured in failed_paths and tombstoned_blobs is empty")
def then_vacuum_oserror_captured(context: dict[str, Any]) -> None:
    res = context["result"]
    doc: Path = context["doc"]
    assert doc in res.failed_paths
    assert "disk full" in res.failed_paths[doc]
    assert res.tombstoned_blobs == []


@then("the remote failure propagates and the unrelated notebook ledger entry remains intact")
def then_merge_failure_isolated(context: dict[str, Any]) -> None:
    assert context["merge_exc"] is not None
    ledger = context["ledger_svc"].load_ledger()
    assert "notebooklm::unrelated-nb::keep-src::0" in ledger.entries


@then(
    "the third notebook receives zero leaked documents and the unrelated "
    "ledger entry remains intact"
)
def then_compaction_isolated(context: dict[str, Any]) -> None:
    assert context["gamma_preview"].original_source_count == 0
    assert context["alpha_exc"] is not None
    ledger = context["ledger_svc"].load_ledger()
    assert "notebooklm::notebook-beta::unrelated-src::0" in ledger.entries


@then(
    "only the first notebook entry and remote source are removed while the "
    "second notebook remains intact"
)
def then_slug_collision_isolated(context: dict[str, Any]) -> None:
    provider: _FakeTargetProvider = context["provider"]
    removal = context["removal"]
    ledger = context["ledger_svc"].load_ledger()
    assert removal.deleted_remote_ids == ["r-one-shared"]
    assert provider.deleted_calls == [("nb-nb-one", "r-one-shared")]
    assert "notebooklm::nb-one::shared-doc::0" not in ledger.entries
    assert "notebooklm::nb-two::shared-doc::0" in ledger.entries
    assert ledger.entries["notebooklm::nb-two::shared-doc::0"].remote_source_id == "r-two-shared"

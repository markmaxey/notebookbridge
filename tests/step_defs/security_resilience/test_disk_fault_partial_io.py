"""BDD step definitions for disk fault, partial I/O, and corruption resilience."""

import errno
import os
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.adapters.cloud_storage import CloudDriveBrowserService
from notebookbridge.adapters.cloud_sync import AccountProfile, CloudSyncGateway
from notebookbridge.domain.exceptions import DocumentCorruptedError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.domain.state import IngestionState, StateRepository
from notebookbridge.extractors.media import MediaTranscriptExtractor
from notebookbridge.extractors.parsers import (
    DocxParser,
    HTMLParserStrategy,
    PDFParser,
    PptxParser,
    TextParser,
    XlsxParser,
)
from notebookbridge.services.checkpoint import CheckpointService
from notebookbridge.services.payload_cache import PayloadCache

scenarios("../../features/security_resilience/disk_fault_partial_io.feature")


def _no_tmp_files(directory: Path) -> bool:
    return not any(".tmp." in p.name for p in directory.rglob("*"))


@pytest.fixture
def ctx() -> dict[str, Any]:
    return {}


@given("a PayloadCache with an existing valid JSON entry on disk")
def given_cache_with_json(tmp_path: Path, ctx: dict[str, Any]) -> None:
    cache = PayloadCache(cache_dir=tmp_path / "cache")
    digest = cache.set("doc-a", {"ok": True}, doc_id="a")
    ctx["cache"] = cache
    ctx["digest"] = digest
    ctx["json_path"] = cache.cache_dir / f"{digest}.json"
    ctx["original_text"] = ctx["json_path"].read_text(encoding="utf-8")


@when("saving a new payload fails with ENOSPC during fsync")
def when_cache_fsync_enospc(monkeypatch: pytest.MonkeyPatch, ctx: dict[str, Any]) -> None:
    def _fail_fsync(_fd: int) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(os, "fsync", _fail_fsync)
    with pytest.raises(OSError, match="No space left on device") as exc_info:
        ctx["cache"].set("doc-a", {"ok": False}, doc_id="a")
    ctx["error"] = exc_info.value


@then("the PayloadCache write raises an OSError with ENOSPC")
def then_cache_enospc(ctx: dict[str, Any]) -> None:
    assert ctx["error"].errno == errno.ENOSPC


@then("the prior valid JSON cache file remains intact")
def then_prior_json_intact(ctx: dict[str, Any]) -> None:
    assert ctx["json_path"].read_text(encoding="utf-8") == ctx["original_text"]
    assert ctx["cache"]._index[ctx["digest"]] == {"ok": True}  # noqa: SLF001


@then("no orphan temp files remain in the cache directory")
def then_no_cache_tmp(ctx: dict[str, Any]) -> None:
    assert _no_tmp_files(ctx["cache"].cache_dir)


@given("a PayloadCache with an existing valid binary entry on disk")
def given_cache_with_bin(tmp_path: Path, ctx: dict[str, Any]) -> None:
    cache = PayloadCache(cache_dir=tmp_path / "cache_bin")
    digest = cache.set("bin-a", b"original-bytes")
    ctx["cache"] = cache
    ctx["digest"] = digest
    ctx["bin_path"] = cache.cache_dir / f"{digest}.bin"


@when("saving a replacement binary payload fails during os.replace")
def when_cache_replace_fails(monkeypatch: pytest.MonkeyPatch, ctx: dict[str, Any]) -> None:
    def _fail_replace(_self: Path, _dst: Any) -> Path:
        raise OSError(errno.EIO, "Simulated replace failure")

    monkeypatch.setattr(Path, "replace", _fail_replace)
    with pytest.raises(OSError, match="Simulated replace failure") as exc_info:
        ctx["cache"].set("bin-a", b"new-truncated-bytes")
    ctx["error"] = exc_info.value


@then("the PayloadCache write raises an OSError")
def then_cache_oserror(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], OSError)


@then("the prior valid binary cache file remains intact")
def then_prior_bin_intact(ctx: dict[str, Any]) -> None:
    assert ctx["bin_path"].read_bytes() == b"original-bytes"
    assert ctx["cache"]._index[ctx["digest"]] == b"original-bytes"  # noqa: SLF001


@given("a PayloadCache containing binary garbage in a digest JSON file")
def given_cache_binary_garbage(tmp_path: Path, ctx: dict[str, Any]) -> None:
    cache = PayloadCache(cache_dir=tmp_path / "cache_garbage")
    digest = cache.compute_digest("garbage-content")
    (cache.cache_dir / f"{digest}.json").write_bytes(b"\xff\xfe\x00\x80\x81")
    ctx["cache"] = cache
    ctx["content"] = "garbage-content"


@when("looking up that digest in the PayloadCache")
def when_cache_lookup(ctx: dict[str, Any]) -> None:
    ctx["lookup"] = ctx["cache"].get(ctx["content"])


@then("the lookup returns a cache miss without raising UnicodeDecodeError")
def then_cache_miss_no_unicode(ctx: dict[str, Any]) -> None:
    assert ctx["lookup"].hit is False
    assert ctx["lookup"].cached_result is None


@given("a PayloadCache containing truncated JSON in a digest JSON file")
def given_cache_torn_json(tmp_path: Path, ctx: dict[str, Any]) -> None:
    cache = PayloadCache(cache_dir=tmp_path / "cache_torn")
    digest = cache.compute_digest("torn-content")
    (cache.cache_dir / f"{digest}.json").write_text('{"digest": "abc", "pay', encoding="utf-8")
    ctx["cache"] = cache
    ctx["content"] = "torn-content"


@then("the lookup returns a cache miss without raising")
def then_cache_miss(ctx: dict[str, Any]) -> None:
    assert ctx["lookup"].hit is False


@given("a CloudSyncGateway with an existing valid synced file in the target directory")
def given_cloud_sync_existing(tmp_path: Path, ctx: dict[str, Any]) -> None:
    archive_dir = tmp_path / "archive"
    target_dir = tmp_path / "cloud_target"
    archive_dir.mkdir()
    target_dir.mkdir()
    (archive_dir / "note.txt").write_text("updated-content", encoding="utf-8")
    (target_dir / "note.txt").write_text("prior-valid-content", encoding="utf-8")

    gateway = CloudSyncGateway()
    gateway.register_profile(
        AccountProfile(
            account_id="acct1",
            display_name="Test",
            archive_dir=archive_dir,
            cloud_target_dir=target_dir,
            sync_enabled=True,
        )
    )
    ctx["gateway"] = gateway
    ctx["target_dir"] = target_dir


@when("syncing an updated archive file fails with ENOSPC during fsync")
def when_cloud_sync_enospc(monkeypatch: pytest.MonkeyPatch, ctx: dict[str, Any]) -> None:
    def _fail_fsync(_fd: int) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(os, "fsync", _fail_fsync)
    with pytest.raises(OSError, match="No space left on device") as exc_info:
        ctx["gateway"].sync_archive_to_cloud("acct1")
    ctx["error"] = exc_info.value


@then("the cloud sync raises an OSError with ENOSPC")
def then_cloud_sync_enospc(ctx: dict[str, Any]) -> None:
    assert ctx["error"].errno == errno.ENOSPC


@then("the prior synced file remains intact")
def then_prior_synced_intact(ctx: dict[str, Any]) -> None:
    assert (ctx["target_dir"] / "note.txt").read_text(encoding="utf-8") == "prior-valid-content"


@then("no orphan temp files remain in the cloud target directory")
def then_no_cloud_tmp(ctx: dict[str, Any]) -> None:
    assert _no_tmp_files(ctx["target_dir"])


@when("syncing an updated archive file fails during os.replace")
def when_cloud_sync_replace_fails(monkeypatch: pytest.MonkeyPatch, ctx: dict[str, Any]) -> None:
    def _fail_replace(_self: Path, _dst: Any) -> Path:
        raise OSError(errno.EIO, "Replace failed")

    monkeypatch.setattr(Path, "replace", _fail_replace)
    with pytest.raises(OSError, match="Replace failed") as exc_info:
        ctx["gateway"].sync_archive_to_cloud("acct1")
    ctx["error"] = exc_info.value


@then("the cloud sync raises an OSError")
def then_cloud_sync_oserror(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], OSError)


@given("a target download file containing valid prior data")
def given_download_target(tmp_path: Path, ctx: dict[str, Any]) -> None:
    download_dir = tmp_path / "downloads"
    download_dir.mkdir()
    target_file = download_dir / "item.txt"
    target_file.write_bytes(b"prior-download")
    ctx["download_dir"] = download_dir
    ctx["target_file"] = target_file


@when("CloudDriveBrowserService writes updated bytes and os.replace fails")
def when_browser_write_replace_fails(monkeypatch: pytest.MonkeyPatch, ctx: dict[str, Any]) -> None:
    def _fail_replace(_self: Path, _dst: Any) -> Path:
        raise OSError(errno.EIO, "Replace failed")

    monkeypatch.setattr(Path, "replace", _fail_replace)
    with pytest.raises(OSError, match="Replace failed") as exc_info:
        CloudDriveBrowserService._write_and_decode_bytes(ctx["target_file"], b"new-data")  # noqa: SLF001
    ctx["error"] = exc_info.value


@then("the download write raises an OSError")
def then_download_oserror(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], OSError)


@then("the prior download file remains intact")
def then_prior_download_intact(ctx: dict[str, Any]) -> None:
    assert ctx["target_file"].read_bytes() == b"prior-download"


@then("no orphan temp files remain in the download directory")
def then_no_download_tmp(ctx: dict[str, Any]) -> None:
    assert _no_tmp_files(ctx["download_dir"])


@given("a local cloud sync directory with one readable file and one unreadable entry")
def given_local_sync_with_unreadable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ctx: dict[str, Any]
) -> None:
    sync_dir = tmp_path / "gdrive"
    sync_dir.mkdir()
    good = sync_dir / "good.txt"
    good.write_text("hello", encoding="utf-8")
    bad = sync_dir / "bad_entry"
    bad.write_text("locked", encoding="utf-8")

    orig_is_dir = Path.is_dir

    def _patched_is_dir(self: Path) -> bool:
        if self.name == "bad_entry":
            raise PermissionError(errno.EACCES, "Permission denied")
        return orig_is_dir(self)

    monkeypatch.setattr(Path, "is_dir", _patched_is_dir)
    ctx["sync_dir"] = sync_dir


@when("CloudDriveBrowserService lists the local folder")
def when_list_local_folder(ctx: dict[str, Any]) -> None:
    service = CloudDriveBrowserService()
    ctx["page"] = service._list_local_folder(ctx["sync_dir"], "root")  # noqa: SLF001


@then("the listing succeeds and includes the readable file")
def then_listing_has_good(ctx: dict[str, Any]) -> None:
    names = [item.name for item in ctx["page"].items]
    assert "good.txt" in names


class _FlakyStateRepo(StateRepository):
    def __init__(self) -> None:
        self.saved_keys: list[str] = []
        self._calls = 0

    def load(self) -> IngestionState:
        return IngestionState()

    def save(self, state: IngestionState) -> None:
        self._calls += 1
        if self._calls == 1:
            raise OSError(errno.ENOSPC, "No space left on device")
        self.saved_keys = list(state.entries.keys())


@given("a CheckpointService processing two documents where the first save fails with ENOSPC")
def given_checkpoint_flaky(ctx: dict[str, Any]) -> None:
    repo = _FlakyStateRepo()
    ctx["repo"] = repo
    ctx["service"] = CheckpointService(repo=repo)
    ctx["docs"] = [
        SourceDocument(id="doc-1", title="One", content="first", content_hash="h1"),
        SourceDocument(id="doc-2", title="Two", content="second", content_hash="h2"),
    ]


@when("process_batch runs with stop_on_error set to false")
def when_process_batch_continue(ctx: dict[str, Any]) -> None:
    ctx["result"] = ctx["service"].process_batch(
        ctx["docs"],
        lambda doc: f"nlm-{doc.id}",
        stop_on_error=False,
    )


@then("only the second document is persisted in the repository")
def then_only_second_saved(ctx: dict[str, Any]) -> None:
    assert ctx["repo"].saved_keys == ["doc-2"]


@then("the batch reports one success and one error")
def then_one_success_one_error(ctx: dict[str, Any]) -> None:
    assert ctx["result"]["success_count"] == 1
    assert ctx["result"]["error_count"] == 1


@given("an AtomicJsonStateRepository with an existing valid state file")
def given_atomic_repo(tmp_path: Path, ctx: dict[str, Any]) -> None:
    state_file = tmp_path / "state.json"
    repo = AtomicJsonStateRepository(state_file)
    state = IngestionState()
    state.register_source(source_id="src-1", content_hash="abc", notebooklm_id="nlm-1")
    repo.save(state)
    ctx["repo"] = repo
    ctx["state_file"] = state_file


@when("saving updated state fails during os.fsync")
def when_atomic_fsync_fails(monkeypatch: pytest.MonkeyPatch, ctx: dict[str, Any]) -> None:
    def _fail_fsync(_fd: int) -> None:
        raise OSError(errno.EIO, "fsync failed")

    monkeypatch.setattr(os, "fsync", _fail_fsync)
    state = ctx["repo"].load()
    state.register_source(source_id="src-2", content_hash="def", notebooklm_id="nlm-2")
    with pytest.raises(OSError, match="fsync failed") as exc_info:
        ctx["repo"].save(state)
    ctx["error"] = exc_info.value


@then("the state save raises an OSError")
def then_state_save_error(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["error"], OSError)


@then("the prior state file remains valid and readable")
def then_prior_state_readable(ctx: dict[str, Any]) -> None:
    loaded = ctx["repo"].load()
    assert "src-1" in loaded.entries
    assert "src-2" not in loaded.entries


@then("no orphan temp files remain next to the state file")
def then_no_state_tmp(ctx: dict[str, Any]) -> None:
    assert _no_tmp_files(ctx["state_file"].parent)


@given("zero-byte and truncated PDF, DOCX, PPTX, and XLSX input files")
def given_corrupted_office_files(tmp_path: Path, ctx: dict[str, Any]) -> None:
    cases: list[tuple[Any, Path]] = []
    for parser_cls, ext, truncated in (
        (PDFParser, ".pdf", b"%PDF-1.7\n"),
        (DocxParser, ".docx", b"PK\x03\x04\x14\x00"),
        (PptxParser, ".pptx", b"PK\x03\x04\x14\x00"),
        (XlsxParser, ".xlsx", b"PK\x03\x04\x14\x00"),
    ):
        zero_file = tmp_path / f"zero{ext}"
        zero_file.write_bytes(b"")
        trunc_file = tmp_path / f"trunc{ext}"
        trunc_file.write_bytes(truncated)
        cases.append((parser_cls(), zero_file))
        cases.append((parser_cls(), trunc_file))
    ctx["parser_cases"] = cases


@when("each corresponding parser parses its corrupted file")
def when_parse_corrupted_files(ctx: dict[str, Any]) -> None:
    errors: list[Exception] = []
    for parser, path in ctx["parser_cases"]:
        try:
            parser.parse(path)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
    ctx["parser_errors"] = errors


@then("every parser raises DocumentCorruptedError")
def then_all_doc_corrupted(ctx: dict[str, Any]) -> None:
    assert len(ctx["parser_errors"]) == len(ctx["parser_cases"])
    assert all(isinstance(err, DocumentCorruptedError) for err in ctx["parser_errors"])


@given("a document path whose read fails with PermissionError")
def given_unreadable_doc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ctx: dict[str, Any]
) -> None:
    path = tmp_path / "secret.txt"
    path.write_text("hidden", encoding="utf-8")

    def _deny(_self: Path) -> bytes:
        raise PermissionError(errno.EACCES, "Permission denied")

    monkeypatch.setattr(Path, "read_bytes", _deny)
    ctx["unreadable_path"] = path


@when("TextParser and HTMLParserStrategy attempt to parse the path")
def when_parse_unreadable(ctx: dict[str, Any]) -> None:
    errors: list[Exception] = []
    for parser in (TextParser(), HTMLParserStrategy()):
        try:
            parser.parse(ctx["unreadable_path"])
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)
    ctx["unreadable_errors"] = errors


@then("both parsers raise DocumentCorruptedError wrapping PermissionError")
def then_both_wrap_permission_error(ctx: dict[str, Any]) -> None:
    assert len(ctx["unreadable_errors"]) == 2
    for err in ctx["unreadable_errors"]:
        assert isinstance(err, DocumentCorruptedError)
        assert isinstance(err.__cause__, PermissionError)


@given("truncated timedtext XML, podcast RSS XML, and podcast JSON transcript payloads")
def given_truncated_media_payloads(ctx: dict[str, Any]) -> None:
    ctx["extractor"] = MediaTranscriptExtractor()
    ctx["xml"] = "<transcript><text start='0.0'>partial"
    ctx["rss"] = "<rss><channel><item><title>broken"
    ctx["json"] = '{"segments": [{"body": "cut off'


@when("MediaTranscriptExtractor parses each truncated payload")
def when_parse_truncated_media(ctx: dict[str, Any]) -> None:
    ext = ctx["extractor"]
    ctx["xml_out"] = ext._parse_timedtext_xml(ctx["xml"])  # noqa: SLF001
    ctx["rss_out"] = ext.extract_podcast_rss_transcript(ctx["rss"])
    ctx["json_out"] = ext._parse_podcast_json_transcript(ctx["json"])  # noqa: SLF001


@then("empty results are returned without raising unhandled exceptions")
def then_media_empty_results(ctx: dict[str, Any]) -> None:
    assert ctx["xml_out"] == ""
    assert ctx["rss_out"] == []
    assert ctx["json_out"] == ""


@given("a PayloadCache and CloudSyncGateway whose target write raises EACCES")
def given_readonly_targets(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, ctx: dict[str, Any]
) -> None:
    cache = PayloadCache(cache_dir=tmp_path / "ro_cache")
    archive_dir = tmp_path / "ro_archive"
    target_dir = tmp_path / "ro_target"
    archive_dir.mkdir()
    target_dir.mkdir()
    (archive_dir / "file.txt").write_text("data", encoding="utf-8")

    gateway = CloudSyncGateway()
    gateway.register_profile(
        AccountProfile(
            account_id="ro",
            display_name="RO",
            archive_dir=archive_dir,
            cloud_target_dir=target_dir,
            sync_enabled=True,
        )
    )

    orig_open = Path.open

    def _deny_write(self: Path, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        if "w" in mode and ".tmp." in self.name:
            raise PermissionError(errno.EACCES, "Read-only directory")
        return orig_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(Path, "open", _deny_write)
    ctx["cache"] = cache
    ctx["gateway"] = gateway
    ctx["target_dir"] = target_dir


@when("writing a cache entry and syncing an archive")
def when_write_readonly(ctx: dict[str, Any]) -> None:
    errors: list[Exception] = []
    try:
        ctx["cache"].set("ro-key", {"v": 1})
    except PermissionError as err:
        errors.append(err)
    try:
        ctx["gateway"].sync_archive_to_cloud("ro")
    except PermissionError as err:
        errors.append(err)
    ctx["ro_errors"] = errors


@then("both operations raise PermissionError without leaving orphan temp files")
def then_both_permission_error(ctx: dict[str, Any]) -> None:
    assert len(ctx["ro_errors"]) == 2
    assert all(isinstance(err, PermissionError) for err in ctx["ro_errors"])
    assert _no_tmp_files(ctx["cache"].cache_dir)
    assert _no_tmp_files(ctx["target_dir"])

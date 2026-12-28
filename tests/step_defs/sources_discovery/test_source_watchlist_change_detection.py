from __future__ import annotations

from typing import TYPE_CHECKING, Any

import httpx
import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.domain.exceptions import ValidationError
from notebookbridge.domain.models import SourceDocument
from notebookbridge.domain.state import IngestionState, SourceState
from notebookbridge.domain.watchlist import (
    SourceChangeStatus,
    WatchlistEntry,
    WatchlistSourceKind,
)
from notebookbridge.services.deduplication_service import DeduplicationService
from notebookbridge.services.watchlist_monitor import (
    WatchlistMonitorService,
    WatchlistPollOutcome,
    _collect_local_files,
)
from tests.fixtures.hostile_fs import build_hostile_fs_corpus

if TYPE_CHECKING:
    from pathlib import Path

    from notebookbridge.adapters.tray_scheduler import TrayScheduler

FEATURE_FILE = "../../features/sources_discovery/source_watchlist_change_detection.feature"


@scenario(
    FEATURE_FILE,
    "Registering monitored sources with polling schedule in persistent watchlist",
)
def test_registering_monitored_sources_with_polling_schedule() -> None:
    """Scenario 1: Registering monitored sources with polling schedule in persistent watchlist."""


@scenario(
    FEATURE_FILE,
    "Detecting modified content at an existing URL instead of skipping as duplicate",
)
def test_detecting_modified_content_at_existing_url() -> None:
    """Scenario 2: Detecting modified content at an existing URL instead of skipping."""


@scenario(
    FEATURE_FILE,
    "Skipping unchanged sources via SHA-256 hash and HTTP ETag conditional checks",
)
def test_skipping_unchanged_sources_via_sha256_and_etag() -> None:
    """Scenario 3: Skipping unchanged sources via SHA-256 hash and HTTP ETag conditional checks."""


@scenario(
    FEATURE_FILE,
    "Running continuous TrayScheduler monitoring cycle updates changed sources",
)
def test_running_continuous_tray_scheduler_monitoring_cycle() -> None:
    """Scenario 4: Running continuous TrayScheduler monitoring cycle updates changed sources."""


@scenario(
    FEATURE_FILE,
    "Local watchlist collector ignores hostile filesystem junk and symlink escapes",
)
def test_watchlist_collector_ignores_hostile_fs_junk() -> None:
    """Scenario 5: Local watchlist collector ignores __MACOSX, AppleDouble, and escapes."""


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("an AtomicWatchlistRepository backed by a temporary watchlist file")
def given_atomic_watchlist_repo(context: dict[str, Any], tmp_path: Path) -> None:
    watchlist_file = (tmp_path / "watchlist.json").resolve()
    context["watchlist_file"] = watchlist_file
    context["repo"] = AtomicWatchlistRepository(file_path=watchlist_file)


@when(
    "registering a web URL and a local directory with polling intervals in WatchlistMonitorService"
)
def when_registering_monitored_sources(context: dict[str, Any], tmp_path: Path) -> None:
    repo: AtomicWatchlistRepository = context["repo"]
    local_dir = tmp_path / "monitored_docs"
    local_dir.mkdir(parents=True, exist_ok=True)

    service = WatchlistMonitorService(repository=repo)
    entry1 = service.register_entry(
        target_uri="https://example.com/api-docs",
        title="API Documentation",
        source_kind=WatchlistSourceKind.WEB_PAGE,
        interval_seconds=1800,
        entry_id="web_doc_1",
    )
    entry2 = service.register_entry(
        target_uri=str(local_dir.resolve()),
        title="Local Documentation Folder",
        source_kind=WatchlistSourceKind.LOCAL_DIR,
        interval_seconds=3600,
        entry_id="local_dir_1",
    )
    context["entry1_id"] = entry1.entry_id
    context["entry2_id"] = entry2.entry_id
    context["service"] = service


@then(
    "both watchlist entries should persist across repository reloads "
    "with valid intervals and default enabled state"
)
def then_entries_persist_across_reloads(context: dict[str, Any]) -> None:
    watchlist_file: Path = context["watchlist_file"]
    new_repo = AtomicWatchlistRepository(file_path=watchlist_file)
    entries = new_repo.load_entries()
    assert len(entries) == 2

    entry_map = {e.entry_id: e for e in entries}
    assert "web_doc_1" in entry_map
    assert "local_dir_1" in entry_map

    web_entry = entry_map["web_doc_1"]
    assert web_entry.interval_seconds == 1800
    assert web_entry.enabled is True
    assert web_entry.source_kind == WatchlistSourceKind.WEB_PAGE

    local_entry = entry_map["local_dir_1"]
    assert local_entry.interval_seconds == 3600
    assert local_entry.enabled is True
    assert local_entry.source_kind == WatchlistSourceKind.LOCAL_DIR

    # Invalid URL schemes and empty local paths must fail ValidationError
    service: WatchlistMonitorService = context["service"]
    with pytest.raises(ValidationError, match="scheme"):
        service.register_entry("file:///etc/passwd", "Local File Exploitation")
    with pytest.raises(ValidationError, match="scheme"):
        service.register_entry("ftp://example.com/resource", "FTP Source")
    with pytest.raises(ValidationError):
        service.register_entry("https://", "Missing Host")
    with pytest.raises(ValidationError):
        service.register_entry("", "Empty Dir", source_kind=WatchlistSourceKind.LOCAL_DIR)

    # Disabled entry skipping and remove_entry lifecycle
    managed = service.register_entry(
        target_uri="https://example.com/managed",
        title="Managed Target",
        interval_seconds=3600,
    )
    managed.enabled = False
    new_repo.upsert_entry(managed)
    assert service.remove_entry(managed.entry_id) is True
    with pytest.raises(KeyError):
        service.poll_entry(managed.entry_id)


@given("an IngestionState containing a previously synced source URL with an older content hash")
def given_ingestion_state_with_older_hash(context: dict[str, Any]) -> None:
    service = DeduplicationService()
    old_hash = service.compute_hash("Original Content v1")
    state = IngestionState()
    state.sources["doc_1"] = SourceState(
        source_id="doc_1",
        payload_hash=old_hash,
        url="https://example.com/spec",
        last_updated_at="2026-12-01T00:00:00Z",
    )
    context["state"] = state
    context["service"] = service


@when(
    "DeduplicationService checks a SourceDocument from the same URL with "
    "updated content under allow_url_update=True"
)
def when_dedup_service_checks_modified_doc(context: dict[str, Any]) -> None:
    service: DeduplicationService = context["service"]
    state: IngestionState = context["state"]

    updated_doc = SourceDocument(
        source_id="doc_1_updated",
        title="Updated Spec",
        content="Updated Content v2 with Major Changes",
        url="https://example.com/spec",
    )
    context["updated_doc"] = updated_doc
    context["change_status"] = service.classify_source_change(updated_doc, state)
    context["is_dup_allow_update"] = service.is_duplicate(updated_doc, state, allow_url_update=True)


@then(
    "classify_source_change should return MODIFIED and is_duplicate with "
    "allow_url_update=True should return False"
)
def then_classify_modified_and_not_duplicate(context: dict[str, Any]) -> None:
    assert context["change_status"] == SourceChangeStatus.MODIFIED
    assert context["is_dup_allow_update"] is False


@then(
    "legacy is_duplicate without allow_url_update should preserve backward-compatible True behavior"
)
def then_legacy_is_duplicate_preserves_true(context: dict[str, Any]) -> None:
    service: DeduplicationService = context["service"]
    state: IngestionState = context["state"]
    updated_doc: SourceDocument = context["updated_doc"]

    is_dup_legacy = service.is_duplicate(updated_doc, state)
    assert is_dup_legacy is True


@given("a registered watchlist URL with stored ETag and baseline SHA-256 content hash")
def given_registered_watchlist_url_with_etag_and_hash(
    context: dict[str, Any], tmp_path: Path
) -> None:
    watchlist_file = (tmp_path / "watchlist_etag.json").resolve()
    repo = AtomicWatchlistRepository(file_path=watchlist_file)
    dedup = DeduplicationService()
    baseline_content = "Stable Reference Documentation Content"
    baseline_hash = dedup.compute_hash(baseline_content)

    entry = WatchlistEntry(
        entry_id="wl_etag_doc",
        target_uri="https://example.com/watched-page",
        title="Watched API Page",
        source_kind=WatchlistSourceKind.WEB_PAGE,
        interval_seconds=600,
        etag='"v1-etag-token"',
        last_modified="Mon, 01 Dec 2026 12:00:00 GMT",
        last_content_hash=baseline_hash,
    )
    repo.upsert_entry(entry)
    repo.save_baseline(entry.entry_id, baseline_content)

    context["repo"] = repo
    context["entry"] = entry
    context["baseline_content"] = baseline_content
    context["baseline_hash"] = baseline_hash
    context["etag"] = '"v1-etag-token"'


@when(
    "WatchlistMonitorService polls the URL and receives HTTP 304 Not Modified "
    "or matching payload hash"
)
def when_watchlist_service_polls_unchanged(context: dict[str, Any]) -> None:
    repo: AtomicWatchlistRepository = context["repo"]
    entry: WatchlistEntry = context["entry"]

    def mock_http_304(_url: str, **kwargs: Any) -> httpx.Response:
        headers = kwargs.get("headers", {})
        assert headers.get("If-None-Match") == entry.etag
        assert headers.get("If-Modified-Since") == entry.last_modified
        return httpx.Response(status_code=304, headers={"etag": entry.etag})

    service_304 = WatchlistMonitorService(repository=repo, http_get=mock_http_304)
    outcome_304 = service_304.poll_entry(entry.entry_id)

    def mock_http_200_same_hash(_url: str, **_kwargs: Any) -> httpx.Response:
        return httpx.Response(
            status_code=200,
            text=context["baseline_content"],
            headers={"etag": '"v2-same-content"'},
        )

    service_200 = WatchlistMonitorService(repository=repo, http_get=mock_http_200_same_hash)
    outcome_200 = service_200.poll_entry(entry.entry_id)

    context["outcome_304"] = outcome_304
    context["outcome_200"] = outcome_200


@then("the source should be classified as UNCHANGED and skipped without generating delta uploads")
def then_source_classified_as_unchanged(context: dict[str, Any]) -> None:
    outcome_304: WatchlistPollOutcome = context["outcome_304"]
    outcome_200: WatchlistPollOutcome = context["outcome_200"]

    assert outcome_304.status == SourceChangeStatus.UNCHANGED
    assert outcome_304.current_content is None

    assert outcome_200.status == SourceChangeStatus.UNCHANGED
    assert outcome_200.current_content is None

    # HTTP 404 must return ERROR without clobbering stored baseline or hash
    repo: AtomicWatchlistRepository = context["repo"]
    entry: WatchlistEntry = context["entry"]

    def mock_http_404(_url: str, **_kwargs: Any) -> httpx.Response:
        return httpx.Response(status_code=404)

    err_service = WatchlistMonitorService(repository=repo, http_get=mock_http_404)
    err_outcome = err_service.poll_entry(entry.entry_id)
    assert err_outcome.status == SourceChangeStatus.ERROR
    assert "404" in err_outcome.error_message
    assert repo.load_baseline(entry.entry_id) == "Stable Reference Documentation Content"
    reloaded_entry = repo.get_entry(entry.entry_id)
    assert reloaded_entry is not None
    assert reloaded_entry.last_content_hash == entry.last_content_hash


@given("a WatchlistMonitorService wired to TrayScheduler with a changed monitored source")
def given_service_wired_to_scheduler_with_changed_source(
    context: dict[str, Any], tmp_path: Path
) -> None:
    watchlist_file = (tmp_path / "watchlist_sched.json").resolve()
    repo = AtomicWatchlistRepository(file_path=watchlist_file)
    initial_content = "Old Source Baseline v1"
    initial_hash = DeduplicationService().compute_hash(initial_content)

    entry = WatchlistEntry(
        entry_id="wl_sched_doc",
        target_uri="https://example.com/dynamic-source",
        title="Dynamic Source",
        source_kind=WatchlistSourceKind.WEB_PAGE,
        interval_seconds=60,
        last_content_hash=initial_hash,
    )
    repo.upsert_entry(entry)
    repo.save_baseline(entry.entry_id, initial_content)

    new_content = "New Source Content v2 with Breaking Changes"
    context["new_content"] = new_content
    context["new_hash"] = DeduplicationService().compute_hash(new_content)

    def mock_http_changed(_url: str, **_kwargs: Any) -> httpx.Response:
        return httpx.Response(status_code=200, text=new_content)

    service = WatchlistMonitorService(repository=repo, http_get=mock_http_changed)
    scheduler = service.attach_to_scheduler(interval_seconds=0.1)

    context["repo"] = repo
    context["entry"] = entry
    context["service"] = service
    context["scheduler"] = scheduler


@when("TrayScheduler triggers a monitoring cycle via trigger_now or scheduled tick")
def when_scheduler_triggers_monitoring_cycle(context: dict[str, Any]) -> None:
    scheduler: TrayScheduler = context["scheduler"]
    triggered = scheduler.trigger_now()
    assert triggered is True


@then(
    "WatchlistMonitorService should update the entry baseline hash "
    "and record the change cycle without blocking"
)
def then_service_updates_baseline_and_records_cycle(context: dict[str, Any]) -> None:
    service: WatchlistMonitorService = context["service"]
    repo: AtomicWatchlistRepository = context["repo"]
    entry_id = context["entry"].entry_id
    new_hash = context["new_hash"]
    new_content = context["new_content"]

    result = service.last_cycle_result
    assert result is not None
    assert result.checked_count == 1
    assert len(result.changed_outcomes) == 1
    outcome = result.changed_outcomes[0]
    assert outcome.entry.entry_id == entry_id
    assert outcome.status == SourceChangeStatus.MODIFIED
    assert outcome.current_content == new_content

    updated_entry = repo.get_entry(entry_id)
    assert updated_entry is not None
    assert updated_entry.last_content_hash == new_hash

    # Verify subsequent scheduler tick honors per-entry interval_seconds (force=False)
    scheduler: TrayScheduler = context["scheduler"]
    assert scheduler.trigger_now() is True
    assert service.last_cycle_result is not None
    assert service.last_cycle_result.checked_count == 0

    stored_baseline = repo.load_baseline(entry_id)
    assert stored_baseline == new_content

    # Also verify MEDIA_CHANNEL scheme validation rejects file:// URIs
    with pytest.raises(ValidationError):
        service.register_entry(
            target_uri="file:///tmp/channel",
            title="Invalid Channel",
            source_kind=WatchlistSourceKind.MEDIA_CHANNEL,
        )

    # Also verify local directory lifecycle (NEW -> UNCHANGED -> MODIFIED) and empty-dir ERROR
    docs_dir = repo.file_path.parent / "local_docs_cycle"
    docs_dir.mkdir(parents=True, exist_ok=True)
    doc_file = docs_dir / "chapter1.txt"
    doc_file.write_text("Chapter 1 text", encoding="utf-8")
    local_entry = service.register_entry(
        target_uri=str(docs_dir.resolve()),
        title="Local Docs",
        source_kind=WatchlistSourceKind.LOCAL_DIR,
    )
    assert service.poll_entry(local_entry.entry_id).status == SourceChangeStatus.NEW
    assert service.poll_entry(local_entry.entry_id).status == SourceChangeStatus.UNCHANGED
    doc_file.write_text("Chapter 1 modified text", encoding="utf-8")
    mod_outcome = service.poll_entry(local_entry.entry_id)
    assert mod_outcome.status == SourceChangeStatus.MODIFIED
    assert mod_outcome.baseline_content == "Chapter 1 text"

    empty_dir = repo.file_path.parent / "empty_docs_dir"
    empty_dir.mkdir(parents=True, exist_ok=True)
    empty_entry = service.register_entry(
        target_uri=str(empty_dir.resolve()),
        title="Empty Docs",
        source_kind=WatchlistSourceKind.LOCAL_DIR,
    )
    repo.save_baseline(empty_entry.entry_id, "Existing Baseline Snapshot")
    empty_outcome = service.poll_entry(empty_entry.entry_id)
    assert empty_outcome.status == SourceChangeStatus.ERROR
    assert "empty" in empty_outcome.error_message.lower()
    assert repo.load_baseline(empty_entry.entry_id) == "Existing Baseline Snapshot"


@given("a hostile filesystem corpus directory for watchlist monitoring")
def given_hostile_fs_for_watchlist(context: dict[str, Any], tmp_path: Path) -> None:
    corpus = build_hostile_fs_corpus(
        tmp_path / "watchlist_hostile",
        outside_dir=tmp_path / "watchlist_outside",
    )
    context["corpus"] = corpus


@when("watchlist local file collection scans the hostile filesystem corpus")
def when_watchlist_collects_hostile_fs(context: dict[str, Any]) -> None:
    corpus = context["corpus"]
    context["collected_files"] = _collect_local_files(corpus.root)


@then(
    "__MACOSX, AppleDouble files, and external symlink targets are excluded "
    "while valid control files remain"
)
def then_watchlist_excludes_hostile_junk(context: dict[str, Any]) -> None:
    corpus = context["corpus"]
    collected: list[Path] = context["collected_files"]
    assert all("__MACOSX" not in p.parts for p in collected)
    assert all(not p.name.startswith("._") for p in collected)
    if corpus.symlink_path is not None:
        assert corpus.symlink_path not in collected
    if corpus.broken_symlink_path is not None:
        assert corpus.broken_symlink_path not in collected
    collected_names = {p.name for p in collected}
    assert "notes.md" in collected_names
    assert "guide.md" in collected_names
    assert corpus.unicode_file.name in collected_names

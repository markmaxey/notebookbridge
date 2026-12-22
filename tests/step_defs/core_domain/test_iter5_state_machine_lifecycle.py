"""Step definitions for Iteration 5 multi-step state machine and lifecycle tests."""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

import httpx
import pytest
from pytest_bdd import given, scenario, then, when

import notebookbridge.services.auth_sessions as auth_mod
from notebookbridge.adapters.watchlist_store import AtomicWatchlistRepository
from notebookbridge.domain.exceptions import StateError
from notebookbridge.domain.watchlist import SourceChangeStatus
from notebookbridge.gui.bookmark_wizard import (
    VisualSetupWizard,
    VisualStep,
    deselect_all_bookmarks,
    get_selected_bookmarks,
    load_bookmark_checklist,
    select_all_bookmarks,
    toggle_bookmark,
    toggle_folder,
)
from notebookbridge.services.auth_sessions import AuthSessionManager, ProviderKind
from notebookbridge.services.sync_ledger import (
    BundleManifest,
    SyncLedgerEntry,
    SyncLedgerService,
    make_bundle_key,
    make_entry_key,
)
from notebookbridge.services.watchlist_monitor import WatchlistMonitorService

FEATURE = "../../features/core_domain/iter5_state_machine_lifecycle.feature"


@scenario(
    FEATURE,
    "Watchlist entry add pause resume update remove re-add and poll clears stale baseline",
)
def test_watchlist_full_lifecycle() -> None:
    pass


@scenario(
    FEATURE,
    "Watchlist summarize_and_notify does not resurrect a removed entry",
)
def test_watchlist_no_resurrect() -> None:
    pass


@scenario(
    FEATURE,
    "Watchlist store deduplicates identical URIs and rejects corrupt JSON",
)
def test_watchlist_dedup_and_corrupt() -> None:
    pass


@scenario(
    FEATURE,
    "Sync ledger commit pending delete replace clear double-clear and re-record lifecycle",
)
def test_sync_ledger_full_lifecycle() -> None:
    pass


@scenario(
    FEATURE,
    "Sync ledger rejects non-UTF-8 bytes with StateError and skips malformed entry values",
)
def test_sync_ledger_corrupt_and_partial() -> None:
    pass


@scenario(
    FEATURE,
    "Sync ledger mark_pending_delete for unknown bundle leaves existing bundles intact",
)
def test_sync_ledger_unknown_bundle() -> None:
    pass


@scenario(
    FEATURE,
    "Bookmark wizard full forward back modify selection complete and double-submit lifecycle",
)
def test_bookmark_wizard_full_lifecycle() -> None:
    pass


@scenario(
    FEATURE,
    "Bookmark wizard direct step jump still validates against synced base step",
)
def test_bookmark_wizard_direct_step_jump() -> None:
    pass


@scenario(
    FEATURE,
    "Auth session authenticate validate revoke revalidate reauth and "
    "clock-advance expiry lifecycle",
)
def test_auth_session_lifecycle_and_expiry() -> None:
    pass


@scenario(
    FEATURE,
    "Auth session cancel_active_auth reports cancelled instead of connected",
)
def test_auth_session_cancel_active_auth() -> None:
    pass


@scenario(
    FEATURE,
    "Auth session concurrent authenticate respects single-flight guard and releases slot",
)
def test_auth_session_concurrent_auth() -> None:
    pass


@pytest.fixture
def ctx(tmp_path: Path) -> dict[str, Any]:
    return {"tmp_path": tmp_path}


# --- Watchlist steps ---


@given("a fresh watchlist repository and monitor service with a controlled HTTP source")
def given_watchlist_setup(ctx: dict[str, Any]) -> None:
    tmp_path: Path = ctx["tmp_path"]
    state: dict[str, Any] = {"status_code": 200, "body": "version 1", "etag": '"v1"'}

    def fake_get(url: str, **_kwargs: Any) -> httpx.Response:
        if state["status_code"] == 304:
            return httpx.Response(
                304,
                headers={"etag": state["etag"]},
                request=httpx.Request("GET", url),
            )
        return httpx.Response(
            state["status_code"],
            text=state["body"],
            headers={"etag": state["etag"]},
            request=httpx.Request("GET", url),
        )

    repo = AtomicWatchlistRepository(tmp_path / "watchlist.json", tmp_path / "snapshots")
    monitor = WatchlistMonitorService(repo, http_get=fake_get, archive_dir=tmp_path / "archive")
    ctx["repo"] = repo
    ctx["monitor"] = monitor
    ctx["http_state"] = state


@when("I run the watchlist add pause resume update remove and re-add lifecycle")
def when_watchlist_full_lifecycle(ctx: dict[str, Any]) -> None:
    repo: AtomicWatchlistRepository = ctx["repo"]
    monitor: WatchlistMonitorService = ctx["monitor"]
    state: dict[str, Any] = ctx["http_state"]
    uri = "https://example.com/lifecycle-doc"

    # 1. Add and initial poll -> NEW
    entry = monitor.register_entry(uri, "Doc v1", interval_seconds=3600)
    out1 = monitor.poll_entry(entry.entry_id)
    assert out1.status == SourceChangeStatus.NEW
    assert out1.baseline_content is None

    # 2. HTTP 304 -> UNCHANGED
    state["status_code"] = 304
    out2 = monitor.poll_entry(entry.entry_id)
    assert out2.status == SourceChangeStatus.UNCHANGED

    # 3. Pause entry -> run_cycle(force=True) skips it
    paused = repo.get_entry(entry.entry_id)
    assert paused is not None
    paused.enabled = False
    repo.upsert_entry(paused)
    cycle_paused = monitor.run_cycle(force=True)
    assert cycle_paused.checked_count == 0

    # 4. Resume and update content -> MODIFIED with v1 baseline
    resumed = repo.get_entry(entry.entry_id)
    assert resumed is not None
    resumed.enabled = True
    repo.upsert_entry(resumed)
    state["status_code"] = 200
    state["body"] = "version 2 updated"
    state["etag"] = '"v2"'
    out3 = monitor.poll_entry(entry.entry_id)
    assert out3.status == SourceChangeStatus.MODIFIED
    assert out3.baseline_content == "version 1"
    assert out3.current_content == "version 2 updated"

    # 5. Reload repository mid-lifecycle
    reloaded_repo = AtomicWatchlistRepository(repo.file_path, repo.snapshots_dir)
    reloaded_entry = reloaded_repo.get_entry(entry.entry_id)
    assert reloaded_entry is not None
    assert reloaded_entry.etag == '"v2"'

    # 6. Remove entry and remove nonexistent
    assert monitor.remove_entry(entry.entry_id) is True
    assert monitor.remove_entry("wl_nonexistent") is False

    # 7. Re-add same URI and poll with v3
    readded = monitor.register_entry(uri, "Doc v3", interval_seconds=3600)
    assert readded.entry_id == entry.entry_id
    state["body"] = "version 3 fresh"
    state["etag"] = '"v3"'
    ctx["readded_outcome"] = monitor.poll_entry(readded.entry_id)


@then("the re-added entry poll should report NEW with no stale baseline content")
def then_readded_no_stale_baseline(ctx: dict[str, Any]) -> None:
    outcome = ctx["readded_outcome"]
    assert outcome.status == SourceChangeStatus.NEW
    assert outcome.baseline_content is None
    assert outcome.current_content == "version 3 fresh"


@when("I poll a watchlist entry remove it and then call summarize_and_notify")
def when_poll_remove_summarize(ctx: dict[str, Any]) -> None:
    monitor: WatchlistMonitorService = ctx["monitor"]
    entry = monitor.register_entry("https://example.com/ephemeral", "Ephemeral")
    outcome = monitor.poll_entry(entry.entry_id)
    assert outcome.status == SourceChangeStatus.NEW
    assert monitor.remove_entry(entry.entry_id) is True
    monitor.summarize_and_notify([outcome])
    ctx["removed_entry_id"] = entry.entry_id


@then("the removed watchlist entry should not be resurrected in the repository")
def then_removed_entry_not_resurrected(ctx: dict[str, Any]) -> None:
    repo: AtomicWatchlistRepository = ctx["repo"]
    reloaded = AtomicWatchlistRepository(repo.file_path, repo.snapshots_dir)
    assert reloaded.get_entry(ctx["removed_entry_id"]) is None
    assert reloaded.load_entries() == []


@when("I register the same URI twice and then corrupt the watchlist file")
def when_watchlist_dedup_and_corrupt(ctx: dict[str, Any]) -> None:
    repo: AtomicWatchlistRepository = ctx["repo"]
    monitor: WatchlistMonitorService = ctx["monitor"]
    uri = "https://example.com/dup"
    e1 = monitor.register_entry(uri, "First Title")
    e2 = monitor.register_entry(uri, "Second Title")
    ctx["dedup_ids"] = (e1.entry_id, e2.entry_id)
    ctx["dedup_count"] = len(monitor.list_entries())
    repo.file_path.write_text("{corrupt json", encoding="utf-8")
    try:
        repo.load_entries()
        ctx["corrupt_error"] = None
    except StateError as exc:
        ctx["corrupt_error"] = exc


@then("the duplicate URI should map to a single entry and corrupt JSON should raise StateError")
def then_watchlist_dedup_and_corrupt(ctx: dict[str, Any]) -> None:
    assert ctx["dedup_ids"][0] == ctx["dedup_ids"][1]
    assert ctx["dedup_count"] == 1
    assert isinstance(ctx["corrupt_error"], StateError)


# --- Sync Ledger steps ---


@given("a fresh sync ledger service on a temporary state directory")
def given_sync_ledger(ctx: dict[str, Any]) -> None:
    state_dir: Path = ctx["tmp_path"] / "ledger_state"
    state_dir.mkdir(parents=True, exist_ok=True)
    ctx["ledger_service"] = SyncLedgerService(state_dir)
    ctx["ledger_dir"] = state_dir


@when("I run the sync ledger commit pending delete replace clear and re-record lifecycle")
def when_sync_ledger_lifecycle(ctx: dict[str, Any]) -> None:
    svc: SyncLedgerService = ctx["ledger_service"]
    state_dir: Path = ctx["ledger_dir"]

    def reload_svc() -> SyncLedgerService:
        return SyncLedgerService(state_dir)

    entry1 = SyncLedgerEntry(
        source_id="docs/alpha.md",
        part_index=0,
        title="Alpha",
        content_hash="hash_v1",
        logical_hash="hash_v1",
        target_type="notebooklm",
        notebook_slug="nb-one",
        bundle_id="b1",
        remote_source_id="rem_b1",
        last_synced_at="2026-01-01T00:00:00+00:00",
    )
    bundle1 = BundleManifest(
        bundle_id="b1",
        generation=1,
        remote_source_id="rem_b1",
        member_source_ids=["docs/alpha.md"],
        member_content_hashes={"docs/alpha.md": "hash_v1"},
        word_count=120,
    )
    svc.commit_export_mapping("nb-one", "notebooklm", [entry1], [bundle1])

    # Reload and verify initial state
    l1 = reload_svc().load_ledger()
    assert len(l1.entries) == 1
    assert len(l1.bundles) == 1
    assert reload_svc().get_linked_notebooks("docs/alpha.md") == ("nb-one",)

    # Mark pending delete with replacement bundle
    bundle2 = BundleManifest(
        bundle_id="b2",
        generation=2,
        remote_source_id="rem_b2",
        member_source_ids=["docs/alpha.md"],
        member_content_hashes={"docs/alpha.md": "hash_v1"},
        word_count=125,
    )
    svc.mark_pending_delete("notebooklm", "nb-one", "b1", replacement_bundle=bundle2)
    l2 = reload_svc().load_ledger()
    b1_key = make_bundle_key("notebooklm", "nb-one", "b1")
    b2_key = make_bundle_key("notebooklm", "nb-one", "b2")
    assert l2.bundles[b1_key].pending_delete is True
    assert l2.bundles[b2_key].pending_delete is False

    # Clear pending delete twice (idempotent)
    svc.clear_pending_delete("notebooklm", "nb-one", "b1")
    svc.clear_pending_delete("notebooklm", "nb-one", "b1")
    l3 = reload_svc().load_ledger()
    assert b1_key not in l3.bundles
    assert b2_key in l3.bundles

    # Re-record same source ID with new hash
    entry1_v2 = SyncLedgerEntry(
        source_id="docs/alpha.md",
        part_index=0,
        title="Alpha v2",
        content_hash="hash_v2",
        logical_hash="hash_v2",
        target_type="notebooklm",
        notebook_slug="nb-one",
        bundle_id="b2",
        remote_source_id="rem_b2",
        last_synced_at="2026-01-02T00:00:00+00:00",
    )
    svc.commit_export_mapping("nb-one", "notebooklm", [entry1_v2], [bundle2])
    ctx["final_ledger"] = reload_svc().load_ledger()
    ctx["final_links"] = reload_svc().get_linked_targets("docs/alpha.md")
    ctx["audit_lines"] = svc.audit_file.read_text(encoding="utf-8").strip().splitlines()


@then("ledger counts linkages and audit records should remain consistent after every reload")
def then_sync_ledger_consistent(ctx: dict[str, Any]) -> None:
    ledger = ctx["final_ledger"]
    assert len(ledger.entries) == 1
    assert len(ledger.bundles) == 1
    e_key = make_entry_key("docs/alpha.md", 0, "notebooklm", "nb-one")
    assert ledger.entries[e_key].content_hash == "hash_v2"
    assert len(ctx["final_links"]) == 1
    assert ctx["final_links"][0].target_destination_id == "nb-one"
    assert len(ctx["audit_lines"]) == 5


@when("I load a non-UTF-8 sync ledger file and a ledger with a non-dict entry value")
def when_sync_ledger_corrupt_and_partial(ctx: dict[str, Any]) -> None:
    svc: SyncLedgerService = ctx["ledger_service"]
    svc.ledger_file.write_bytes(b"\xff\xfe\x00\x01")
    try:
        svc.load_ledger()
        ctx["utf8_error"] = None
    except Exception as exc:  # noqa: BLE001
        ctx["utf8_error"] = exc

    partial_payload = {
        "schema_version": 2,
        "entries": {
            "bad_key": "not_a_dict",
            "good_key": {
                "source_id": "notes/ok.md",
                "part_index": 0,
                "title": "OK",
                "content_hash": "abc",
                "logical_hash": "abc",
                "target_type": "notebooklm",
                "notebook_slug": "nb-ok",
            },
        },
        "bundles": {"bad_bundle": 123},
    }
    svc.ledger_file.write_text(json.dumps(partial_payload), encoding="utf-8")
    ctx["partial_ledger"] = svc.load_ledger()


@then("non-UTF-8 should raise StateError and malformed non-dict entries should be skipped")
def then_sync_ledger_corrupt_and_partial(ctx: dict[str, Any]) -> None:
    assert isinstance(ctx["utf8_error"], StateError)
    partial = ctx["partial_ledger"]
    assert list(partial.entries.keys()) == ["good_key"]
    assert partial.bundles == {}


@when("I commit one bundle and mark an unknown bundle as pending delete")
def when_sync_ledger_unknown_bundle(ctx: dict[str, Any]) -> None:
    svc: SyncLedgerService = ctx["ledger_service"]
    bundle = BundleManifest(
        bundle_id="known",
        generation=1,
        remote_source_id="rem_known",
        member_source_ids=["a.md"],
        member_content_hashes={"a.md": "h1"},
        word_count=10,
    )
    svc.commit_export_mapping("nb-a", "notebooklm", [], [bundle])
    svc.mark_pending_delete("notebooklm", "nb-a", "does_not_exist")
    ctx["unknown_check_ledger"] = svc.load_ledger()


@then("the existing bundle should remain active and not pending delete")
def then_existing_bundle_intact(ctx: dict[str, Any]) -> None:
    ledger = ctx["unknown_check_ledger"]
    bk = make_bundle_key("notebooklm", "nb-a", "known")
    assert bk in ledger.bundles
    assert ledger.bundles[bk].pending_delete is False
    assert len(ledger.bundles) == 1


# --- Bookmark Wizard steps ---


@given("a fresh visual setup wizard with sample HTML bookmarks")
def given_bookmark_wizard(ctx: dict[str, Any]) -> None:
    html = (
        "<DL><DT><H3>Work</H3><DL>"
        '<DT><A HREF="https://example.com/a">Alpha</A>'
        '<DT><A HREF="https://example.com/b">Beta</A>'
        "</DL><DT><H3>Personal</H3><DL>"
        '<DT><A HREF="https://example.com/c">Gamma</A>'
        "</DL></DL>"
    )
    ctx["wizard"] = VisualSetupWizard()
    ctx["bookmark_html"] = html


@when("I run the full forward back modify selection complete and double-submit lifecycle")
def when_wizard_full_lifecycle(ctx: dict[str, Any]) -> None:
    wiz: VisualSetupWizard = ctx["wizard"]
    html: str = ctx["bookmark_html"]
    tmp_path: Path = ctx["tmp_path"]

    assert wiz.current_visual_step == VisualStep.WELCOME
    assert wiz.previous_visual_step() is False

    # Forward to ACCOUNT_CREDENTIALS
    assert wiz.advance_visual_step() is True
    assert wiz.current_visual_step == VisualStep.ACCOUNT_CREDENTIALS

    # Blocked with malformed email
    wiz.update_config(primary_email="not-an-email", name="Alice")
    assert wiz.advance_visual_step() is False
    assert wiz.last_validation_error != ""

    # Fill valid email and advance to BOOKMARK_IMPORT
    wiz.update_config(primary_email="user@example.com", name="Alice")
    assert wiz.advance_visual_step() is True
    assert wiz.current_visual_step == VisualStep.BOOKMARK_IMPORT

    # Import and manipulate checklist selection
    wiz.import_html_bookmarks(html)
    checklist = load_bookmark_checklist(html)
    select_all_bookmarks(checklist)
    assert len(get_selected_bookmarks(checklist)) == 3
    toggle_folder(checklist, "Work", selected=False)
    assert [i.url for i in get_selected_bookmarks(checklist)] == ["https://example.com/c"]
    toggle_bookmark(checklist, "https://example.com/a", selected=True)
    assert len(get_selected_bookmarks(checklist)) == 2
    deselect_all_bookmarks(checklist)
    assert get_selected_bookmarks(checklist) == []

    # Back to ACCOUNT_CREDENTIALS, modify email, back to WELCOME
    assert wiz.previous_visual_step() is True
    assert wiz.current_visual_step == VisualStep.ACCOUNT_CREDENTIALS
    wiz.update_config(primary_email="alice@example.org")
    assert wiz.previous_visual_step() is True
    assert wiz.current_visual_step == VisualStep.WELCOME
    assert wiz.previous_visual_step() is False

    # Advance all the way through
    state_file = tmp_path / "state.json"
    wiz.update_config(state_file_path=state_file, workspace_dir=tmp_path)
    assert wiz.advance_visual_step() is True  # ACCOUNT_CREDENTIALS
    assert wiz.advance_visual_step() is True  # BOOKMARK_IMPORT
    assert wiz.advance_visual_step() is True  # STATE_STORAGE
    assert wiz.advance_visual_step() is True  # HEALTH_PREFLIGHT

    cfg1 = wiz.complete_visual_setup()
    cfg2 = wiz.complete_visual_setup()
    ctx["cfg1"] = cfg1
    ctx["cfg2"] = cfg2
    ctx["wizard_email"] = wiz.primary_email


@then(
    "the wizard should enforce validation keep selections consistent "
    "and avoid duplicate queued URLs"
)
def then_wizard_consistent(ctx: dict[str, Any]) -> None:
    cfg1 = ctx["cfg1"]
    cfg2 = ctx["cfg2"]
    assert ctx["wizard_email"] == "alice@example.org"
    assert len(cfg1.queued_urls) == 3
    assert len(cfg2.queued_urls) == 3
    assert len(set(cfg2.queued_urls)) == 3


@when("I jump directly to ACCOUNT_CREDENTIALS without syncing and advance with invalid email")
def when_wizard_direct_jump(ctx: dict[str, Any]) -> None:
    wiz: VisualSetupWizard = ctx["wizard"]
    wiz.update_config(primary_email="invalid-email")
    wiz.current_visual_step = VisualStep.ACCOUNT_CREDENTIALS
    # Deliberately NOT calling wiz.sync_base_step()
    ctx["jump_advanced"] = wiz.advance_visual_step()
    ctx["jump_error"] = wiz.last_validation_error


@then("the wizard should reject advancing and record a validation error")
def then_wizard_rejects_jump(ctx: dict[str, Any]) -> None:
    assert ctx["jump_advanced"] is False
    assert ctx["jump_error"] != ""


# --- Auth Sessions steps ---


class _FakePage:
    def goto(self, _url: str, timeout: int = 0) -> None:
        _ = timeout

    def wait_for_url(self, _predicate: Any, timeout: int = 0) -> None:
        _ = timeout


class _FakeContext:
    def __init__(self, barrier: threading.Barrier | None = None) -> None:
        self.pages = [_FakePage()]
        self._barrier = barrier

    def storage_state(self, path: str) -> None:
        Path(path).write_text('{"cookies": [{"name": "sid"}]}', encoding="utf-8")

    def new_page(self) -> _FakePage:
        return _FakePage()

    def close(self) -> None:
        if self._barrier is not None:
            self._barrier.wait(timeout=2.0)


@given("a fresh AuthSessionManager with an isolated temporary base directory")
def given_auth_mgr(ctx: dict[str, Any]) -> None:
    ctx["auth_mgr"] = AuthSessionManager(base_dir=ctx["tmp_path"] / "auth_base")


@when("I run authenticate revoke revalidate reauth and clock-advance expiry transitions")
def when_auth_lifecycle_and_expiry(ctx: dict[str, Any]) -> None:
    mgr: AuthSessionManager = ctx["auth_mgr"]
    fake_exe = ctx["tmp_path"] / "fake_browser"
    fake_exe.write_text("#!/bin/sh\n", encoding="utf-8")

    # 1. Authenticate
    st1 = mgr.authenticate_browser_provider(
        ProviderKind.NOTEBOOKLM,
        context_factory=lambda **_kw: _FakeContext(),
    )
    assert st1.is_connected is True
    assert mgr.get_status(ProviderKind.NOTEBOOKLM).is_connected is True

    # 2. Revoke / disconnect
    disc = mgr.disconnect_provider(ProviderKind.NOTEBOOKLM)
    assert disc.status == "disconnected"
    after_revoke = mgr.get_status(ProviderKind.NOTEBOOKLM)
    assert after_revoke.is_connected is False

    # 3. Re-authenticate
    st2 = mgr.authenticate_browser_provider(
        ProviderKind.NOTEBOOKLM,
        context_factory=lambda **_kw: _FakeContext(),
    )
    assert st2.is_connected is True

    # 4. Revoke again, then simulate clock-advance expiry via monkeypatched monotonic
    mgr.disconnect_provider(ProviderKind.NOTEBOOKLM)

    class _HangingProc:
        def poll(self) -> int | None:
            return None

        def terminate(self) -> None:
            return None

        def wait(self, timeout: float = 0.0) -> int:
            _ = timeout
            return 0

        def kill(self) -> None:
            return None

    calls = {"n": 0}

    def fake_monotonic() -> float:
        calls["n"] += 1
        return 100.0 if calls["n"] == 1 else 500.0

    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(auth_mod.time, "monotonic", fake_monotonic)
        exp = mgr.launch_system_browser_signin(
            ProviderKind.NOTEBOOKLM,
            executable_path=fake_exe,
            popen_factory=lambda _cmd: _HangingProc(),
            timeout_seconds=10.0,
        )

    ctx["after_revoke"] = after_revoke
    ctx["expired_status"] = exp
    ctx["post_expiry_status"] = mgr.get_status(ProviderKind.NOTEBOOKLM)


@then("revoked and expired transitions should never report connected status")
def then_auth_revoked_and_expired(ctx: dict[str, Any]) -> None:
    assert ctx["after_revoke"].is_connected is False
    assert ctx["expired_status"].status == "expired"
    assert ctx["expired_status"].is_connected is False
    assert ctx["post_expiry_status"].is_connected is False


@when("I launch a system browser sign-in and call cancel_active_auth mid-flight")
def when_auth_cancel_active(ctx: dict[str, Any]) -> None:
    mgr: AuthSessionManager = ctx["auth_mgr"]
    fake_exe = ctx["tmp_path"] / "fake_browser"
    fake_exe.write_text("#!/bin/sh\n", encoding="utf-8")
    started = threading.Event()
    result_holder: dict[str, Any] = {}

    class _CancelableProc:
        def __init__(self) -> None:
            self._rc: int | None = None

        def poll(self) -> int | None:
            return self._rc

        def terminate(self) -> None:
            self._rc = -15

        def wait(self, timeout: float = 0.0) -> int:
            _ = timeout
            self._rc = -15
            return -15

        def kill(self) -> None:
            self._rc = -9

    def popen_factory(_cmd: list[str]) -> _CancelableProc:
        started.set()
        return _CancelableProc()

    def run_signin() -> None:
        result_holder["status"] = mgr.launch_system_browser_signin(
            ProviderKind.NOTEBOOKLM,
            executable_path=fake_exe,
            popen_factory=popen_factory,
            timeout_seconds=10.0,
        )

    t = threading.Thread(target=run_signin, daemon=True)
    t.start()
    assert started.wait(timeout=2.0)
    # Wait briefly for _active_browser_process to be stored
    for _ in range(50):
        with mgr._auth_lock:  # noqa: SLF001
            if mgr._active_browser_process is not None:  # noqa: SLF001
                break
        threading.Event().wait(0.01)
    mgr.cancel_active_auth()
    t.join(timeout=3.0)
    ctx["cancel_result"] = result_holder["status"]
    ctx["post_cancel_status"] = mgr.get_status(ProviderKind.NOTEBOOKLM)


@then("the sign-in outcome should be cancelled and provider status should not be connected")
def then_auth_cancel_result(ctx: dict[str, Any]) -> None:
    assert ctx["cancel_result"].status == "cancelled"
    assert ctx["post_cancel_status"].is_connected is False


@when("two threads call authenticate_browser_provider concurrently and disconnect runs afterward")
def when_auth_concurrent(ctx: dict[str, Any]) -> None:
    mgr: AuthSessionManager = ctx["auth_mgr"]
    entered = threading.Event()
    proceed = threading.Event()
    results: list[Any] = []
    res_lock = threading.Lock()

    class _SlowContext(_FakeContext):
        def storage_state(self, path: str) -> None:
            entered.set()
            proceed.wait(timeout=2.0)
            super().storage_state(path)

    def worker_first() -> None:
        st = mgr.authenticate_browser_provider(
            ProviderKind.NOTEBOOKLM,
            context_factory=lambda **_kw: _SlowContext(),
        )
        with res_lock:
            results.append(("first", st))

    def worker_second() -> None:
        st = mgr.authenticate_browser_provider(
            ProviderKind.NOTEBOOKLM,
            context_factory=lambda **_kw: _FakeContext(),
        )
        with res_lock:
            results.append(("second", st))

    t1 = threading.Thread(target=worker_first, daemon=True)
    t1.start()
    assert entered.wait(timeout=2.0)

    t2 = threading.Thread(target=worker_second, daemon=True)
    t2.start()
    t2.join(timeout=2.0)

    proceed.set()
    t1.join(timeout=2.0)

    mgr.disconnect_provider(ProviderKind.NOTEBOOKLM)
    ctx["concurrent_results"] = dict(results)
    ctx["slot_busy"] = mgr._is_authenticating  # noqa: SLF001
    ctx["after_disconnect"] = mgr.get_status(ProviderKind.NOTEBOOKLM)


@then(
    "only one sign-in should succeed the slot should be released "
    "and disconnect should revoke access"
)
def then_auth_concurrent(ctx: dict[str, Any]) -> None:
    results = ctx["concurrent_results"]
    assert results["first"].status == "connected"
    assert results["second"].status == "cancelled"
    assert ctx["slot_busy"] is False
    assert ctx["after_disconnect"].is_connected is False

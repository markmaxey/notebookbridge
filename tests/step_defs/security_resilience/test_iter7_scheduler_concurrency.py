"""Step definitions for Iteration 7 scheduler, concurrency, and cancellation resilience."""

from __future__ import annotations

import asyncio
import copy
import math
import subprocess
import threading
import types
from typing import TYPE_CHECKING, Any, cast
from unittest.mock import MagicMock

from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.os_scheduler import OSSchedulerAdapter, ScheduleFrequency
from notebookbridge.adapters.tray_scheduler import TrayScheduler, TraySchedulerStatus
from notebookbridge.gui.pipeline import PipelineCoordinator
from notebookbridge.services.notebook_sync_coordinator import NotebookSyncCoordinator
from notebookbridge.services.sync_ledger import SyncLedgerEntry, SyncMappingLedger

if TYPE_CHECKING:
    from pathlib import Path

    import flet as ft

FEATURE = "../../features/security_resilience/iter7_scheduler_concurrency.feature"


@scenario(FEATURE, "TrayScheduler trigger_now succeeds when paused right after start")
def test_tray_trigger_now_after_pause() -> None:
    """Verify trigger_now is not spuriously blocked by a pausing worker loop."""


@scenario(FEATURE, "TrayScheduler rejects zero, negative, and NaN intervals")
def test_tray_invalid_intervals() -> None:
    """Verify invalid intervals fail fast with ValueError."""


@scenario(FEATURE, "TrayScheduler re-entrant stop and restart isolates loop generations")
def test_tray_reentrant_stop_restart() -> None:
    """Verify old worker threads exit cleanly after stop + restart."""


@scenario(FEATURE, "TrayScheduler records callback errors and clears them on success")
def test_tray_callback_error_recovery() -> None:
    """Verify callback errors are recorded and cleared on next success."""


@scenario(FEATURE, "TrayScheduler handles rapid lifecycle interleavings cleanly")
def test_tray_rapid_interleavings() -> None:
    """Verify rapid start/pause/resume/stop interleavings terminate cleanly."""


@scenario(FEATURE, "TrayScheduler double start and double stop are idempotent")
def test_tray_double_start_stop() -> None:
    """Verify repeated start() and stop() calls are idempotent."""


@scenario(FEATURE, "OSSchedulerAdapter rejects empty and whitespace-only commands")
def test_os_scheduler_blank_commands() -> None:
    """Verify blank commands raise ValueError."""


@scenario(FEATURE, "OSSchedulerAdapter escapes percent signs after even backslashes in crontab")
def test_os_scheduler_percent_escaping() -> None:
    """Verify percent escaping after even numbers of backslashes."""


@scenario(FEATURE, "OSSchedulerAdapter reports warning when macOS launchd plist is corrupt")
def test_os_scheduler_corrupt_plist_warning() -> None:
    """Verify corrupt plist produces a diagnostic warning."""


@scenario(FEATURE, "PipelineCoordinator shutdown is atomic under concurrent calls")
def test_pipeline_concurrent_shutdown() -> None:
    """Verify concurrent shutdown() calls stop the attached scheduler only once."""


@scenario(FEATURE, "PipelineCoordinator propagates asyncio CancelledError instead of on_error")
def test_pipeline_cancelled_error_propagation() -> None:
    """Verify CancelledError is not swallowed into on_error."""


@scenario(FEATURE, "NotebookSyncCoordinator concurrent removals preserve all ledger updates")
def test_coordinator_concurrent_removals() -> None:
    """Verify concurrent ledger updates do not lose entries."""


# ---------------------------------------------------------------------------
# TrayScheduler steps
# ---------------------------------------------------------------------------


@given("a TrayScheduler with a controllable sync callback", target_fixture="ctx")
def given_controllable_tray() -> dict[str, Any]:
    calls = {"count": 0}
    release_event = threading.Event()
    release_event.set()

    def _cb() -> None:
        release_event.wait(timeout=2.0)
        calls["count"] += 1

    scheduler = TrayScheduler(interval_seconds=60.0, sync_callback=_cb)
    return {"scheduler": scheduler, "calls": calls, "release": release_event}


@when("pause is called right after start and trigger_now is invoked")
def when_pause_after_start_and_trigger(ctx: dict[str, Any]) -> None:
    sched: TrayScheduler = ctx["scheduler"]
    failures = 0
    for _ in range(25):
        sched.start()
        sched.pause()
        if not sched.trigger_now() and ctx["calls"]["count"] == 0:
            failures += 1
        sched.stop()
    ctx["failures"] = failures


@then("trigger_now executes without spurious lock contention")
def then_no_spurious_contention(ctx: dict[str, Any]) -> None:
    assert ctx["calls"]["count"] >= 1
    assert ctx["scheduler"].status == TraySchedulerStatus.STOPPED
    assert ctx["failures"] == 0


@given("invalid scheduler intervals zero, negative, and NaN", target_fixture="ctx")
def given_invalid_intervals() -> dict[str, Any]:
    return {"intervals": [0, 0.0, -1.0, -0.01, math.nan], "errors": []}


@when("a TrayScheduler is constructed with each invalid interval")
def when_construct_invalid_intervals(ctx: dict[str, Any]) -> None:
    for interval in ctx["intervals"]:
        try:
            TrayScheduler(interval_seconds=interval, sync_callback=lambda: None)
            ctx["errors"].append(None)
        except ValueError as err:
            ctx["errors"].append(err)


@then("ValueError is raised for every invalid interval")
def then_all_invalid_raised(ctx: dict[str, Any]) -> None:
    assert all(isinstance(err, ValueError) for err in ctx["errors"])


@given(
    "a TrayScheduler whose callback calls stop once on the worker thread",
    target_fixture="ctx",
)
def given_reentrant_stop_tray() -> dict[str, Any]:
    entered_gen1 = threading.Event()
    proceed_gen1 = threading.Event()
    entered_gen2 = threading.Event()
    state: dict[str, Any] = {
        "invocations": 0,
        "threads": [],
        "scheduler": None,
        "old_loop_repeated": False,
    }

    def _cb() -> None:
        state["invocations"] += 1
        cur = threading.current_thread()
        state["threads"].append(cur)
        sched: TrayScheduler = state["scheduler"]
        if state["invocations"] == 1:
            sched.stop()
            entered_gen1.set()
            proceed_gen1.wait(timeout=2.0)
        elif state["invocations"] == 2:
            entered_gen2.set()
        elif len(state["threads"]) >= 3 and state["threads"][2] is state["threads"][0]:
            state["old_loop_repeated"] = True

    scheduler = TrayScheduler(interval_seconds=0.02, sync_callback=_cb)
    state["scheduler"] = scheduler
    return {
        "scheduler": scheduler,
        "state": state,
        "entered_gen1": entered_gen1,
        "proceed_gen1": proceed_gen1,
        "entered_gen2": entered_gen2,
    }


@when("the scheduler is started, stopped re-entrantly, and restarted")
def when_reentrant_stop_and_restart(ctx: dict[str, Any]) -> None:
    sched: TrayScheduler = ctx["scheduler"]
    sched.start()
    assert ctx["entered_gen1"].wait(timeout=2.0)
    # Restart while old worker thread is still paused inside gen1 callback.
    sched.start()
    ctx["proceed_gen1"].set()
    assert ctx["entered_gen2"].wait(timeout=2.0)
    old_thread: threading.Thread = ctx["state"]["threads"][0]
    old_thread.join(timeout=2.0)
    sched.stop()


@then("the retired worker generation exits cleanly without overlapping the new loop")
def then_old_gen_exited(ctx: dict[str, Any]) -> None:
    old_thread: threading.Thread = ctx["state"]["threads"][0]
    assert not old_thread.is_alive()
    assert not ctx["state"]["old_loop_repeated"]
    assert ctx["scheduler"].status == TraySchedulerStatus.STOPPED


@given("a TrayScheduler whose callback raises once then succeeds", target_fixture="ctx")
def given_flaky_tray() -> dict[str, Any]:
    attempts = {"count": 0}

    def _cb() -> None:
        attempts["count"] += 1
        if attempts["count"] == 1:
            msg = "transient failure"
            raise RuntimeError(msg)

    return {
        "scheduler": TrayScheduler(interval_seconds=60.0, sync_callback=_cb),
        "attempts": attempts,
    }


@when("trigger_now is called twice")
def when_trigger_twice(ctx: dict[str, Any]) -> None:
    sched: TrayScheduler = ctx["scheduler"]
    ctx["first_result"] = sched.trigger_now()
    ctx["first_error"] = sched.last_error
    ctx["second_result"] = sched.trigger_now()
    ctx["second_error"] = sched.last_error


@then("the first call records the error and the second clears it")
def then_error_recorded_and_cleared(ctx: dict[str, Any]) -> None:
    assert ctx["first_result"] is False
    assert isinstance(ctx["first_error"], RuntimeError)
    assert ctx["second_result"] is True
    assert ctx["second_error"] is None
    assert ctx["scheduler"].sync_count == 1


@given("a TrayScheduler with a fast event-signaling callback", target_fixture="ctx")
def given_fast_tray() -> dict[str, Any]:
    done = threading.Event()
    scheduler = TrayScheduler(interval_seconds=0.05, sync_callback=done.set)
    return {"scheduler": scheduler, "done": done}


@when("start, pause, resume, and stop are interleaved rapidly")
def when_rapid_interleavings(ctx: dict[str, Any]) -> None:
    sched: TrayScheduler = ctx["scheduler"]
    for _ in range(15):
        sched.start()
        sched.pause()
        sched.resume()
        sched.stop()


@then("the scheduler terminates cleanly in STOPPED status with no active worker")
def then_clean_stopped(ctx: dict[str, Any]) -> None:
    sched: TrayScheduler = ctx["scheduler"]
    assert sched.status == TraySchedulerStatus.STOPPED
    assert sched._thread is None  # noqa: SLF001


@given("a TrayScheduler with a no-op callback", target_fixture="ctx")
def given_noop_tray() -> dict[str, Any]:
    return {"scheduler": TrayScheduler(interval_seconds=60.0, sync_callback=lambda: None)}


@when("start is called twice and stop is called twice")
def when_double_start_stop(ctx: dict[str, Any]) -> None:
    sched: TrayScheduler = ctx["scheduler"]
    sched.start()
    first_thread = sched._thread  # noqa: SLF001
    sched.start()
    ctx["same_thread"] = sched._thread is first_thread  # noqa: SLF001
    ctx["running_status"] = sched.status
    sched.stop()
    sched.stop()
    ctx["stopped_status"] = sched.status


@then("the scheduler transitions cleanly from RUNNING to STOPPED")
def then_idempotent_transitions(ctx: dict[str, Any]) -> None:
    assert ctx["same_thread"] is True
    assert ctx["running_status"] == TraySchedulerStatus.RUNNING
    assert ctx["stopped_status"] == TraySchedulerStatus.STOPPED


# ---------------------------------------------------------------------------
# OSSchedulerAdapter steps
# ---------------------------------------------------------------------------


@given("an OSSchedulerAdapter configured for linux crontab", target_fixture="ctx")
def given_linux_os_scheduler() -> dict[str, Any]:
    guard = MagicMock()
    return {"adapter": OSSchedulerAdapter(subprocess_guard=guard, platform_name="linux")}


@when("install_schedule is called with empty or whitespace-only commands")
def when_install_blank_commands(ctx: dict[str, Any]) -> None:
    errors: list[Exception | None] = []
    for cmd in ("", "   ", "\t"):
        try:
            ctx["adapter"].install_schedule(ScheduleFrequency.DAILY, command=cmd)
            errors.append(None)
        except ValueError as err:
            errors.append(err)
    ctx["errors"] = errors


@then("ValueError is raised for each blank command")
def then_blank_commands_rejected(ctx: dict[str, Any]) -> None:
    assert all(isinstance(err, ValueError) for err in ctx["errors"])


@given("an OSSchedulerAdapter with a mocked crontab guard", target_fixture="ctx")
def given_mock_crontab_adapter() -> dict[str, Any]:
    captured: dict[str, str] = {}

    def _run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        if cmd == ["crontab", "-l"]:
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="no crontab for user")
        if cmd == ["crontab", "-"]:
            captured["crontab"] = str(kwargs.get("input", ""))
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    guard = MagicMock()
    guard.run.side_effect = _run
    return {
        "adapter": OSSchedulerAdapter(subprocess_guard=guard, platform_name="linux", env={}),
        "captured": captured,
    }


@when("install_schedule is called with a command containing double-backslash percent")
def when_install_double_backslash_percent(ctx: dict[str, Any]) -> None:
    ctx["adapter"].install_schedule(
        ScheduleFrequency.DAILY,
        command=r"echo \\%Y",
    )


@then("the installed crontab entry escapes the percent sign properly")
def then_crontab_percent_escaped(ctx: dict[str, Any]) -> None:
    assert r"\\\%Y" in ctx["captured"]["crontab"]


@given(
    "an OSSchedulerAdapter configured for darwin with a corrupt plist file",
    target_fixture="ctx",
)
def given_corrupt_plist_adapter(tmp_path: Path) -> dict[str, Any]:
    guard = MagicMock()
    adapter = OSSchedulerAdapter(
        subprocess_guard=guard,
        platform_name="darwin",
        home_dir=tmp_path,
    )
    plist_path = tmp_path / "Library" / "LaunchAgents" / "com.notebookbridge.watch.plist"
    plist_path.parent.mkdir(parents=True, exist_ok=True)
    plist_path.write_text("<plist><broken>", encoding="utf-8")
    return {"adapter": adapter}


@when("get_status is called on the corrupt plist")
def when_status_corrupt_plist(ctx: dict[str, Any]) -> None:
    ctx["status"] = ctx["adapter"].get_status()


@then("the returned status includes a parse failure warning")
def then_status_has_warning(ctx: dict[str, Any]) -> None:
    status = ctx["status"]
    assert status.installed is True
    assert "Failed to parse launchd plist" in status.warning


# ---------------------------------------------------------------------------
# PipelineCoordinator steps
# ---------------------------------------------------------------------------


@given("a PipelineCoordinator with an attached stoppable scheduler", target_fixture="ctx")
def given_coordinator_with_scheduler() -> dict[str, Any]:
    lock = threading.Lock()
    stops = {"count": 0}
    gate = threading.Barrier(4)

    class _Stoppable:
        def stop(self) -> None:
            with lock:
                stops["count"] += 1

    coord = PipelineCoordinator()
    coord.attach_tray_scheduler(_Stoppable())
    return {"coord": coord, "stops": stops, "gate": gate}


@when("shutdown is invoked concurrently from multiple threads")
def when_concurrent_shutdown(ctx: dict[str, Any]) -> None:
    coord: PipelineCoordinator = ctx["coord"]
    gate: threading.Barrier = ctx["gate"]

    def _worker() -> None:
        gate.wait(timeout=2.0)
        coord.shutdown()

    threads = [threading.Thread(target=_worker) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=2.0)


@then("the scheduler stop method is called exactly once")
def then_stopped_once(ctx: dict[str, Any]) -> None:
    assert ctx["stops"]["count"] == 1


@given("a PipelineCoordinator running an async task on a live event loop", target_fixture="ctx")
def given_coordinator_async_cancel() -> dict[str, Any]:
    return {"coord": PipelineCoordinator(), "on_error_called": False, "cancelled": False}


@when("the scheduled task is cancelled mid-flight")
def when_task_cancelled_midflight(ctx: dict[str, Any]) -> None:
    coord: PipelineCoordinator = ctx["coord"]

    async def _run() -> None:
        started = asyncio.Event()
        never_set = asyncio.Event()
        created_tasks: list[asyncio.Task[Any]] = []

        def _run_task(coro: Any) -> asyncio.Task[Any]:
            task = asyncio.create_task(coro())
            created_tasks.append(task)
            return task

        fake_page = types.SimpleNamespace(
            session=types.SimpleNamespace(
                connection=types.SimpleNamespace(loop=asyncio.get_running_loop())
            ),
            run_task=_run_task,
        )

        async def _slow_work() -> None:
            started.set()
            await never_set.wait()

        def _on_error(_exc: BaseException) -> None:
            ctx["on_error_called"] = True

        coord.run_background_task(
            _slow_work,
            page=cast("ft.Page", fake_page),
            on_error=_on_error,
        )
        await asyncio.wait_for(started.wait(), timeout=2.0)
        task = created_tasks[0]
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            ctx["cancelled"] = True

    asyncio.run(_run())


@then("asyncio CancelledError propagates and on_error is not invoked")
def then_cancelled_propagates(ctx: dict[str, Any]) -> None:
    assert ctx["cancelled"] is True
    assert ctx["on_error_called"] is False


# ---------------------------------------------------------------------------
# NotebookSyncCoordinator steps
# ---------------------------------------------------------------------------


@given("a NotebookSyncCoordinator with entries across two notebooks", target_fixture="ctx")
def given_sync_coordinator_two_notebooks(tmp_path: Path) -> dict[str, Any]:
    ledger_lock = threading.Lock()
    state: dict[str, SyncMappingLedger] = {
        "ledger": SyncMappingLedger(
            entries={
                "notebooklm::nb-a::src-1::0": SyncLedgerEntry(
                    source_id="src-1",
                    part_index=0,
                    title="Doc A",
                    content_hash="h1",
                    logical_hash="l1",
                    target_type="notebooklm",
                    notebook_slug="nb-a",
                    bundle_id="b1",
                ),
                "notebooklm::nb-b::src-2::0": SyncLedgerEntry(
                    source_id="src-2",
                    part_index=0,
                    title="Doc B",
                    content_hash="h2",
                    logical_hash="l2",
                    target_type="notebooklm",
                    notebook_slug="nb-b",
                    bundle_id="b2",
                ),
            },
            bundles={},
        )
    }

    ledger_service = MagicMock()
    ledger_service.load_ledger.side_effect = lambda: copy.deepcopy(state["ledger"])

    def _save(new_ledger: SyncMappingLedger) -> None:
        with ledger_lock:
            state["ledger"] = copy.deepcopy(new_ledger)

    ledger_service.save_ledger.side_effect = _save

    provider = MagicMock()
    provider.ensure_notebook_exists.side_effect = lambda slug: f"remote-{slug}"

    coord = NotebookSyncCoordinator(
        library_service=MagicMock(),
        ledger_service=ledger_service,
    )
    return {
        "coord": coord,
        "provider": provider,
        "state": state,
        "workspace_dir": tmp_path,
    }


@when("remove_sources_from_notebook runs concurrently for both notebooks")
def when_concurrent_removals(ctx: dict[str, Any]) -> None:
    coord: NotebookSyncCoordinator = ctx["coord"]
    barrier = threading.Barrier(2)

    def _remove(slug: str, sid: str) -> None:
        barrier.wait(timeout=2.0)
        coord.remove_sources_from_notebook(
            notebook_slug=slug,
            source_ids=[sid],
            workspace_dir=ctx["workspace_dir"],
            target_provider=ctx["provider"],
        )

    t1 = threading.Thread(target=_remove, args=("nb-a", "src-1"))
    t2 = threading.Thread(target=_remove, args=("nb-b", "src-2"))
    t1.start()
    t2.start()
    t1.join(timeout=2.0)
    t2.join(timeout=2.0)


@then("both removals are persisted without lost ledger updates")
def then_both_removals_persisted(ctx: dict[str, Any]) -> None:
    assert ctx["state"]["ledger"].entries == {}

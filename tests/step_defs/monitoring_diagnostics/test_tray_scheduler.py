"""BDD step definitions for Epic 3.2 System Tray Adapter & Background Scheduler."""

import threading

from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.adapters.tray_scheduler import (
    SystemTrayAdapter,
    TrayScheduler,
)

scenarios("../../features/monitoring_diagnostics/tray_scheduler.feature")


@given(
    parsers.parse(
        "a background tray scheduler configured with an interval of {interval:f} seconds"
    ),
    target_fixture="context",
)
def create_scheduler(interval: float) -> dict:
    counter = {"count": 0}
    sync_event = threading.Event()

    def callback() -> None:
        counter["count"] += 1
        sync_event.set()

    scheduler = TrayScheduler(interval_seconds=interval, sync_callback=callback)
    return {
        "scheduler": scheduler,
        "counter": counter,
        "notifications": [],
        "sync_event": sync_event,
    }


@when("I start the scheduler")
def start_scheduler(context: dict) -> None:
    context["scheduler"].start()


@when("I wait for background execution")
def wait_for_execution(context: dict) -> None:
    event: threading.Event = context["sync_event"]
    assert event.wait(timeout=2.0), "Timed out waiting for background scheduler execution"


@then("the sync callback count should be at least 1")
def verify_sync_count(context: dict) -> None:
    assert context["counter"]["count"] >= 1
    assert context["scheduler"].sync_count >= 1


@when("I pause the scheduler")
def pause_scheduler(context: dict) -> None:
    context["scheduler"].pause()


@when("I resume the scheduler")
def resume_scheduler(context: dict) -> None:
    context["scheduler"].resume()


@when("I stop the scheduler")
def stop_scheduler(context: dict) -> None:
    context["scheduler"].stop()


@then(parsers.parse('the scheduler status should be "{expected_status}"'))
def verify_status(context: dict, expected_status: str) -> None:
    assert context["scheduler"].status.value == expected_status


@given("a system tray adapter with a notification handler", target_fixture="context")
def create_tray_adapter() -> dict:
    counter = {"count": 0}
    scheduler = TrayScheduler(interval_seconds=1.0, sync_callback=lambda: None)
    notifications = []

    def handle_notify(title: str, message: str) -> None:
        notifications.append((title, message))

    adapter = SystemTrayAdapter(scheduler=scheduler, notification_handler=handle_notify)
    return {
        "adapter": adapter,
        "scheduler": scheduler,
        "counter": counter,
        "notifications": notifications,
    }


@when(parsers.parse('a notification is dispatched with title "{title}" and message "{message}"'))
def dispatch_notification(context: dict, title: str, message: str) -> None:
    context["adapter"].notify(title, message)


@then(
    parsers.parse('the notification handler should receive title "{title}" and message "{message}"')
)
def verify_notification(context: dict, title: str, message: str) -> None:
    assert (title, message) in context["notifications"]


@then(parsers.parse('the menu actions list should contain "{a1}", "{a2}", "{a3}", and "{a4}"'))
def verify_menu_actions(context: dict, a1: str, a2: str, a3: str, a4: str) -> None:
    actions = context["adapter"].get_menu_actions()
    for expected in [a1, a2, a3, a4]:
        assert expected in actions


@given("a system tray adapter without a notification handler", target_fixture="context")
def create_headless_tray_adapter() -> dict:
    scheduler = TrayScheduler(interval_seconds=1.0, sync_callback=lambda: None)
    adapter = SystemTrayAdapter(scheduler=scheduler, notification_handler=None)
    return {"adapter": adapter, "no_exception": True}


@given("a background tray scheduler with a sync callback", target_fixture="context")
def create_scheduler_for_trigger() -> dict:
    counter = {"count": 0}

    def cb() -> None:
        counter["count"] += 1

    scheduler = TrayScheduler(interval_seconds=10.0, sync_callback=cb)
    return {"scheduler": scheduler, "counter": counter}


@when("trigger_now is invoked")
def invoke_trigger_now(context: dict) -> None:
    context["result"] = context["scheduler"].trigger_now()


@then("no exception should be raised")
def verify_no_exception(context: dict) -> None:
    assert context.get("no_exception", True) is True


@then("trigger_now should return true and increment sync count")
def verify_trigger_now_success(context: dict) -> None:
    assert context["result"] is True
    assert context["scheduler"].sync_count == 1

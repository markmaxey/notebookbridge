"""BDD step definitions for Epic 3.2 System Tray Adapter & Background Scheduler."""

import time

from pytest_bdd import given, parsers, scenarios, then, when

from notebooklm.adapters.tray_scheduler import (
    SystemTrayAdapter,
    TrayScheduler,
)

scenarios("../features/24_tray_scheduler.feature")


@given(
    parsers.parse(
        "a background tray scheduler configured with an interval of {interval:f} seconds"
    ),
    target_fixture="context",
)
def create_scheduler(interval: float) -> dict:
    counter = {"count": 0}

    def callback() -> None:
        counter["count"] += 1

    scheduler = TrayScheduler(interval_seconds=interval, sync_callback=callback)
    return {"scheduler": scheduler, "counter": counter, "notifications": []}


@when("I start the scheduler")
def start_scheduler(context: dict) -> None:
    context["scheduler"].start()


@when("I wait for background execution")
def wait_for_execution() -> None:
    time.sleep(0.15)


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

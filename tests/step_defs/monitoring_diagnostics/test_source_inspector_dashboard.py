import json
from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.domain.models import ContentHash
from notebookbridge.domain.state import IngestionState
from notebookbridge.gui.dashboard import SourceInspectorDashboard

scenarios("../../features/monitoring_diagnostics/source_inspector_dashboard.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given(
    parsers.parse(
        'a dashboard loaded with a source "{source_id}" having content '
        '"{content}" and file type "{file_type}"'
    )
)
def given_dashboard_with_source_content(
    context: dict[str, Any], source_id: str, content: str, file_type: str
) -> None:
    state = IngestionState()
    h = ContentHash.from_payload(content)
    state.register_source(source_id, h, f"remote_{source_id}")
    dashboard = SourceInspectorDashboard(state=state)
    dashboard.set_source_content(source_id, content, file_type=file_type)
    context["dashboard"] = dashboard
    context["target_id"] = source_id


@when(parsers.parse('requesting detailed source inspection for "{source_id}"'))
def when_requesting_detailed_source_inspection(context: dict[str, Any], source_id: str) -> None:
    dashboard: SourceInspectorDashboard = context["dashboard"]
    context["inspection"] = dashboard.get_detailed_source_inspection(source_id)


@then(
    parsers.parse(
        'the inspection result should contain source ID "{expected_id}", word count '
        "{expected_words:d}, estimated tokens {expected_tokens:d}, and file type "
        '"{expected_file_type}"'
    )
)
def then_check_inspection_result(
    context: dict[str, Any],
    expected_id: str,
    expected_words: int,
    expected_tokens: int,
    expected_file_type: str,
) -> None:
    inspection: dict[str, Any] = context["inspection"]
    assert inspection["source_id"] == expected_id
    assert inspection["word_count"] == expected_words
    assert inspection["estimated_tokens"] == expected_tokens
    assert inspection["file_type"] == expected_file_type
    assert "content" in inspection
    assert "content_preview" in inspection
    assert "char_count" in inspection


@given(
    parsers.parse(
        'a dashboard with recorded sync events for entry "{id1}" with status "{status1}" '
        'and entry "{id2}" with status "{status2}"'
    )
)
def given_dashboard_with_sync_events(
    context: dict[str, Any], id1: str, status1: str, id2: str, status2: str
) -> None:
    state = IngestionState()
    h1 = ContentHash.from_payload(id1)
    h2 = ContentHash.from_payload(id2)
    state.register_source(id1, h1, "remote_1" if status1 == "SUCCESS" else "")
    state.register_source(id2, h2, "remote_2" if status2 == "SUCCESS" else "")
    dashboard = SourceInspectorDashboard(state=state)
    dashboard.record_sync_event(id1, status1)
    dashboard.record_sync_event(id2, status2)
    context["dashboard"] = dashboard


@when("retrieving the sync history log")
def when_retrieving_sync_history_log(context: dict[str, Any]) -> None:
    dashboard: SourceInspectorDashboard = context["dashboard"]
    context["history"] = dashboard.get_sync_history()


@then("the history log should contain 2 events with matching status and timestamps")
def then_check_sync_history_log(context: dict[str, Any]) -> None:
    history: list[dict[str, Any]] = context["history"]
    assert len(history) == 2
    assert "status" in history[0]
    assert "timestamp" in history[0]
    assert "status" in history[1]


@given(
    parsers.parse(
        'a failed source entry "{source_id}" with error message "{error_msg}" '
        "and {attempts:d} sync attempt"
    )
)
def given_failed_source_entry(
    context: dict[str, Any], source_id: str, error_msg: str, attempts: int
) -> None:
    state = IngestionState()
    h = ContentHash.from_payload("failed payload")
    state.register_source(source_id, h, "")
    dashboard = SourceInspectorDashboard(state=state)
    dashboard.set_source_content(
        source_id,
        "failed payload",
        file_type="txt",
        error_message=error_msg,
        sync_attempts=attempts,
    )
    context["dashboard"] = dashboard
    context["target_id"] = source_id


@when(parsers.parse('retrying sync for entry "{source_id}"'))
def when_retrying_sync_for_entry(context: dict[str, Any], source_id: str) -> None:
    dashboard: SourceInspectorDashboard = context["dashboard"]
    context["retry_success"] = dashboard.retry_sync_entry(source_id)


@then(
    parsers.parse(
        "the single retry should succeed, sync attempts should be {expected_attempts:d}, "
        "and status should become synced"
    )
)
def then_single_retry_succeeded(context: dict[str, Any], expected_attempts: int) -> None:
    assert context["retry_success"] is True
    dashboard: SourceInspectorDashboard = context["dashboard"]
    source_id: str = context["target_id"]
    inspection = dashboard.get_detailed_source_inspection(source_id)
    assert inspection["sync_attempts"] == expected_attempts
    assert inspection["is_synced"] is True
    assert inspection["error_message"] is None


@given(
    parsers.parse(
        '3 source entries where 2 entries "{id1}" and "{id2}" are failed '
        'and 1 entry "{id3}" is synced'
    )
)
def given_mixed_failed_and_synced_entries(
    context: dict[str, Any], id1: str, id2: str, id3: str
) -> None:
    state = IngestionState()
    h1 = ContentHash.from_payload(id1)
    h2 = ContentHash.from_payload(id2)
    h3 = ContentHash.from_payload(id3)

    state.register_source(id1, h1, "")
    state.register_source(id2, h2, "")
    state.register_source(id3, h3, "remote_ok")

    dashboard = SourceInspectorDashboard(state=state)
    dashboard.set_source_content(id1, "payload 1", error_message="Error 1", sync_attempts=1)
    dashboard.set_source_content(id2, "payload 2", error_message="Error 2", sync_attempts=1)
    dashboard.set_source_content(id3, "payload 3", error_message=None, sync_attempts=1)

    context["dashboard"] = dashboard


@when("batch retrying all failed sources")
def when_batch_retrying_all_failed_sources(context: dict[str, Any]) -> None:
    dashboard: SourceInspectorDashboard = context["dashboard"]
    context["retried_count"] = dashboard.batch_retry_failed()


@then("2 failed sources should be retried and all sources in the dashboard should become synced")
def then_batch_retry_succeeded(context: dict[str, Any]) -> None:
    assert context["retried_count"] == 2
    dashboard: SourceInspectorDashboard = context["dashboard"]
    stats = dashboard.get_stats()
    assert stats.synced_sources == 3
    assert stats.pending_sources == 0


@given(
    parsers.parse('a dashboard with recorded sync events for "{source_id}" with status "{status}"')
)
def given_dashboard_with_single_event(context: dict[str, Any], source_id: str, status: str) -> None:
    state = IngestionState()
    h = ContentHash.from_payload(source_id)
    state.register_source(source_id, h, "remote_1")
    dashboard = SourceInspectorDashboard(state=state)
    dashboard.record_sync_event(source_id, status)
    context["dashboard"] = dashboard


@when("exporting the sync history to JSON")
def when_exporting_sync_history_to_json(context: dict[str, Any]) -> None:
    dashboard: SourceInspectorDashboard = context["dashboard"]
    context["exported_json"] = dashboard.export_sync_history_json()


@then("the exported string should be valid JSON containing history log entries")
def then_exported_json_valid(context: dict[str, Any]) -> None:
    exported: str = context["exported_json"]
    data = json.loads(exported)
    assert isinstance(data, list)
    assert len(data) >= 1
    assert data[0]["source_id"] == "doc_export_1"

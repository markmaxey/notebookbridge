from typing import Any

import pytest
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.domain.models import ContentHash
from notebookbridge.domain.state import IngestionState
from notebookbridge.gui.dashboard import (
    DashboardStats,
    SourceInspectorDashboard,
    SourceItemViewModel,
)

scenarios("../../features/monitoring_diagnostics/gui_dashboard.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("an IngestionState containing 2 synced sources and 1 unsynced source")
def given_ingestion_state_with_mixed_sources(context: dict[str, Any]) -> None:
    state = IngestionState()
    h1 = ContentHash.from_payload("content 1")
    h2 = ContentHash.from_payload("content 2")
    h3 = ContentHash.from_payload("content 3")

    state.register_source("doc1", h1, "remote_doc1")
    state.register_source("doc2", h2, "remote_doc2")
    state.register_source("doc3", h3, "")  # unsynced / pending

    context["state"] = state


@when("loaded into SourceInspectorDashboard")
def when_loaded_into_dashboard(context: dict[str, Any]) -> None:
    dashboard = SourceInspectorDashboard()
    dashboard.load_state(context["state"])
    context["dashboard"] = dashboard


@then("get_stats should return 3 total sources, 2 synced, and 1 pending")
def then_check_dashboard_stats(context: dict[str, Any]) -> None:
    dashboard: SourceInspectorDashboard = context["dashboard"]
    stats: DashboardStats = dashboard.get_stats()
    assert stats.total_sources == 3
    assert stats.synced_sources == 2
    assert stats.pending_sources == 1


@given(
    parsers.parse(
        'a SourceInspectorDashboard loaded with sources titled "{t1}", "{t2}", and "{t3}"'
    )
)
def given_dashboard_with_titled_sources(context: dict[str, Any], t1: str, t2: str, t3: str) -> None:
    state = IngestionState()
    state.register_source(t1, ContentHash.from_payload(t1), "remote_1")
    state.register_source(t2, ContentHash.from_payload(t2), "")  # unsynced
    state.register_source(t3, ContentHash.from_payload(t3), "remote_3")

    dashboard = SourceInspectorDashboard(state=state)
    context["dashboard"] = dashboard


@when(parsers.parse('filtering sources with status "{status}" and search query "{query}"'))
def when_filtering_sources(context: dict[str, Any], status: str, query: str) -> None:
    dashboard: SourceInspectorDashboard = context["dashboard"]
    context["filtered_items"] = dashboard.get_sources(filter_status=status, search_query=query)


@then(parsers.parse('it should return only the matching "{expected_title}" SourceItemViewModel'))
def then_matching_source_item(context: dict[str, Any], expected_title: str) -> None:
    items: list[SourceItemViewModel] = context["filtered_items"]
    assert len(items) == 1
    assert items[0].source_id == expected_title or items[0].title == expected_title


@given(parsers.parse('a dashboard loaded with a source having remote NotebookLM ID "{remote_id}"'))
def given_dashboard_with_remote_source(context: dict[str, Any], remote_id: str) -> None:
    state = IngestionState()
    h = ContentHash.from_payload("test metadata source payload")
    state.register_source("doc_metadata_test", h, remote_id)
    dashboard = SourceInspectorDashboard(state=state)
    context["dashboard"] = dashboard
    context["target_source_id"] = "doc_metadata_test"
    context["expected_remote_id"] = remote_id


@when("inspecting source details for that source ID")
def when_inspecting_source_details(context: dict[str, Any]) -> None:
    dashboard: SourceInspectorDashboard = context["dashboard"]
    source_id: str = context["target_source_id"]
    context["details"] = dashboard.get_source_details(source_id)


@then("the details dictionary should include remote ID, content hash, and timestamp")
def then_details_dictionary_valid(context: dict[str, Any]) -> None:
    details: dict[str, Any] = context["details"]
    assert details["source_id"] == context["target_source_id"]
    assert details["notebooklm_source_id"] == context["expected_remote_id"]
    assert "content_hash" in details
    assert "last_updated_at" in details

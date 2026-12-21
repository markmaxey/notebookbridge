"""BDD step definitions for Cap 42 domain state coverage and probe hygiene."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.domain.models import ContentHash
from notebookbridge.domain.state import IngestionState, _coerce_content_hash
from notebookbridge.services.validation import PreflightValidator

if TYPE_CHECKING:
    from pathlib import Path

scenarios("../../features/core_domain/cap42_domain_state_coverage.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("a validated ContentHash value object")
def given_validated_content_hash(context: dict[str, Any]) -> None:
    context["content_hash"] = ContentHash.from_payload("cap42-sample-payload")


@when("_coerce_content_hash is called with that ContentHash instance")
def when_coerce_existing_content_hash(context: dict[str, Any]) -> None:
    original: ContentHash = context["content_hash"]
    context["coerced_hash"] = _coerce_content_hash(original)


@then("the exact same ContentHash instance is returned unchanged")
def then_same_content_hash_instance(context: dict[str, Any]) -> None:
    original: ContentHash = context["content_hash"]
    coerced: ContentHash = context["coerced_hash"]
    assert coerced is original
    assert coerced == original


@given("an empty IngestionState aggregate")
def given_empty_ingestion_state(context: dict[str, Any]) -> None:
    context["state"] = IngestionState()


@when("is_synced is checked for an unregistered source identifier")
def when_check_is_synced_unregistered(context: dict[str, Any]) -> None:
    state: IngestionState = context["state"]
    context["is_synced_result"] = state.is_synced("docs/does-not-exist.md", "missing-payload")


@then("the result is False")
def then_result_is_false(context: dict[str, Any]) -> None:
    assert context["is_synced_result"] is False


@given("an IngestionState aggregate with a registered Windows-style source path")
def given_state_with_windows_source_path(context: dict[str, Any]) -> None:
    state = IngestionState()
    state.register_source(
        source_id=r"C:\docs\subdir\notes.md",
        content_hash="windows-source-payload",
        notebooklm_id="nb-win-001",
    )
    context["state"] = state


@when("membership is checked via the in operator using normalized POSIX slashes")
def when_check_membership_posix(context: dict[str, Any]) -> None:
    state: IngestionState = context["state"]
    context["membership_found"] = "C:/docs/subdir/notes.md" in state


@then("the membership check returns True")
def then_membership_returns_true(context: dict[str, Any]) -> None:
    assert context["membership_found"] is True


@then("checking an unregistered source identifier via the in operator returns False")
def then_unregistered_membership_returns_false(context: dict[str, Any]) -> None:
    state: IngestionState = context["state"]
    assert "C:/docs/subdir/unregistered.md" not in state


@given("workspace, state, and downloads paths that do not exist prior to health checking")
def given_nonexistent_probe_paths(context: dict[str, Any], tmp_path: Path) -> None:
    pre_existing_parent = tmp_path / "existing_root"
    pre_existing_parent.mkdir()
    workspace_dir = pre_existing_parent / "nested" / "workspace"
    state_dir = tmp_path / "state_root" / "state"
    downloads_dir = tmp_path / "downloads"

    created_dirs = [
        workspace_dir,
        workspace_dir.parent,
        state_dir,
        state_dir.parent,
        downloads_dir,
    ]
    for path in created_dirs:
        assert not path.exists()

    context["pre_existing_dirs"] = [tmp_path, pre_existing_parent]
    context["transient_dirs"] = created_dirs
    context["workspace_dir"] = workspace_dir
    context["state_dir"] = state_dir
    context["downloads_dir"] = downloads_dir


@when("PreflightValidator._probe_writable_paths runs its write probe")
def when_run_probe_writable_paths(context: dict[str, Any]) -> None:
    validator = PreflightValidator()
    context["probe_result"] = validator._probe_writable_paths(  # noqa: SLF001
        workspace_dir=context["workspace_dir"],
        state_dir=context["state_dir"],
        downloads_dir=context["downloads_dir"],
    )


@then("any empty directories newly created solely for probing are removed afterward")
def then_transient_dirs_removed(context: dict[str, Any]) -> None:
    assert context["probe_result"].status == "PASS"
    for path in context["transient_dirs"]:
        assert not path.exists(), f"Transient directory was not removed: {path}"


@then("pre-existing directories remain intact")
def then_pre_existing_dirs_remain(context: dict[str, Any]) -> None:
    for path in context["pre_existing_dirs"]:
        assert path.is_dir(), f"Pre-existing directory was removed: {path}"

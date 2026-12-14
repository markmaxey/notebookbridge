import json
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenarios, then, when

from notebookbridge.cli import main

scenarios("../../features/core_domain/cli_dispatcher.feature")


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given('the CLI arguments ["--help"]')
def given_args_help(context: dict[str, Any]) -> None:
    context["args"] = ["--help"]


@given("the CLI arguments []")
def given_args_empty(context: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:
    launched_form_factors: list[str] = []
    universal_app = pytest.importorskip("notebookbridge.gui.universal_app")

    def _fake_run(self: Any) -> None:
        launched_form_factors.append(self.form_factor)

    monkeypatch.setattr(universal_app.NotebookBridgeUniversalApp, "run", _fake_run)
    context["args"] = []
    context["launched_form_factors"] = launched_form_factors


@given('the CLI arguments ["test-health", "--path", ".", "--min-disk-gb", "0.001"]')
def given_args_test_health_pass(context: dict[str, Any]) -> None:
    context["args"] = ["test-health", "--path", ".", "--min-disk-gb", "0.001"]


@given('the CLI arguments ["test-health", "--min-disk-gb", "999999999.0"]')
def given_args_test_health_fail(context: dict[str, Any]) -> None:
    context["args"] = ["test-health", "--min-disk-gb", "999999999.0"]


@given('the CLI arguments ["consolidate"]')
def given_args_consolidate_default(context: dict[str, Any]) -> None:
    context["args"] = ["consolidate"]


@given("a source file containing valid document JSON")
def given_source_file_json(context: dict[str, Any], tmp_path: Path) -> None:
    source_file = tmp_path / "docs.json"
    docs_data = [
        {
            "id": "doc1",
            "title": "Title 1",
            "content": "Content line 1",
        }
    ]
    source_file.write_text(json.dumps(docs_data), encoding="utf-8")
    context["source_file"] = source_file


@given("the CLI arguments for consolidate with that source file")
def given_args_consolidate_file(context: dict[str, Any]) -> None:
    source_file: Path = context["source_file"]
    context["args"] = ["consolidate", "--source-file", str(source_file)]


@given("the CLI arguments for sync-state targeting a temporary state file")
def given_args_sync_state_inspect(context: dict[str, Any], tmp_path: Path) -> None:
    state_file = tmp_path / "state.json"
    context["args"] = ["sync-state", "--state-file", str(state_file)]


@given('the CLI arguments to register source "doc1" in a temporary state file')
def given_args_sync_state_register(context: dict[str, Any], tmp_path: Path) -> None:
    state_file = tmp_path / "state.json"
    context["args"] = [
        "sync-state",
        "--state-file",
        str(state_file),
        "--source-id",
        "doc1",
        "--notebooklm-id",
        "nlm_doc1",
    ]


@when("main() is executed")
def when_main_executed(context: dict[str, Any]) -> None:
    args: list[str] = context.get("args", [])
    exit_code = main(args)
    context["exit_code"] = exit_code


@then("the return exit code should be 0")
def then_exit_code_zero(context: dict[str, Any]) -> None:
    assert context["exit_code"] == 0
    if "launched_form_factors" in context:
        assert context["launched_form_factors"] == ["DESKTOP"]


@then("the return exit code should be 1")
def then_exit_code_one(context: dict[str, Any]) -> None:
    assert context["exit_code"] == 1

"""BDD step definitions for Epic 3.3 PyInstaller & GitHub Actions Workflow."""

import importlib.util
import tempfile
from pathlib import Path
from unittest.mock import patch

import flet as ft
from PyInstaller.utils.hooks import collect_data_files
from pytest_bdd import given, parsers, scenarios, then, when

from notebookbridge.cli import main as cli_main
from notebookbridge.gui.universal_app import run_universal_app
from notebookbridge.utils.packaging import (
    compile_binary,
    compile_executable,
    generate_pyinstaller_spec,
    get_build_options,
)

scenarios("../../features/packaging_ci/ci_pyinstaller.feature")


@given(
    parsers.parse('a target spec output path "{path}"'),
    target_fixture="context",
)
def set_target_spec_path(path: str) -> dict:
    temp_dir = Path(tempfile.mkdtemp())
    output_spec = temp_dir / path
    return {"output_path": output_spec, "spec_content": None}


@when("I generate the PyInstaller spec file")
def generate_spec(context: dict) -> None:
    output_path = context["output_path"]
    context["spec_content"] = generate_pyinstaller_spec(output_path=str(output_path))


@then("the spec file content should contain entrypoint resolution")
def verify_entrypoint_in_spec(context: dict) -> None:
    assert "entrypoint" in context["spec_content"] or "Analysis" in context["spec_content"]


@then(parsers.parse('the spec file content should include hidden imports for "{module}" modules'))
def verify_hidden_imports(context: dict, module: str) -> None:
    assert module in context["spec_content"]


@then(parsers.parse('the spec file should exist on disk at "{path}"'))
def verify_spec_exists(context: dict, path: str) -> None:
    assert context["output_path"].exists()
    assert context["output_path"].name == Path(path).name


@given("the packaging module", target_fixture="context")
def packaging_module_fixture() -> dict:
    return {"options": None, "compile_cmd": None}


@when("I request the PyInstaller build options")
def get_options(context: dict) -> None:
    context["options"] = get_build_options()


@then(parsers.parse('the build options should contain "{opt}"'))
def verify_option_included(context: dict, opt: str) -> None:
    assert opt in context["options"]


@when(parsers.parse('I request the compilation command for spec path "{spec_path}"'))
def request_compile_cmd(context: dict, spec_path: str) -> None:
    context["compile_cmd"] = compile_executable(spec_path=spec_path)
    # Also verify alias compile_binary produces identical output
    alias_cmd = compile_binary(spec_path=spec_path)
    assert context["compile_cmd"] == alias_cmd


@then(parsers.parse('the compilation command should start with "{cmd}"'))
def verify_compile_cmd_start(context: dict, cmd: str) -> None:
    assert context["compile_cmd"][0] == cmd


@then(parsers.parse('the compilation command should include "{arg}"'))
def verify_compile_cmd_arg(context: dict, arg: str) -> None:
    assert arg in context["compile_cmd"]


@given(
    parsers.parse('the GitHub Actions release workflow file "{workflow_path}"'),
    target_fixture="context",
)
def load_workflow_file(workflow_path: str) -> dict:
    path = Path(workflow_path)
    assert path.exists(), f"Workflow file {workflow_path} does not exist"
    content = path.read_text(encoding="utf-8")
    return {"path": path, "content": content}


@when("I read the workflow file")
def read_workflow(context: dict) -> None:
    assert len(context["content"]) > 0


@then(parsers.parse('the workflow should trigger on tags matching "{pattern}"'))
def verify_workflow_trigger(context: dict, pattern: str) -> None:
    assert pattern in context["content"]


@then(parsers.parse('the workflow matrix should include "{os1}", "{os2}", and "{os3}"'))
def verify_workflow_matrix(context: dict, os1: str, os2: str, os3: str) -> None:
    assert os1 in context["content"]
    assert os2 in context["content"]
    assert os3 in context["content"]


@then(parsers.parse('the workflow should run "{command}" to build executables'))
def verify_workflow_command(context: dict, command: str) -> None:
    assert command in context["content"]


@given(
    parsers.parse('the PyInstaller spec file "{spec_path}" and packaging helper'),
    target_fixture="context",
)
def load_real_spec_and_helper(spec_path: str) -> dict:
    path = Path(spec_path)
    assert path.exists(), f"Spec file {spec_path} does not exist"
    return {
        "repo_spec": path.read_text(encoding="utf-8"),
        "generated_spec": generate_pyinstaller_spec(output_path=""),
    }


@when("I inspect the PyInstaller spec data collection configuration")
def inspect_spec_datas(context: dict) -> None:
    context["flet_datas"] = collect_data_files("flet")


@then(parsers.parse('both specs should collect data files for "{pkg1}" and "{pkg2}"'))
def verify_both_specs_collect_datas(context: dict, pkg1: str, pkg2: str) -> None:
    for key in ("repo_spec", "generated_spec"):
        content = context[key]
        assert f'collect_data_files("{pkg1}")' in content
        assert f'collect_data_files("{pkg2}")' in content
        assert "flet_datas + flet_web_datas" in content


@then("Flet material and cupertino icons metadata should resolve in the local environment")
def verify_flet_icons_datas_present(context: dict) -> None:
    destinations = {dest.replace("\\", "/") for _src, dest in context["flet_datas"]}
    assert "flet/controls/material" in destinations
    assert "flet/controls/cupertino" in destinations


@given("the CLI dispatcher", target_fixture="context")
def given_cli_dispatcher() -> dict:
    return {}


@when(parsers.parse('I execute the CLI with "{cli_args}"'))
def when_execute_cli(context: dict, cli_args: str, capsys) -> None:
    exit_code = cli_main(cli_args.split())
    captured = capsys.readouterr()
    context["exit_code"] = exit_code
    context["stdout"] = captured.out
    context["stderr"] = captured.err


@then(parsers.parse("the CLI should exit with status {expected:d}"))
def then_cli_exit_code(context: dict, expected: int) -> None:
    assert context["exit_code"] == expected


@then("the GUI smoke-check should confirm VIEW_ICONS resolved")
def then_gui_smoke_output(context: dict) -> None:
    assert "GUI smoke check passed" in context["stdout"]
    assert "icons=" in context["stdout"]


@given(
    parsers.parse('an environment where "{pkg_name}" is not installed'),
    target_fixture="context",
)
def given_missing_flet_desktop(pkg_name: str) -> dict:
    return {"missing_pkg": pkg_name}


@when("run_universal_app is invoked in default desktop mode and with force_desktop")
def when_run_universal_app_default_desktop(context: dict) -> None:
    original_find_spec = importlib.util.find_spec

    def _fake_find_spec(name: str, package: str | None = None):
        if name == context["missing_pkg"]:
            return None
        return original_find_spec(name, package)

    with (
        patch("notebookbridge.gui.universal_app.sys.platform", "win32"),
        patch(
            "notebookbridge.gui.universal_app.importlib.util.find_spec",
            side_effect=_fake_find_spec,
        ),
        patch("flet.app.run") as mock_flet_run,
    ):
        run_universal_app(desktop=True)
        run_universal_app(desktop=True, force_desktop=True)
        context["flet_run_calls"] = mock_flet_run.call_args_list


@then("it should launch using web browser view instead of failing on flet-desktop install")
def then_verify_browser_fallback_for_missing_desktop(context: dict) -> None:
    calls = context["flet_run_calls"]
    assert len(calls) == 2
    _args, kwargs = calls[0]
    assert kwargs.get("view") == ft.AppView.WEB_BROWSER


@then("force_desktop should still request native desktop view")
def then_verify_force_desktop_preserved(context: dict) -> None:
    calls = context["flet_run_calls"]
    _args, kwargs = calls[1]
    assert kwargs.get("view") == ft.AppView.FLET_APP


@then(parsers.parse('the workflow should include "{snippet}" in package smoke probes'))
def verify_ci_smoke_snippet(context: dict, snippet: str) -> None:
    assert snippet in context["content"]

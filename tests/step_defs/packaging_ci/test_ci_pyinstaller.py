"""BDD step definitions for Epic 3.3 PyInstaller & GitHub Actions Workflow."""

import tempfile
from pathlib import Path

from pytest_bdd import given, parsers, scenarios, then, when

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

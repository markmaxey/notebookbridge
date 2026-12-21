"""BDD step definitions for Feature 38.4: Real-Input Playwright E2E Gates & Docs Refresh."""

from __future__ import annotations

import argparse
import ast
import re
import shlex
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.target_provider import (
    AnythingLLMProvider,
    LocalRAGProvider,
    NotebookLMTargetProvider,
)
from notebookbridge.cli import build_parser
from notebookbridge.gui.help_linker import HelpLinker, HelpTopic
from notebookbridge.gui.targets import ObsidianTargetProvider, build_target_provider

FEATURE_FILE = "../../features/packaging_ci/docs_guides_and_real_e2e.feature"
REPO_ROOT = Path(__file__).resolve().parents[3]
GUI_E2E_DIR = REPO_ROOT / "tests" / "e2e" / "gui"


def _find_js_click_bypasses(e2e_dir: Path) -> list[str]:
    """AST scan for Playwright .evaluate(...click()) forced JS click bypasses."""
    violations: list[str] = []
    for py_file in sorted(e2e_dir.glob("*.py")):
        source = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(py_file))
        violations.extend(
            f"{py_file.name}:{node.lineno}: forbidden evaluate click bypass {node.args[0].value!r}"
            for node in ast.walk(tree)
            if (
                isinstance(node, ast.Call)
                and isinstance(node.func, ast.Attribute)
                and node.func.attr == "evaluate"
                and node.args
                and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)
                and re.search(r"\bclick\s*\(", node.args[0].value)
            )
        )
    return violations


def _dotted_attr_name(node: ast.AST) -> str:
    """Return dotted attribute path for nested ast.Attribute/ast.Name expressions."""
    parts: list[str] = []
    cur = node
    while isinstance(cur, ast.Attribute):
        parts.append(cur.attr)
        cur = cur.value
    if isinstance(cur, ast.Name):
        parts.append(cur.id)
    return ".".join(reversed(parts))


def _collect_ast_details(source: str, filename: str) -> dict[str, set[Any]]:
    """Collect AST call attributes, dotted calls, names, constants, and subscript keys."""
    tree = ast.parse(source, filename=filename)
    call_attrs: set[str] = set()
    dotted_calls: set[str] = set()
    call_names: set[str] = set()
    str_constants: set[str] = set()
    int_constants: set[int] = set()
    subscript_keys: set[str] = set()

    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute):
                call_attrs.add(node.func.attr)
                dotted = _dotted_attr_name(node.func)
                if dotted:
                    dotted_calls.add(dotted)
            elif isinstance(node.func, ast.Name):
                call_names.add(node.func.id)
        elif isinstance(node, ast.Constant):
            if isinstance(node.value, str):
                str_constants.add(node.value)
            elif isinstance(node.value, int) and not isinstance(node.value, bool):
                int_constants.add(node.value)
        elif (
            isinstance(node, ast.Subscript)
            and isinstance(node.slice, ast.Constant)
            and isinstance(node.slice.value, str)
        ):
            subscript_keys.add(node.slice.value)

    return {
        "tree": {tree},
        "call_attrs": call_attrs,
        "dotted_calls": dotted_calls,
        "call_names": call_names,
        "str_constants": str_constants,
        "int_constants": int_constants,
        "subscript_keys": subscript_keys,
    }


def _extract_subparser_options(
    parser: argparse.ArgumentParser,
) -> dict[str, set[str]]:
    """Return mapping of CLI subcommand name -> set of valid option strings."""
    subparser_map: dict[str, set[str]] = {}
    for action in parser._actions:  # noqa: SLF001
        if isinstance(action, argparse._SubParsersAction):  # noqa: SLF001
            for cmd_name, subparser in action.choices.items():
                opts: set[str] = set()
                for sub_action in subparser._actions:  # noqa: SLF001
                    opts.update(sub_action.option_strings)
                subparser_map[cmd_name] = opts
    return subparser_map


def _validate_fenced_bash_cli(
    target_guide: str,
    parser: argparse.ArgumentParser,
    subparser_options: dict[str, set[str]],
) -> None:
    """Parse every fenced bash notebookbridge CLI invocation with build_parser()."""
    fenced_bash_blocks = re.findall(r"```bash\n(.*?)```", target_guide, flags=re.DOTALL)
    assert fenced_bash_blocks, "Expected bash CLI blocks in TARGET_IMPORT_EXPORT_GUIDE.md"
    parsed_commands = 0
    for block in fenced_bash_blocks:
        joined = block.replace("\\\n", " ")
        for raw_line in joined.splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            match = re.search(r"(?:uv\s+run\s+)?notebookbridge\s+(.+)$", line)
            if not match:
                continue
            tokens = shlex.split(match.group(1))
            assert tokens, f"Empty CLI command in TARGET_IMPORT_EXPORT_GUIDE.md: {line!r}"
            subcmd = tokens[0]
            assert subcmd in subparser_options, f"Unknown subcommand {subcmd!r} in {line!r}"
            try:
                ns = parser.parse_args(tokens)
            except SystemExit as exc:
                msg = f"Documented CLI command failed build_parser(): {line!r} (exit={exc.code})"
                raise AssertionError(msg) from exc
            assert ns.command == subcmd
            parsed_commands += 1
    assert parsed_commands >= 6, f"Expected >= 6 bash CLI commands, parsed {parsed_commands}"


def _validate_inline_cli_flags(
    target_guide: str,
    subparser_options: dict[str, set[str]],
) -> None:
    """Verify every inline backtick `notebookbridge <subcommand> --<flag>` is valid."""
    inline_snippets = re.findall(r"`([^`\n]*notebookbridge\s+[^`\n]+)`", target_guide)
    for snippet in inline_snippets:
        match = re.search(r"notebookbridge\s+([a-z0-9-]+)(.*)$", snippet)
        if not match:
            continue
        subcmd, rest = match.group(1), match.group(2)
        assert subcmd in subparser_options, (
            f"Unknown subcommand {subcmd!r} in inline snippet {snippet!r}"
        )
        valid_opts = subparser_options[subcmd]
        for flag in re.findall(r"--[a-z0-9-]+", rest):
            assert flag in valid_opts, (
                f"Fabricated CLI flag {flag!r} for 'notebookbridge {subcmd}' in {snippet!r}"
            )


def _validate_target_guide_cli_and_symbols(target_guide: str) -> None:
    """Verify every documented CLI command/flag parses cleanly and provider symbols exist."""
    for cls in (
        NotebookLMTargetProvider,
        ObsidianTargetProvider,
        AnythingLLMProvider,
        LocalRAGProvider,
    ):
        assert isinstance(cls, type), f"Missing target provider class: {cls}"
    assert callable(build_target_provider)

    for required_symbol in (
        "ObsidianTargetProvider",
        "AnythingLLMProvider",
        "LocalRAGProvider",
        "build_target_provider",
    ):
        assert required_symbol in target_guide, (
            f"TARGET_IMPORT_EXPORT_GUIDE.md missing symbol {required_symbol!r}"
        )

    for forbidden in (
        "AnythingLLMTargetProvider",
        "LocalRAGTargetProvider",
        "--obsidian-vault",
        "--to-anythingllm",
        "--target-endpoint",
        "--target-api-key",
        "--to-local-rag",
        "Pull into Library",
    ):
        assert forbidden not in target_guide, (
            f"TARGET_IMPORT_EXPORT_GUIDE.md contains stale/fabricated text {forbidden!r}"
        )

    parser = build_parser()
    subparser_options = _extract_subparser_options(parser)
    _validate_fenced_bash_cli(target_guide, parser, subparser_options)
    _validate_inline_cli_flags(target_guide, subparser_options)


@scenario(
    FEATURE_FILE,
    "Verify real-input Playwright screenshots and user/target import-export documentation",
)
def test_docs_guides_and_real_e2e() -> None:
    """Scenario: Verify real-input Playwright checks, HelpLinker, and documentation."""


@pytest.fixture
def ctx() -> dict[str, Any]:
    """Per-scenario context dictionary."""
    return {}


@given("the Playwright E2E helper suite, HelpLinker mappings, and repository user documentation")
def given_e2e_helpers_helplinker_and_docs(ctx: dict[str, Any]) -> None:
    """Load E2E helper/test sources, HelpLinker, and documentation files."""
    ctx["js_click_bypasses"] = _find_js_click_bypasses(GUI_E2E_DIR)
    ctx["flet_helpers_src"] = (GUI_E2E_DIR / "flet_helpers.py").read_text(encoding="utf-8")
    ctx["viewport_sweep_src"] = (GUI_E2E_DIR / "test_gui_viewport_sweep_e2e.py").read_text(
        encoding="utf-8"
    )
    ctx["uc_playwright_src"] = (GUI_E2E_DIR / "test_uc_gui_playwright_e2e.py").read_text(
        encoding="utf-8"
    )
    ctx["full_matrix_src"] = (GUI_E2E_DIR / "test_gui_full_matrix_e2e.py").read_text(
        encoding="utf-8"
    )
    ctx["browser_e2e_src"] = (GUI_E2E_DIR / "test_gui_playwright_browser_e2e.py").read_text(
        encoding="utf-8"
    )

    ctx["help_linker"] = HelpLinker(docs_dir=REPO_ROOT / "docs")
    ctx["readme"] = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    ctx["docs_readme"] = (REPO_ROOT / "docs" / "README.md").read_text(encoding="utf-8")
    ctx["user_guide"] = (REPO_ROOT / "docs" / "USER_GUIDE.md").read_text(encoding="utf-8")
    ctx["use_cases_gui"] = (REPO_ROOT / "docs" / "USE_CASES_GUI.md").read_text(encoding="utf-8")
    target_guide_path = REPO_ROOT / "docs" / "TARGET_IMPORT_EXPORT_GUIDE.md"
    ctx["target_guide_exists"] = target_guide_path.is_file()
    ctx["target_guide"] = (
        target_guide_path.read_text(encoding="utf-8") if target_guide_path.is_file() else ""
    )
    ctx["adr_0009"] = (
        REPO_ROOT / "docs" / "adr" / "0009-wsjf-feature-prioritization-matrix.md"
    ).read_text(encoding="utf-8")
    archive_wsjf_path = REPO_ROOT / "docs" / "archive" / "wsjf" / "completed-capabilities.md"
    ctx["wsjf_archive"] = (
        archive_wsjf_path.read_text(encoding="utf-8") if archive_wsjf_path.is_file() else ""
    )


@when(
    "E2E tests type real inputs, assert bounding-box containment, capture desktop/mobile "
    "screenshots, and verify documentation anchors"
)
def when_verify_e2e_helpers_and_help_anchors(ctx: dict[str, Any]) -> None:
    """Resolve HelpLinker topics, aliases, and target guide anchors."""
    linker: HelpLinker = ctx["help_linker"]
    topics_to_check: list[HelpTopic | str] = [
        HelpTopic.ADD_SYNC_SOURCES,
        HelpTopic.UPDATE_NOTEBOOK,
        HelpTopic.UC1_IMPORT_EXPORT,
        HelpTopic.SOURCE_LIBRARY,
        HelpTopic.COMPACT_NOTEBOOK,
        HelpTopic.MERGE_NOTEBOOKS,
        HelpTopic.SETTINGS_TOOLS,
        "Add & Sync Sources",
        "Update Notebook",
        "Import, Process & Export",
        "add-sync-sources",
        "update-notebook",
        "target-import-export",
        "target-notebooklm",
        "target-obsidian",
        "target-anythingllm",
        "target-local-rag",
        "Google NotebookLM",
        "Obsidian",
        "AnythingLLM",
        "Local RAG",
    ]
    resolved: dict[str, tuple[tuple[str, str], str, str]] = {}
    for topic in topics_to_check:
        key = topic.name if isinstance(topic, HelpTopic) else topic
        resolved[key] = (
            linker._resolve_target(topic),  # noqa: SLF001
            linker.get_documentation_url(topic),
            linker.get_help_markdown(topic),
        )
    ctx["resolved_topics"] = resolved


@then(
    "flet_helpers bans forced JS click bypasses and verifies real input persistence "
    "and viewport containment"
)
def then_flet_helpers_bans_js_clicks_and_verifies_real_inputs(ctx: dict[str, Any]) -> None:
    """Assert zero JS click bypasses and AST-verified Playwright input/viewport checks."""
    violations: list[str] = ctx["js_click_bypasses"]
    assert not violations, "Forced JS click bypasses found in tests/e2e/gui/:\n" + "\n".join(
        violations
    )

    helpers_src: str = ctx["flet_helpers_src"]
    helpers_ast = _collect_ast_details(helpers_src, "flet_helpers.py")
    assert "scroll_into_view_if_needed" in helpers_ast["call_attrs"]
    assert "bounding_box" in helpers_ast["call_attrs"]
    assert any(c.endswith("keyboard.type") for c in helpers_ast["dotted_calls"])
    assert "screenshot" in helpers_ast["call_attrs"]
    assert "e2e-screenshots" in helpers_ast["str_constants"]
    assert "wait_for_timeout" not in helpers_ast["call_attrs"]
    assert "sleep" not in helpers_ast["call_attrs"]

    # Verify _assert_bounding_box_in_viewport checks horizontal (x/width) and vertical (y/height)
    helpers_tree: ast.Module = next(iter(helpers_ast["tree"]))
    bbox_fn = next(
        (
            node
            for node in helpers_tree.body
            if isinstance(node, ast.FunctionDef) and node.name == "_assert_bounding_box_in_viewport"
        ),
        None,
    )
    assert bbox_fn is not None, "Missing _assert_bounding_box_in_viewport in flet_helpers.py"
    bbox_assert_keys = {
        sub.slice.value
        for node in ast.walk(bbox_fn)
        if isinstance(node, ast.Assert)
        for sub in ast.walk(node.test)
        if isinstance(sub, ast.Subscript)
        and isinstance(sub.slice, ast.Constant)
        and isinstance(sub.slice.value, str)
    }
    assert {"x", "width", "y", "height"} <= bbox_assert_keys, (
        f"_assert_bounding_box_in_viewport must assert x/width/y/height; got {bbox_assert_keys}"
    )

    viewport_ast = _collect_ast_details(ctx["viewport_sweep_src"], "test_gui_viewport_sweep_e2e.py")
    uc_ast = _collect_ast_details(ctx["uc_playwright_src"], "test_uc_gui_playwright_e2e.py")
    full_matrix_ast = _collect_ast_details(ctx["full_matrix_src"], "test_gui_full_matrix_e2e.py")

    assert {1280, 800, 375, 667} <= viewport_ast["int_constants"]
    combined_call_names = (
        helpers_ast["call_names"]
        | viewport_ast["call_names"]
        | uc_ast["call_names"]
        | full_matrix_ast["call_names"]
    )
    combined_call_attrs = (
        helpers_ast["call_attrs"]
        | viewport_ast["call_attrs"]
        | uc_ast["call_attrs"]
        | full_matrix_ast["call_attrs"]
    )
    assert "screenshot" in combined_call_attrs
    assert "_capture_viewport_screenshot" in combined_call_names
    assert all("Clear Error" not in s for s in full_matrix_ast["str_constants"]), (
        "test_gui_full_matrix_e2e.py still references legacy 'Clear Error' banner button"
    )
    assert any("Dismiss" in s for s in full_matrix_ast["str_constants"])
    assert any("Create GitHub Issue" in s for s in full_matrix_ast["str_constants"])


@then(
    "README.md, docs/USER_GUIDE.md, docs/USE_CASES_GUI.md, and docs/TARGET_IMPORT_EXPORT_GUIDE.md "
    "document the 3-screen wizard and push/pull flows for all 4 targets"
)
def then_docs_cover_wizard_and_four_targets(ctx: dict[str, Any]) -> None:
    """Assert all user and target guides reflect the 3-screen wizard and 4-target push/pull."""
    assert ctx["target_guide_exists"] is True, "docs/TARGET_IMPORT_EXPORT_GUIDE.md must exist"
    assert "TARGET_IMPORT_EXPORT_GUIDE.md" in ctx["docs_readme"], (
        "docs/README.md must link to TARGET_IMPORT_EXPORT_GUIDE.md"
    )

    target_guide: str = ctx["target_guide"]
    for heading in (
        "## Table of Contents",
        "Google NotebookLM",
        "Obsidian",
        "AnythingLLM",
        "Local RAG",
        "notebookbridge pull",
    ):
        assert heading in target_guide, f"TARGET_IMPORT_EXPORT_GUIDE.md missing {heading!r}"
    for flow_term in ("Push", "Pull", "Source Library", "Add & Sync Sources"):
        assert flow_term.lower() in target_guide.lower(), (
            f"TARGET_IMPORT_EXPORT_GUIDE.md missing {flow_term!r}"
        )
    _validate_target_guide_cli_and_symbols(target_guide)

    use_cases_gui: str = ctx["use_cases_gui"]
    assert "Step 1: Import" not in use_cases_gui or "Screen 1" in use_cases_gui
    for screen_title in (
        "Choose Sources",
        "Clean, Compact & Inspect",
        "Choose Destinations & Sync",
        "Preview & Confirm",
        "Create GitHub Issue",
    ):
        assert screen_title in use_cases_gui, f"docs/USE_CASES_GUI.md missing {screen_title!r}"

    # Ensure Step 2 / Step 3 are not orphaned below Source Library in USE_CASES_GUI.md
    add_sync_pos = use_cases_gui.find("## 2. Add & Sync Sources")
    src_lib_pos = use_cases_gui.find("## 3. Source Library")
    assert 0 <= add_sync_pos < src_lib_pos
    add_sync_section = use_cases_gui[add_sync_pos:src_lib_pos]
    for screen_title in (
        "Choose Sources",
        "Clean, Compact & Inspect",
        "Choose Destinations & Sync",
    ):
        assert screen_title in add_sync_section, (
            f"docs/USE_CASES_GUI.md Add & Sync Sources section missing {screen_title!r}"
        )

    for doc_name, content in (
        ("README.md", ctx["readme"]),
        ("docs/USER_GUIDE.md", ctx["user_guide"]),
        ("docs/USE_CASES_GUI.md", use_cases_gui),
    ):
        assert "Add & Sync Sources" in content, f"{doc_name} missing 'Add & Sync Sources'"
        assert "TARGET_IMPORT_EXPORT_GUIDE.md" in content, (
            f"{doc_name} missing link to TARGET_IMPORT_EXPORT_GUIDE.md"
        )
        for target_name in ("Google NotebookLM", "Obsidian", "AnythingLLM"):
            assert target_name in content, f"{doc_name} missing target {target_name!r}"
        assert "Local RAG" in content or "LocalRAG" in content, (
            f"{doc_name} missing Local RAG target"
        )

    # ADR 0009 stays < 100 lines and Capabilities 36-38 are marked Completed (active or archived)
    adr_lines = ctx["adr_0009"].splitlines()
    assert len(adr_lines) < 100, f"ADR 0009 must stay < 100 lines (got {len(adr_lines)})"
    wsjf_combined = f"{ctx['adr_0009']}\n{ctx.get('wsjf_archive', '')}"
    for feat_id in (
        "36.1",
        "36.2",
        "36.3",
        "36.4",
        "37.1",
        "37.2",
        "37.3",
        "38.1",
        "38.2",
        "38.3",
        "38.4",
    ):
        assert f"**{feat_id}**" in wsjf_combined, f"WSJF records missing Feature {feat_id}"
    archived_match = re.search(r"Capabilities `0`\u2013`(\d+)` \*\*Completed", ctx["adr_0009"])
    assert (archived_match and int(archived_match.group(1)) >= 38) or (
        "Planned" not in ctx["adr_0009"]
    ), "ADR 0009 / WSJF archive must mark Features 36.1-38.4 Completed"


@then("HelpLinker resolves Add & Sync Sources topics and legacy aliases without broken links")
def then_helplinker_resolves_all_topics(ctx: dict[str, Any]) -> None:
    """Assert HelpLinker resolves new wizard/target topics and legacy aliases cleanly."""
    resolved: dict[str, tuple[tuple[str, str], str, str]] = ctx["resolved_topics"]

    assert resolved["ADD_SYNC_SOURCES"][0] == ("HELP_GUI.md", "add-sync-sources")
    assert resolved["Add & Sync Sources"][0] == ("HELP_GUI.md", "add-sync-sources")
    assert resolved["add-sync-sources"][0] == ("HELP_GUI.md", "add-sync-sources")
    assert resolved["UPDATE_NOTEBOOK"][0] == ("USE_CASES_GUI.md", "update-notebook")
    assert resolved["UC1_IMPORT_EXPORT"][0] == ("USE_CASES_GUI.md", "uc1-import-export")

    for target_key in (
        "target-import-export",
        "target-notebooklm",
        "target-obsidian",
        "target-anythingllm",
        "target-local-rag",
        "Google NotebookLM",
        "Obsidian",
        "AnythingLLM",
        "Local RAG",
    ):
        doc_file, _anchor = resolved[target_key][0]
        assert doc_file == "TARGET_IMPORT_EXPORT_GUIDE.md", (
            f"Expected {target_key!r} to resolve to TARGET_IMPORT_EXPORT_GUIDE.md, got {doc_file!r}"
        )

    for topic_key, ((doc_file, anchor), url, markdown) in resolved.items():
        assert url.endswith(f"{doc_file}#{anchor}"), f"Bad URL for {topic_key}: {url}"
        assert "Documentation file not found" not in markdown, f"Missing file for {topic_key}"
        assert "No detailed documentation section found" not in markdown, (
            f"Broken anchor for {topic_key} ({doc_file}#{anchor})"
        )
        assert len(markdown.splitlines()) >= 3, f"Section too short for {topic_key}"

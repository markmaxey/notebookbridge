"""BDD step definitions for Feature 38.4: Real-Input Playwright E2E Gates & Docs Refresh."""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.gui.help_linker import HelpLinker, HelpTopic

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
    """Assert zero JS click bypasses and real Playwright input/bounding-box/screenshot checks."""
    violations: list[str] = ctx["js_click_bypasses"]
    assert not violations, "Forced JS click bypasses found in tests/e2e/gui/:\n" + "\n".join(
        violations
    )

    helpers_src: str = ctx["flet_helpers_src"]
    assert "scroll_into_view_if_needed" in helpers_src
    assert "bounding_box" in helpers_src
    assert "keyboard.type" in helpers_src
    assert "e2e-screenshots" in helpers_src
    assert "wait_for_timeout" not in helpers_src
    assert "time.sleep" not in helpers_src

    viewport_src: str = ctx["viewport_sweep_src"]
    uc_src: str = ctx["uc_playwright_src"]
    full_matrix_src: str = ctx["full_matrix_src"]
    combined_e2e = f"{helpers_src}\n{viewport_src}\n{uc_src}\n{full_matrix_src}"
    assert "1280" in viewport_src
    assert "800" in viewport_src
    assert "375" in viewport_src
    assert "667" in viewport_src
    assert "screenshot" in combined_e2e
    assert "Clear Error" not in full_matrix_src, (
        "test_gui_full_matrix_e2e.py still references legacy 'Clear Error' banner button"
    )
    assert "Dismiss" in full_matrix_src
    assert "Create GitHub Issue" in full_matrix_src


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

    # ADR 0009 reflects implemented Capabilities 36-38 while staying < 100 lines
    adr_lines = ctx["adr_0009"].splitlines()
    assert len(adr_lines) < 100, f"ADR 0009 must stay < 100 lines (got {len(adr_lines)})"
    assert "Planned" not in ctx["adr_0009"], "ADR 0009 must mark Features 36.1-38.4 Implemented"


@then("HelpLinker resolves Add & Sync Sources topics and legacy aliases without broken links")
def then_helplinker_resolves_all_topics(ctx: dict[str, Any]) -> None:
    """Assert HelpLinker resolves new wizard/target topics and legacy aliases cleanly."""
    resolved: dict[str, tuple[tuple[str, str], str, str]] = ctx["resolved_topics"]

    assert resolved["ADD_SYNC_SOURCES"][0] == ("USE_CASES_GUI.md", "add-sync-sources")
    assert resolved["Add & Sync Sources"][0] == ("USE_CASES_GUI.md", "add-sync-sources")
    assert resolved["add-sync-sources"][0] == ("USE_CASES_GUI.md", "add-sync-sources")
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

"""BDD step definitions for Feature 26.5 affinity documentation and HelpLinker hardening."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.cli import COMMAND_HANDLERS
from notebookbridge.gui.help_linker import HelpLinker, HelpTopic
from notebookbridge.gui.state import WorkspaceName

FEATURE_FILE = "../features/85_affinity_docs_semver_mermaid.feature"

PHANTOM_CLI_COMMANDS = (
    "notebooklm sync",
    "notebooklm test",
    "notebooklm export-diagnostics",
    "notebooklm gui",
    "notebooklm-gui",
    "notebooklm-ingest",
    "uv run notebooklm",
    "notebookbridge ingest",
    "notebookbridge doctor",
    "notebookbridge export-diagnostics",
)


@scenario(
    FEATURE_FILE,
    "Verifying CLI and GUI documentation covers all real subcommands and 6 workspaces "
    "with examples",
)
def test_cli_and_gui_docs_cover_real_subcommands_and_workspaces() -> None:
    pass


@scenario(
    FEATURE_FILE,
    "Verifying HelpLinker topic anchors resolve cleanly to USER_GUIDE.md sections",
)
def test_helplinker_topic_anchors_and_subsection_matching() -> None:
    pass


@pytest.fixture
def docs_context() -> dict[str, Any]:
    return {}


@given("README.md, docs/USER_GUIDE.md, and docs/ACCEPTANCE_TESTING.md")
def given_active_docs(docs_context: dict[str, Any]) -> None:
    docs_context["docs"] = {
        "README.md": Path("README.md").read_text(encoding="utf-8"),
        "docs/USER_GUIDE.md": Path("docs/USER_GUIDE.md").read_text(encoding="utf-8"),
        "docs/ACCEPTANCE_TESTING.md": Path("docs/ACCEPTANCE_TESTING.md").read_text(
            encoding="utf-8"
        ),
    }


@when(
    "auditing documented CLI commands and GUI workspaces against "
    "src/notebookbridge/cli/__init__.py and WorkspaceName"
)
def when_auditing_cli_and_workspaces(docs_context: dict[str, Any]) -> None:
    docs_context["expected_subcommands"] = list(COMMAND_HANDLERS.keys())
    docs_context["expected_workspaces"] = [ws.value for ws in WorkspaceName]


def _github_heading_slug(heading_text: str) -> str:
    cleaned = re.sub(r"<[^>]+>", "", heading_text).strip().lower()
    cleaned = re.sub(r"[^\w\s-]", "", cleaned)
    return cleaned.replace(" ", "-")


def _collect_markdown_anchors(markdown_text: str) -> set[str]:
    anchors: set[str] = set()
    slug_counts: Counter[str] = Counter()
    in_code_block = False

    for line in markdown_text.splitlines():
        if line.strip().startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block:
            continue

        for explicit_id in re.findall(
            r"""<a\s+[^>]*id\s*=\s*["']([^"']+)["']""",
            line,
            re.IGNORECASE,
        ):
            anchors.add(explicit_id.lower())

        heading_match = re.match(r"^#{1,6}\s+(.+?)\s*$", line)
        if heading_match:
            base_slug = _github_heading_slug(heading_match.group(1))
            count = slug_counts[base_slug]
            slug_counts[base_slug] += 1
            anchors.add(base_slug if count == 0 else f"{base_slug}-{count}")

    return anchors


@then(
    "all 8 real CLI subcommands and all 6 GUI workspaces should be documented "
    "by functional affinity with zero phantom commands"
)
def then_verify_subcommands_workspaces_and_no_phantoms(
    docs_context: dict[str, Any],
) -> None:
    docs: dict[str, str] = docs_context["docs"]
    subcommands: list[str] = docs_context["expected_subcommands"]
    workspaces: list[str] = docs_context["expected_workspaces"]

    assert len(subcommands) == 8
    assert len(workspaces) == 6

    for doc_name in ("README.md", "docs/USER_GUIDE.md"):
        content = docs[doc_name]
        for subcommand in subcommands:
            assert f"notebookbridge {subcommand}" in content, (
                f"{doc_name} missing CLI example for 'notebookbridge {subcommand}'"
            )

        positions: list[int] = []
        for workspace in workspaces:
            idx = content.find(workspace)
            assert idx != -1, f"{doc_name} missing workspace '{workspace}'"
            positions.append(idx)

        assert positions == sorted(positions), (
            f"{doc_name} workspaces are not organized in canonical affinity order"
        )

    for doc_name, content in docs.items():
        lowered = content.lower()
        for phantom in PHANTOM_CLI_COMMANDS:
            assert phantom not in lowered, (
                f"{doc_name} still contains phantom CLI command '{phantom}'"
            )

        valid_anchors = _collect_markdown_anchors(content)
        for target_anchor in re.findall(r"\]\(#([^)]+)\)", content):
            assert target_anchor.lower() in valid_anchors, (
                f"{doc_name} has broken internal anchor '#{target_anchor}'"
            )


@given("HelpLinker configured against the repository docs directory")
def given_repo_helplinker(docs_context: dict[str, Any], tmp_path: Path) -> None:
    docs_context["repo_linker"] = HelpLinker(docs_dir=Path("docs"))

    synthetic_docs = tmp_path / "docs"
    synthetic_docs.mkdir(parents=True, exist_ok=True)
    (synthetic_docs / "USER_GUIDE.md").write_text(
        "# User Guide\n\n"
        "## Overview\n\n"
        "### State Overview\n"
        "Distractor heading with partial token 'state'.\n\n"
        "### Sync Notes\n"
        "Distractor heading with partial token 'sync'.\n\n"
        "## State, Settings & Diagnostics\n\n"
        '<a id="state-storage"></a>\n'
        "### State Inspector & Storage\n"
        "Primary state storage guidance.\n\n"
        "```bash\n"
        "# inspect state.json file\n"
        "uv run notebookbridge sync-state --state-file state.json\n"
        "```\n\n"
        "#### Atomic Checkpoints\n"
        "Subsection details that must stay captured.\n\n"
        "### Settings & Overrides\n"
        "Sibling section that must stop capture.\n\n"
        "### Troubleshooting Sync Failures\n"
        "Full-token subset match for troubleshooting sync.\n\n"
        "## Obsidian Vault Export\n"
        "Exact slug match content.\n\n"
        "### Wikilinks\n"
        "Obsidian wikilinks subsection.\n",
        encoding="utf-8",
    )
    docs_context["synthetic_linker"] = HelpLinker(docs_dir=synthetic_docs)


@when("retrieving Markdown content and URLs for every HelpTopic enum member")
def when_retrieving_help_topics(docs_context: dict[str, Any]) -> None:
    repo_linker: HelpLinker = docs_context["repo_linker"]
    docs_context["repo_results"] = {
        topic: (
            repo_linker.get_documentation_url(topic),
            repo_linker.get_help_markdown(topic),
        )
        for topic in HelpTopic
    }

    synthetic_linker: HelpLinker = docs_context["synthetic_linker"]
    docs_context["synthetic_results"] = {
        "state": synthetic_linker.get_help_markdown(HelpTopic.STATE_STORAGE),
        "sync": synthetic_linker.get_help_markdown(HelpTopic.SYNC_ERRORS),
        "obsidian": synthetic_linker.get_help_markdown(HelpTopic.OBSIDIAN_EXPORT),
    }


@then("every HelpTopic should resolve to a non-empty affinity section in docs/USER_GUIDE.md")
def then_verify_help_topics_and_hardening(docs_context: dict[str, Any]) -> None:
    repo_results: dict[HelpTopic, tuple[str, str]] = docs_context["repo_results"]
    for topic, (url, md) in repo_results.items():
        anchor = HelpLinker.TOPIC_ANCHORS[topic]
        assert url.endswith(f"USER_GUIDE.md#{anchor}"), f"Unexpected URL for {topic}: {url}"
        assert md.strip(), f"Empty markdown for {topic}"
        assert "No detailed documentation section found" not in md, (
            f"HelpTopic {topic} did not match any section in docs/USER_GUIDE.md"
        )
        assert len(md.splitlines()) >= 3, f"Section too short for {topic}: {md}"

    synthetic_results: dict[str, str] = docs_context["synthetic_results"]
    state_md = synthetic_results["state"]
    assert "Primary state storage guidance." in state_md
    assert "Distractor heading with partial token 'state'." not in state_md
    assert "#### Atomic Checkpoints" in state_md
    assert "uv run notebookbridge sync-state" in state_md
    assert "### Settings & Overrides" not in state_md

    sync_md = synthetic_results["sync"]
    assert "Full-token subset match for troubleshooting sync." in sync_md
    assert "Distractor heading with partial token 'sync'." not in sync_md

    obsidian_md = synthetic_results["obsidian"]
    assert "Exact slug match content." in obsidian_md
    assert "### Wikilinks" in obsidian_md

"""BDD step definitions for Feature 26.5 affinity documentation and HelpLinker hardening."""

from __future__ import annotations

import importlib.util
import re
import shutil
import subprocess
import tomllib
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.cli import COMMAND_HANDLERS
from notebookbridge.gui.help_linker import HelpLinker, HelpTopic
from notebookbridge.gui.state import UseCaseDestination

FEATURE_FILE = "../../features/packaging_ci/affinity_docs_semver_mermaid.feature"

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
    "Verifying CLI and GUI documentation covers all real subcommands "
    "and 4 Use Case Destinations with examples",
)
def test_cli_and_gui_docs_cover_real_subcommands_and_workspaces() -> None:
    """Scenario 1: Verify CLI subcommands and GUI UseCaseDestinations are documented."""


@scenario(
    FEATURE_FILE,
    "Verifying HelpLinker topic anchors resolve cleanly to USER_GUIDE.md "
    "and USE_CASES_GUI.md sections",
)
def test_helplinker_topic_anchors_and_subsection_matching() -> None:
    """Scenario 2: Verify HelpLinker multi-document routing and anchor resolution."""


@scenario(
    FEATURE_FILE,
    "Validating all 3rd-party dependencies and consuming target tools are documented accurately",
)
def test_3rd_party_dependencies_and_consuming_tools_documented() -> None:
    """Scenario 3: Verify 3rd-party dependencies and target tools documentation."""


@scenario(
    FEATURE_FILE,
    "Enforcing SemVer 2.0.0 rules and CHANGELOG completeness in sync_version audit",
)
def test_semver_and_changelog_completeness_in_sync_version() -> None:
    """Scenario 4: Verify SemVer 2.0.0 validation and CHANGELOG completeness."""


@scenario(
    FEATURE_FILE,
    "Validating Capability and Feature affinity Mermaid diagrams with validate-mermaid",
)
def test_capability_feature_mermaid_atlas_and_architecture_sync() -> None:
    """Scenario 5: Verify Mermaid diagrams and architecture documentation sync."""


@pytest.fixture
def docs_context() -> dict[str, Any]:
    return {}


@given("README.md, docs/USER_GUIDE.md, docs/USE_CASES_CLI.md, and docs/USE_CASES_GUI.md")
def given_active_docs(docs_context: dict[str, Any]) -> None:
    docs_context["docs"] = {
        "README.md": Path("README.md").read_text(encoding="utf-8"),
        "docs/USER_GUIDE.md": Path("docs/USER_GUIDE.md").read_text(encoding="utf-8"),
        "docs/USE_CASES_CLI.md": Path("docs/USE_CASES_CLI.md").read_text(encoding="utf-8"),
        "docs/USE_CASES_GUI.md": Path("docs/USE_CASES_GUI.md").read_text(encoding="utf-8"),
        "docs/ACCEPTANCE_TESTING.md": Path("docs/ACCEPTANCE_TESTING.md").read_text(
            encoding="utf-8"
        ),
    }


@when(
    "auditing documented CLI commands and GUI workspaces against "
    "src/notebookbridge/cli/__init__.py and UseCaseDestination"
)
def when_auditing_cli_and_workspaces(docs_context: dict[str, Any]) -> None:
    docs_context["expected_subcommands"] = list(COMMAND_HANDLERS.keys())
    docs_context["expected_workspaces"] = [
        ws.value for ws in UseCaseDestination if ws != UseCaseDestination.UPDATE_NOTEBOOK
    ]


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
    "all 16 real CLI subcommands and all 5 GUI UseCaseDestinations should be documented "
    "in canonical order with zero phantom commands and zero broken anchors"
)
def then_verify_subcommands_workspaces_and_no_phantoms(
    docs_context: dict[str, Any],
) -> None:
    docs: dict[str, str] = docs_context["docs"]
    subcommands: list[str] = docs_context["expected_subcommands"]
    workspaces: list[str] = docs_context["expected_workspaces"]

    assert len(subcommands) == 16
    assert len(workspaces) == 5

    assert "docs/USE_CASES_GUI.md" in docs["README.md"]
    assert "docs/USE_CASES_CLI.md" in docs["README.md"]

    for doc_name in ("docs/USE_CASES_CLI.md", "docs/USER_GUIDE.md"):
        content = docs[doc_name]
        for subcommand in subcommands:
            assert f"notebookbridge {subcommand}" in content, (
                f"{doc_name} missing CLI example for 'notebookbridge {subcommand}'"
            )

    for doc_name in ("README.md", "docs/USE_CASES_GUI.md", "docs/USER_GUIDE.md"):
        content = docs[doc_name]
        section_marker = "## What You Can Do" if doc_name == "README.md" else "## Table of Contents"
        toc_idx = content.find(section_marker)
        body = content[toc_idx:] if toc_idx != -1 else content
        positions: list[int] = []
        for workspace in workspaces:
            idx = body.find(workspace)
            assert idx != -1, f"{doc_name} missing UseCaseDestination '{workspace}'"
            positions.append(idx)

        assert positions == sorted(positions), (
            f"{doc_name} UseCaseDestinations are not organized in canonical order"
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


@then(
    "every HelpTopic should resolve to a non-empty affinity section "
    "in docs/USER_GUIDE.md or docs/USE_CASES_GUI.md"
)
def then_verify_help_topics_and_hardening(docs_context: dict[str, Any]) -> None:
    repo_results: dict[HelpTopic, tuple[str, str]] = docs_context["repo_results"]
    for topic, (url, md) in repo_results.items():
        doc_file, anchor = HelpLinker.TOPIC_TARGETS[topic]
        assert url.endswith(f"{doc_file}#{anchor}"), f"Unexpected URL for {topic}: {url}"
        assert md.strip(), f"Empty markdown for {topic}"
        assert "No detailed documentation section found" not in md, (
            f"HelpTopic {topic} did not match any section in docs/USER_GUIDE.md"
        )
        assert len(md.splitlines()) >= 3, f"Section too short for {topic}: {md}"
        assert not re.search(
            r"""<a\s+[^>]*id\s*=\s*["'][^"']+["'][^>]*>\s*</a>\s*$""",
            md,
            re.IGNORECASE,
        ), f"HelpTopic {topic} ends with trailing next-section anchor tag:\n{md}"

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


EXPECTED_CONSUMING_TOOLS = (
    "Google NotebookLM",
    "AnythingLLM",
    "LocalRAG",
    "Obsidian",
    "Logseq",
)

EXPECTED_CHANGELOG_MILESTONES = (
    "1.0.0",
    "1.1.0",
    "1.2.0",
    "1.3.0",
    "1.4.0",
    "2.0.0",
    "2.1.0",
    "2.2.0",
    "2.3.0",
    "2.4.0",
    "2.5.0",
    "2.6.0",
    "2.7.0",
    "2.8.0",
    "2.9.0",
    "3.0.0",
    "3.1.0",
    "3.2.0",
    "3.3.0",
)


def _extract_dep_name(spec: str) -> str:
    match = re.match(r"^[A-Za-z0-9_.-]+", spec.strip())
    return match.group(0).lower() if match else spec.strip().lower()


def _load_sync_version_module() -> Any:
    script_path = Path("scripts/sync_version.py").resolve()
    spec = importlib.util.spec_from_file_location("sync_version", script_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@given(
    "README.md, docs/USER_GUIDE.md, pyproject.toml, and src/notebookbridge/adapters/ocr_engine.py"
)
def given_dependency_and_ocr_docs(docs_context: dict[str, Any]) -> None:
    docs_context["readme"] = Path("README.md").read_text(encoding="utf-8")
    docs_context["user_guide"] = Path("docs/USER_GUIDE.md").read_text(encoding="utf-8")
    docs_context["glossary"] = Path("GLOSSARY.md").read_text(encoding="utf-8")
    adr_path = Path("docs/adr/0009-wsjf-feature-prioritization-matrix.md")
    archive_path = Path("docs/archive/wsjf/completed-capabilities.md")
    adr_text = adr_path.read_text(encoding="utf-8")
    if archive_path.exists():
        adr_text = f"{adr_text}\n{archive_path.read_text(encoding='utf-8')}"
    docs_context["adr_0009"] = adr_text
    docs_context["ocr_engine"] = Path("src/notebookbridge/adapters/ocr_engine.py").read_text(
        encoding="utf-8"
    )
    with Path("pyproject.toml").open("rb") as fh:
        docs_context["pyproject"] = tomllib.load(fh)


@when(
    "auditing runtime dependencies, OCR preprocessing library references, "
    "and consuming target tools"
)
def when_auditing_dependencies_and_ocr(docs_context: dict[str, Any]) -> None:
    project_cfg = docs_context["pyproject"]["project"]
    runtime_deps = [_extract_dep_name(dep) for dep in project_cfg.get("dependencies", [])]
    optional_deps: list[str] = []
    for extra_deps in project_cfg.get("optional-dependencies", {}).values():
        optional_deps.extend(_extract_dep_name(dep) for dep in extra_deps)
    if "faster-whisper" not in optional_deps:
        optional_deps.append("faster-whisper")
    docs_context["all_deps"] = sorted(set(runtime_deps + optional_deps))


@then(
    "Pillow should be documented accurately without false OpenCV claims and all consuming tools "
    "and key dependencies should be listed"
)
def then_verify_pillow_and_dependency_matrix(docs_context: dict[str, Any]) -> None:
    ocr_engine: str = docs_context["ocr_engine"]
    readme: str = docs_context["readme"]
    user_guide: str = docs_context["user_guide"]
    glossary: str = docs_context["glossary"]
    adr_0009: str = docs_context["adr_0009"]
    all_deps: list[str] = docs_context["all_deps"]

    for name, content in (
        ("src/notebookbridge/adapters/ocr_engine.py", ocr_engine),
        ("docs/USER_GUIDE.md", user_guide),
    ):
        lowered = content.lower()
        assert "opencv" not in lowered, f"{name} still contains false OpenCV claim"
        assert "cv2" not in lowered, f"{name} still contains false cv2 claim"
        assert "pillow" in lowered, f"{name} must document Pillow for OCR preprocessing"

    assert "opencv" not in readme.lower(), "README.md still contains false OpenCV claim"
    assert "cv2" not in readme.lower(), "README.md still contains false cv2 claim"
    assert "docs/USER_GUIDE.md" in readme, "README.md must link to docs/USER_GUIDE.md"

    assert "pillow" in glossary.lower(), "GLOSSARY.md must document Pillow"
    assert "**2.6** | **Bundled Tesseract OCR & Pillow Engine**" in adr_0009, (
        "ADR 0009 Feature 2.6 row must reference Pillow instead of OpenCV"
    )
    assert "- **Feature 2.6: Bundled Tesseract OCR & Pillow Engine**" in adr_0009, (
        "ADR 0009 Feature 2.6 traceability heading must reference Pillow instead of OpenCV"
    )

    user_guide_lower = user_guide.lower()
    for dep in all_deps:
        assert dep in user_guide_lower, f"docs/USER_GUIDE.md missing 3rd-party dependency '{dep}'"
    for tool in EXPECTED_CONSUMING_TOOLS:
        assert tool in user_guide, f"docs/USER_GUIDE.md missing consuming target tool '{tool}'"
        assert tool in readme or (tool == "LocalRAG" and "Local RAG" in readme), (
            f"README.md missing consuming target tool '{tool}'"
        )

    for tool in EXPECTED_CONSUMING_TOOLS:
        assert tool in glossary, f"GLOSSARY.md missing consuming target tool '{tool}'"


@given("scripts/sync_version.py and CHANGELOG.md")
def given_sync_version_and_changelog(docs_context: dict[str, Any]) -> None:
    docs_context["sync_mod"] = _load_sync_version_module()
    docs_context["changelog"] = Path("CHANGELOG.md").read_text(encoding="utf-8")


@when("running SemVer 2.0.0 validation and historical changelog completeness checks")
def when_running_semver_and_changelog_checks(
    docs_context: dict[str, Any],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sync_mod = docs_context["sync_mod"]
    docs_context["has_validate_semver"] = hasattr(sync_mod, "validate_semver")

    validate_semver = sync_mod.validate_semver
    docs_context["valid_semver_results"] = {
        v: validate_semver(v)
        for v in ("3.4.0", "3.4.0-rc.1+build.42", "0.1.0", "2.0.0+20130313144700")
    }
    docs_context["invalid_semver_results"] = {
        v: validate_semver(v)
        for v in ("v3.4.0", "3.4", "03.4.0", "3.4.0.1", "3.4.0-01", "\u0663.\u0664.\u0660", "")
    }

    canonical_version = sync_mod.get_canonical_version()
    docs_context["real_repo_errors"] = sync_mod.audit_or_sync_versions(
        canonical_version, apply_fixes=False
    )

    # Set up isolated repo copy to test failure detections & CHANGELOG exclusion
    sandbox = tmp_path / "repo"
    sandbox.mkdir()
    (sandbox / "docs").mkdir()

    for ro_entry in (
        ".github",
        "src",
        "tests",
        "scripts",
        "packaging",
        "AGENTS.md",
        "LICENSE",
        "GLOSSARY.md",
        "pyproject.toml",
        "uv.lock",
    ):
        src_path = Path(ro_entry).resolve()
        if src_path.exists():
            target_path = sandbox / ro_entry
            try:
                target_path.symlink_to(src_path)
            except (OSError, NotImplementedError):
                if src_path.is_dir():
                    shutil.copytree(src_path, target_path)
                else:
                    shutil.copy2(src_path, target_path)

    for docs_ro in ("adr", "archive", "architecture", "superpowers"):
        docs_src = Path("docs", docs_ro).resolve()
        if docs_src.exists():
            target_path = sandbox / "docs" / docs_ro
            try:
                target_path.symlink_to(docs_src)
            except (OSError, NotImplementedError):
                shutil.copytree(docs_src, target_path)

    for mutable_rel in (
        "README.md",
        "CHANGELOG.md",
        "docs/README.md",
        "docs/USER_GUIDE.md",
        "docs/USER_JOURNEYS_GUI.md",
        "docs/USE_CASES_GUI.md",
        "docs/USE_CASES_CLI.md",
        "docs/USE_CASE_TRACEABILITY.md",
        "docs/TARGET_IMPORT_EXPORT_GUIDE.md",
        "docs/ACCEPTANCE_TESTING.md",
        "docs/QUICKSTART_GUI.md",
        "docs/QUICKSTART_CLI.md",
        "docs/HELP_GUI.md",
    ):
        p = Path(mutable_rel)
        if p.exists():
            shutil.copy2(p, sandbox / mutable_rel)

    monkeypatch.setattr(sync_mod, "ROOT_DIR", sandbox)

    # 1. Invalid SemVer version rejected
    docs_context["bad_semver_audit_errors"] = sync_mod.audit_or_sync_versions(
        "v3.4.0", apply_fixes=False
    )

    # 2. Missing milestone in CHANGELOG.md flagged
    original_changelog = (sandbox / "CHANGELOG.md").read_text(encoding="utf-8")
    (sandbox / "CHANGELOG.md").write_text(
        original_changelog.replace("## [1.1.0]", "## [0.9.0]"), encoding="utf-8"
    )
    docs_context["missing_milestone_errors"] = sync_mod.audit_or_sync_versions(
        canonical_version, apply_fixes=False
    )
    # Restore CHANGELOG.md, add historical phantom command to CHANGELOG.md (must be excluded)
    (sandbox / "CHANGELOG.md").write_text(
        original_changelog + "\n- Historical note: `notebooklm sync` `[missing](bad.md)`\n",
        encoding="utf-8",
    )
    docs_context["changelog_exclusion_errors"] = sync_mod.audit_or_sync_versions(
        canonical_version, apply_fixes=False
    )

    # 3. Phantom CLI command in active doc flagged
    original_guide = (sandbox / "docs" / "USER_GUIDE.md").read_text(encoding="utf-8")
    (sandbox / "docs" / "USER_GUIDE.md").write_text(
        original_guide + "\nRun `notebookbridge doctor` for checks.\n", encoding="utf-8"
    )
    docs_context["phantom_cli_errors"] = sync_mod.audit_or_sync_versions(
        canonical_version, apply_fixes=False
    )

    # 4. Broken relative link in active doc flagged
    (sandbox / "docs" / "USER_GUIDE.md").write_text(
        original_guide + "\nSee [Broken Link](nonexistent/file.md).\n", encoding="utf-8"
    )
    docs_context["broken_link_errors"] = sync_mod.audit_or_sync_versions(
        canonical_version, apply_fixes=False
    )

    # 5. Broken relative link with back-ticked inline-code label in active doc flagged
    (sandbox / "docs" / "USER_GUIDE.md").write_text(
        original_guide + "\nSee [`BrokenSymbol`](docs/missing.md).\n", encoding="utf-8"
    )
    docs_context["broken_inline_code_link_errors"] = sync_mod.audit_or_sync_versions(
        canonical_version, apply_fixes=False
    )


@then(
    "sync_version.py should accept valid SemVer 2.0.0 strings, reject malformed versions, "
    "and verify all release milestones exist in CHANGELOG.md"
)
def then_verify_semver_and_changelog_audit(docs_context: dict[str, Any]) -> None:
    assert docs_context["has_validate_semver"], "scripts/sync_version.py missing validate_semver"

    for ver, valid in docs_context["valid_semver_results"].items():
        assert valid is True, f"Expected valid SemVer 2.0.0 for '{ver}'"

    for ver, valid in docs_context["invalid_semver_results"].items():
        assert valid is False, f"Expected invalid SemVer 2.0.0 for '{ver}'"

    changelog: str = docs_context["changelog"]
    for milestone in EXPECTED_CHANGELOG_MILESTONES:
        assert f"## [{milestone}]" in changelog, (
            f"CHANGELOG.md missing milestone section '## [{milestone}]'"
        )

    assert docs_context["real_repo_errors"] == [], (
        f"sync_version.py reported errors on repository: {docs_context['real_repo_errors']}"
    )
    assert docs_context["bad_semver_audit_errors"], "Invalid SemVer must fail audit"
    assert any("1.1.0" in err for err in docs_context["missing_milestone_errors"]), (
        "Missing 1.1.0 milestone in CHANGELOG.md must be flagged"
    )
    assert docs_context["changelog_exclusion_errors"] == [], (
        "Historical CHANGELOG.md entries must be excluded from active-doc phantom/link scans"
    )
    assert any("notebookbridge doctor" in err for err in docs_context["phantom_cli_errors"]), (
        "Phantom CLI command in active doc must be flagged"
    )
    assert any("nonexistent/file.md" in err for err in docs_context["broken_link_errors"]), (
        "Broken relative link in active doc must be flagged"
    )
    assert any(
        "docs/missing.md" in err for err in docs_context["broken_inline_code_link_errors"]
    ), "Broken relative link with inline-code label in active doc must be flagged"


EXPECTED_ARCHITECTURE_FILES = (
    "1_Project_Overview.md",
    "2_Architecture_Overview.md",
    "3_Workflow_Overview.md",
    "4_Logical_View.md",
    "5_Process_View.md",
    "6_Development_View.md",
    "7_Physical_View.md",
    "8_Scenarios_View.md",
)

MERMAID_BLOCK_RE = re.compile(r"```mermaid\s*\n(.*?)```", re.DOTALL)


@given("docs/architecture/*.md including the Capability-to-Feature affinity Mermaid atlas")
def given_architecture_docs(docs_context: dict[str, Any]) -> None:
    arch_dir = Path("docs/architecture")
    arch_paths = sorted(arch_dir.glob("*.md"))
    docs_context["arch_paths"] = arch_paths
    docs_context["arch_contents"] = {
        path.name: path.read_text(encoding="utf-8") for path in arch_paths
    }


@when("running validate-mermaid across all architecture Markdown files")
def when_running_validate_mermaid(docs_context: dict[str, Any]) -> None:
    arch_paths: list[Path] = docs_context["arch_paths"]
    validate_bin = shutil.which("validate-mermaid")
    docs_context["validate_mermaid_bin"] = validate_bin
    if validate_bin is not None:
        result = subprocess.run(  # noqa: S603
            [validate_bin, *(str(p) for p in arch_paths)],
            capture_output=True,
            text=True,
            check=False,
        )
        docs_context["validate_mermaid_returncode"] = result.returncode
        docs_context["validate_mermaid_output"] = (result.stdout + "\n" + result.stderr).strip()


def _assert_clean_architecture_content(filename: str, content: str) -> None:
    lowered = content.lower()
    assert "src/notebooklm" not in lowered, (
        f"docs/architecture/{filename} still contains legacy 'src/notebooklm' path"
    )
    assert not re.search(r"\bnotebooklm\.(?!google\.com\b)[a-z_]+", lowered), (
        f"docs/architecture/{filename} still contains legacy 'notebooklm.*' module reference"
    )
    assert not re.search(r"\bnotebooklm\s+(?:sync|test|gui|auth|ingest|doctor)\b", lowered), (
        f"docs/architecture/{filename} still contains legacy 'notebooklm <cmd>' CLI string"
    )
    assert "opencv" not in lowered, (
        f"docs/architecture/{filename} still contains stale OpenCV claim"
    )
    assert "cv2" not in lowered, f"docs/architecture/{filename} still contains stale cv2 claim"


def _validate_mermaid_blocks(
    filename: str,
    content: str,
    expected_workspaces: list[str],
) -> bool:
    atlas_found = False
    for idx, block in enumerate(MERMAID_BLOCK_RE.findall(content), start=1):
        assert block.strip(), f"Empty mermaid block #{idx} in docs/architecture/{filename}"
        for edge_label in re.findall(r"--[.-]*>\|([^|]+)\|", block):
            assert '"' not in edge_label, (
                f"Quotes forbidden inside pipe-delimited edge label in {filename}: {edge_label!r}"
            )
        for subgraph_line in re.findall(r"^\s*subgraph\s+(.+)$", block, flags=re.MULTILINE):
            sub_expr = subgraph_line.strip()
            if any(ch in sub_expr for ch in (" ", "&", "/", ",")):
                assert re.match(r'^[A-Za-z0-9_]+\s*\["[^"]+"\]$', sub_expr), (
                    f"Multi-word/special subgraph in {filename} must use explicit ID and "
                    f'quoted label (subgraph SubId["Label"]): {sub_expr!r}'
                )
        if all(ws in block for ws in expected_workspaces):
            atlas_found = True
    return atlas_found


@then(
    "every Mermaid diagram should parse with zero syntax errors and zero legacy "
    "src/notebooklm references"
)
def then_verify_mermaid_and_architecture_sync(docs_context: dict[str, Any]) -> None:
    arch_contents: dict[str, str] = docs_context["arch_contents"]

    for expected_name in EXPECTED_ARCHITECTURE_FILES:
        assert expected_name in arch_contents, (
            f"Missing required architecture document: docs/architecture/{expected_name}"
        )

    if docs_context.get("validate_mermaid_bin") is not None:
        assert docs_context["validate_mermaid_returncode"] == 0, (
            f"validate-mermaid failed:\n{docs_context.get('validate_mermaid_output', '')}"
        )

    expected_workspaces = [
        ws.value for ws in UseCaseDestination if ws != UseCaseDestination.UPDATE_NOTEBOOK
    ]
    atlas_found = False
    for filename, content in arch_contents.items():
        _assert_clean_architecture_content(filename, content)
        if _validate_mermaid_blocks(filename, content, expected_workspaces):
            atlas_found = True

    assert atlas_found, (
        "Capability-to-Feature affinity Mermaid atlas covering all 4 UseCaseDestination "
        f"affinities ({expected_workspaces}) not found in docs/architecture/*.md"
    )

    overview = arch_contents["1_Project_Overview.md"]
    for implemented_marker in ("auth", "targets.py", "sbom.py"):
        assert implemented_marker in overview, (
            f"1_Project_Overview.md missing '{implemented_marker}'"
        )
    for line in overview.splitlines():
        if any(token in line for token in ("targets.py", "sbom.py", "auth ", "`auth`")):
            assert "[Planned" not in line, (
                f"1_Project_Overview.md still marks Wave 1 implemented item as [Planned]: {line}"
            )

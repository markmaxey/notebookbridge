"""BDD step definitions for Feature 32.5: Use-Case Documentation, Mermaid Diagrams & HelpLinker."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

import pytest
from pytest_bdd import given, scenario, then, when
from scripts.verify_docs_integrity import audit_mermaid_syntax

from notebookbridge.gui.config import AppConfigStore
from notebookbridge.gui.help_linker import HelpLinker, HelpTopic
from notebookbridge.gui.state import UseCaseDestination
from notebookbridge.gui.universal_app import NotebookBridgeUniversalApp

FEATURE_FILE = "../../features/packaging_ci/use_case_docs_and_diagrams.feature"
REPO_ROOT = Path(__file__).resolve().parents[3]


@pytest.fixture
def docs_context() -> dict[str, Any]:
    """Per-scenario context dictionary."""
    return {}


@scenario(
    FEATURE_FILE,
    "Separate GUI and CLI use-case guides include Mermaid flow diagrams and parameter sequences",
)
def test_separate_gui_and_cli_use_case_guides() -> None:
    """Scenario 1: Verify slim README and diagrammed GUI/CLI use-case guides."""


@scenario(
    FEATURE_FILE,
    "Traceability matrix and relationship diagram map every Capability to driving use cases",
)
def test_traceability_matrix_and_relationship_diagram() -> None:
    """Scenario 2: Verify Cap 0-32 traceability and GUI HelpLinker anchor resolution."""


@given("root README.md, docs/USE_CASES_GUI.md, and docs/USE_CASES_CLI.md")
def given_root_readme_and_use_case_guides(docs_context: dict[str, Any]) -> None:
    """Load root README and dedicated GUI/CLI use-case guides."""
    docs_context["readme"] = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    docs_context["gui_guide"] = (REPO_ROOT / "docs" / "USE_CASES_GUI.md").read_text(
        encoding="utf-8"
    )
    docs_context["cli_guide"] = (REPO_ROOT / "docs" / "USE_CASES_CLI.md").read_text(
        encoding="utf-8"
    )


@when("running documentation integrity and Mermaid syntax validation")
def when_running_documentation_integrity_and_mermaid_validation(
    docs_context: dict[str, Any],
) -> None:
    """Execute offline Mermaid syntax audit and validate-mermaid CLI if available."""
    docs_context["mermaid_errors"] = audit_mermaid_syntax(REPO_ROOT)
    validate_bin = shutil.which("validate-mermaid")
    if validate_bin is not None:
        targets = [
            str(REPO_ROOT / "docs" / "USE_CASES_GUI.md"),
            str(REPO_ROOT / "docs" / "USE_CASES_CLI.md"),
            str(REPO_ROOT / "docs" / "USE_CASE_TRACEABILITY.md"),
        ]
        proc = subprocess.run(  # noqa: S603
            [validate_bin, *targets],
            capture_output=True,
            text=True,
            check=False,
        )
        docs_context["validate_mermaid_rc"] = proc.returncode
        docs_context["validate_mermaid_out"] = (proc.stdout + "\n" + proc.stderr).strip()


@then(
    "root README.md remains high-level linking into docs/, and both use-case guides "
    "render valid Mermaid flow/sequence diagrams, parameter tables, and links to Tier 1 "
    "E2E .feature specs"
)
def then_verify_readme_and_use_case_guides(docs_context: dict[str, Any]) -> None:
    """Assert README stays concise and both guides include Mermaid diagrams, tables, and links."""
    readme: str = docs_context["readme"]
    assert len(readme.splitlines()) < 260
    for target in (
        "docs/USE_CASES_GUI.md",
        "docs/USE_CASES_CLI.md",
        "docs/QUICKSTART_GUI.md",
        "docs/QUICKSTART_CLI.md",
    ):
        assert target in readme, f"README.md missing link to {target}"

    assert not docs_context["mermaid_errors"], (
        f"Mermaid syntax errors detected: {docs_context['mermaid_errors']}"
    )
    if "validate_mermaid_rc" in docs_context:
        assert docs_context["validate_mermaid_rc"] == 0, docs_context["validate_mermaid_out"]

    for doc_name, content in (
        ("docs/USE_CASES_GUI.md", docs_context["gui_guide"]),
        ("docs/USE_CASES_CLI.md", docs_context["cli_guide"]),
    ):
        assert "```mermaid" in content, f"{doc_name} missing Mermaid diagram"
        assert "| :---" in content or "| ---" in content, f"{doc_name} missing parameter table"
        for feature_name in (
            "uc_import_process_export_e2e.feature",
            "uc_compact_notebook_e2e.feature",
            "uc_merge_notebooks_e2e.feature",
            "uc_settings_tools_e2e.feature",
        ):
            assert feature_name in content, f"{doc_name} missing Tier 1 E2E link to {feature_name}"


@given("docs/USE_CASE_TRACEABILITY.md and GUI HelpLinker topic mappings")
def given_use_case_traceability_and_help_linker(
    docs_context: dict[str, Any],
    tmp_path: Path,
) -> None:
    """Load traceability matrix, HelpLinker, and live UniversalApp guide dispatcher."""
    docs_context["traceability"] = (REPO_ROOT / "docs" / "USE_CASE_TRACEABILITY.md").read_text(
        encoding="utf-8"
    )
    docs_context["help_linker"] = HelpLinker(docs_dir=REPO_ROOT / "docs")
    docs_context["tmp_path"] = tmp_path


@when("verifying Capability 0-32 traceability and GUI guide button anchors")
def when_verifying_capability_traceability_and_button_anchors(
    docs_context: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Collect HelpLinker outputs for every HelpTopic and every GUI [? Guide] context."""
    help_linker: HelpLinker = docs_context["help_linker"]
    docs_context["topic_outputs"] = {
        topic: (
            help_linker.get_documentation_url(topic),
            help_linker.get_help_markdown(topic),
        )
        for topic in HelpTopic
    }

    opened_urls: list[str] = []
    tmp_path: Path = docs_context["tmp_path"]
    store = AppConfigStore(tmp_path / "config.json")
    cfg = store.load()
    cfg.setup_completed = True
    cfg.profile_name = "Docs Guide Probe"
    store.save(cfg)

    app = NotebookBridgeUniversalApp(form_factor="DESKTOP", config_store=store)

    def _capture_open(self: HelpLinker, topic: HelpTopic | str) -> bool:
        opened_urls.append(self.get_documentation_url(topic))
        return True

    monkeypatch.setattr(HelpLinker, "open_help_in_browser", _capture_open)
    for dest in (
        UseCaseDestination.IMPORT_PROCESS_EXPORT.value,
        UseCaseDestination.COMPACT_NOTEBOOK.value,
        UseCaseDestination.MERGE_NOTEBOOKS.value,
    ):
        app.navigate_to_view(dest, force=True)
        app.open_contextual_guide()

    for section in ("setup", "activity", "diagnostics", "unknown"):
        app.navigate_to_view(UseCaseDestination.SETTINGS_TOOLS.value, section=section, force=True)
        app.open_contextual_guide()

    docs_context["opened_guide_urls"] = opened_urls


@then(
    'every Capability maps cleanly to its driving use cases and every GUI "[? Guide]" '
    "anchor resolves to a valid documentation section"
)
def then_verify_capability_mapping_and_gui_anchors(docs_context: dict[str, Any]) -> None:
    """Verify Cap 0-32 table entries and non-empty HelpLinker sections across docs."""
    traceability: str = docs_context["traceability"]
    assert "```mermaid" in traceability, "USE_CASE_TRACEABILITY.md missing Mermaid diagram"
    for cap_num in range(33):
        assert f"**Cap {cap_num}**" in traceability, (
            f"USE_CASE_TRACEABILITY.md missing mapping row for Cap {cap_num}"
        )

    topic_outputs: dict[HelpTopic, tuple[str, str]] = docs_context["topic_outputs"]
    for topic, (url, markdown) in topic_outputs.items():
        expected_doc, expected_anchor = HelpLinker.TOPIC_TARGETS[topic]
        assert url.endswith(f"{expected_doc}#{expected_anchor}"), (
            f"Unexpected URL for {topic}: {url}"
        )
        assert "Documentation file not found" not in markdown
        assert "Error reading documentation file" not in markdown
        assert "No detailed documentation section found" not in markdown, (
            f"Topic {topic} failed to resolve section in {expected_doc}"
        )
        assert len(markdown.splitlines()) >= 3, f"Section too short for {topic}"

    opened_urls: list[str] = docs_context["opened_guide_urls"]
    assert len(opened_urls) == 7
    for url in opened_urls:
        doc_part, anchor_part = url.split("#", 1)
        if doc_part.startswith("file://"):
            parsed_path = unquote(urlparse(doc_part).path)
            if parsed_path.startswith("/") and len(parsed_path) > 2 and parsed_path[2] == ":":
                parsed_path = parsed_path[1:]
            doc_path = Path(parsed_path)
        else:
            doc_path = REPO_ROOT / doc_part
        assert doc_path.exists(), f"Guide URL target missing: {doc_path}"
        doc_text = doc_path.read_text(encoding="utf-8")
        assert re.search(rf'id=["\']{re.escape(anchor_part)}["\']', doc_text) or (
            anchor_part in doc_text.lower()
        ), f"Anchor '{anchor_part}' missing in {doc_part}"

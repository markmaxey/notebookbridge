"""BDD step definitions for Cap 41.1 Journey Coverage Gate and Glossary alignment."""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

FEATURE_FILE = "../../features/core_domain/cap41_journey_coverage_gate.feature"
ROOT_DIR = Path(__file__).resolve().parents[3]
SCRIPT_PATH = ROOT_DIR / "scripts" / "verify_journey_coverage.py"
CATALOG_PATH = ROOT_DIR / "docs" / "USER_JOURNEYS_GUI.md"
TRACEABILITY_PATH = ROOT_DIR / "docs" / "USE_CASE_TRACEABILITY.md"

CANONICAL_WORKFLOW_NAMES: tuple[str, ...] = (
    "Add & Sync Sources",
    "Source Library",
    "Compact a Notebook",
    "Merge Notebooks",
    "Settings & Tools",
)

LEGACY_LABEL_RE = re.compile(r"\b(?:UC-\d+[a-z]?|ST-\d+)\b|Update Notebook")


def _run_gate(args: list[str], *, cp1252: bool = True) -> subprocess.CompletedProcess[bytes]:
    env = os.environ.copy()
    if cp1252:
        env["PYTHONIOENCODING"] = "cp1252"
    return subprocess.run(  # noqa: S603
        [sys.executable, str(SCRIPT_PATH), *args],
        cwd=ROOT_DIR,
        env=env,
        capture_output=True,
        check=False,
    )


def _assert_ascii(data: bytes) -> str:
    return data.decode("ascii")


@scenario(
    FEATURE_FILE,
    "Validate canonical journey IDs and 1:1 @journey tag bindings under cp1252",
)
def test_validate_canonical_journey_ids_under_cp1252() -> None:
    """Verify live --allow-planned mode and strict synthetic catalog mode under cp1252."""


@scenario(
    FEATURE_FILE,
    "Reject missing, duplicate, malformed, or orphaned journey IDs",
)
def test_reject_invalid_journey_catalog_and_tags() -> None:
    """Verify malformed, duplicate, unmapped, missing @issue, and orphan tags fail."""


@scenario(
    FEATURE_FILE,
    "Align USE_CASE_TRACEABILITY.md to Glossary Primary Workflow names",
)
def test_align_use_case_traceability_to_glossary() -> None:
    """Verify USE_CASE_TRACEABILITY.md uses Glossary workflow names outside retired aliases."""


@pytest.fixture
def gate_ctx(tmp_path: Path) -> dict[str, Any]:
    return {"tmp_path": tmp_path}


@given("docs/USER_JOURNEYS_GUI.md defines journeys using the <WORKFLOW>-<CLASS><N> schema")
def given_live_catalog(gate_ctx: dict[str, Any]) -> None:
    text = CATALOG_PATH.read_text(encoding="utf-8")
    assert "ADD-H1" in text
    assert "SET-R1" in text
    gate_ctx["catalog_path"] = CATALOG_PATH


@when("scripts/verify_journey_coverage.py runs with PYTHONIOENCODING=cp1252")
def when_run_gate_cp1252(gate_ctx: dict[str, Any]) -> None:
    tmp_path: Path = gate_ctx["tmp_path"]
    # Live repo check with --allow-planned until Task 15 backfills all 38 @journey:* tags.
    live_res = _run_gate(["--allow-planned"], cp1252=True)
    gate_ctx["live_res"] = live_res

    # Strict synthetic catalog + features check to verify 1:1 binding and R @issue:<N> logic.
    syn_catalog = tmp_path / "USER_JOURNEYS_GUI.md"
    syn_catalog.write_text(
        "# Synthetic Catalog\n"
        "## 4. Canonical Journey Catalog\n"
        "| Journey ID | Title | Dim | Tier |\n"
        "| :--- | :--- | :---: | :---: |\n"
        "| `ADD-H1` | Happy path | Happy | T1 |\n"
        "| `ADD-R1` | Regression (`#16`) | 3-5 | T1 |\n"
        "| `SET-H1` | Settings happy path | Happy | T1 |\n",
        encoding="utf-8",
    )
    syn_features = tmp_path / "features"
    syn_features.mkdir(parents=True, exist_ok=True)
    (syn_features / "sample.feature").write_text(
        "Feature: Sample\n"
        "  @journey:ADD-H1\n"
        "  Scenario: Add happy path\n"
        "    Given a folder\n"
        "    Then it syncs\n"
        "\n"
        "  @journey:ADD-R1 @issue:16\n"
        "  Scenario: Regression 16\n"
        "    Given a legacy doc\n"
        "    Then it skips cleanly\n"
        "\n"
        "  @journey:SET-H1\n"
        "  Scenario: Settings happy path\n"
        "    Given default config\n"
        "    Then it saves\n",
        encoding="utf-8",
    )
    strict_res = _run_gate(
        ["--catalog", str(syn_catalog), "--features-dir", str(syn_features)],
        cp1252=True,
    )
    gate_ctx["strict_res"] = strict_res


@then("every catalog journey maps to at least one @journey:<ID> pytest-bdd scenario")
def then_catalog_journeys_mapped(gate_ctx: dict[str, Any]) -> None:
    strict_res: subprocess.CompletedProcess[bytes] = gate_ctx["strict_res"]
    stdout = _assert_ascii(strict_res.stdout)
    stderr = _assert_ascii(strict_res.stderr)
    assert strict_res.returncode == 0, f"strict mode failed: {stdout}\n{stderr}"


@then("every regression row (class R) carries an @issue:<N> tag")
def then_regression_rows_have_issue(gate_ctx: dict[str, Any]) -> None:
    strict_res: subprocess.CompletedProcess[bytes] = gate_ctx["strict_res"]
    assert strict_res.returncode == 0
    stdout = _assert_ascii(strict_res.stdout)
    assert "[OK]" in stdout


@then("output is ASCII-only with exit code 0")
def then_ascii_exit_zero(gate_ctx: dict[str, Any]) -> None:
    live_res: subprocess.CompletedProcess[bytes] = gate_ctx["live_res"]
    live_out = _assert_ascii(live_res.stdout)
    live_err = _assert_ascii(live_res.stderr)
    assert live_res.returncode == 0, f"live --allow-planned failed: {live_out}\n{live_err}"
    assert "[OK]" in live_out


@given(
    "a test catalog with a malformed ID, a duplicate ID, an unmapped journey, "
    "or an orphan @journey tag"
)
def given_invalid_cases(gate_ctx: dict[str, Any]) -> None:
    tmp_path: Path = gate_ctx["tmp_path"]
    cases: dict[str, tuple[str, str, str]] = {
        "malformed": (
            "| `ADD-Z1` | Bad class | Happy | T1 |\n| `ADD-H0` | Zero index | Happy | T1 |\n",
            "Feature: Empty\n  Scenario: None\n    Given x\n",
            "malformed",
        ),
        "duplicate": (
            "| `ADD-H1` | First | Happy | T1 |\n| `ADD-H1` | Second | Happy | T1 |\n",
            "Feature: Dup\n  @journey:ADD-H1\n  Scenario: One\n    Given x\n",
            "duplicate",
        ),
        "unmapped": (
            "| `ADD-H1` | First | Happy | T1 |\n| `LIB-H1` | Missing | Happy | T1 |\n",
            "Feature: Unmapped\n  @journey:ADD-H1\n  Scenario: One\n    Given x\n",
            "LIB-H1",
        ),
        "missing_issue": (
            "| `ADD-R1` | Regression | 3 | T1 |\n",
            "Feature: Reg\n  @journey:ADD-R1\n  Scenario: No issue tag\n    Given x\n",
            "@issue:",
        ),
        "orphan": (
            "| `ADD-H1` | First | Happy | T1 |\n",
            (
                "Feature: Orphan\n"
                "  @journey:ADD-H1\n"
                "  Scenario: One\n"
                "    Given x\n"
                "  @journey:NAV-E9\n"
                "  Scenario: Orphan\n"
                "    Given y\n"
            ),
            "NAV-E9",
        ),
    }
    prepared: dict[str, tuple[Path, Path, str]] = {}
    for name, (catalog_rows, feature_text, needle) in cases.items():
        case_dir = tmp_path / f"case_{name}"
        feat_dir = case_dir / "features"
        feat_dir.mkdir(parents=True, exist_ok=True)
        cat_file = case_dir / "USER_JOURNEYS_GUI.md"
        cat_file.write_text(
            "## 4. Canonical Journey Catalog\n"
            "| Journey ID | Title | Dim | Tier |\n"
            "| :--- | :--- | :---: | :---: |\n"
            f"{catalog_rows}",
            encoding="utf-8",
        )
        (feat_dir / "test.feature").write_text(feature_text, encoding="utf-8")
        prepared[name] = (cat_file, feat_dir, needle)
    gate_ctx["invalid_cases"] = prepared


@when("scripts/verify_journey_coverage.py executes")
def when_execute_invalid_cases(gate_ctx: dict[str, Any]) -> None:
    results: dict[str, tuple[subprocess.CompletedProcess[bytes], str]] = {}
    for name, (cat_file, feat_dir, needle) in gate_ctx["invalid_cases"].items():
        res = _run_gate(["--catalog", str(cat_file), "--features-dir", str(feat_dir)], cp1252=True)
        results[name] = (res, needle)
    gate_ctx["invalid_results"] = results


@then("it exits non-zero with actionable ASCII-only diagnostics")
def then_nonzero_ascii_diagnostics(gate_ctx: dict[str, Any]) -> None:
    for name, (res, needle) in gate_ctx["invalid_results"].items():
        assert res.returncode != 0, f"Case {name!r} unexpectedly exited 0"
        stdout = _assert_ascii(res.stdout)
        stderr = _assert_ascii(res.stderr)
        combined = f"{stdout}\n{stderr}"
        assert "[FAIL]" in combined, f"Case {name!r} missing [FAIL] marker: {combined}"
        assert needle.lower() in combined.lower(), (
            f"Case {name!r} missing expected diagnostic {needle!r}: {combined}"
        )


@given("docs/USE_CASE_TRACEABILITY.md is checked against GLOSSARY.md")
def given_traceability_doc(gate_ctx: dict[str, Any]) -> None:
    text = TRACEABILITY_PATH.read_text(encoding="utf-8")
    gate_ctx["traceability_text"] = text


@then(
    "all active workflow rows use Add & Sync Sources, Source Library, "
    "Compact a Notebook, Merge Notebooks, and Settings & Tools"
)
def then_active_rows_use_glossary_names(gate_ctx: dict[str, Any]) -> None:
    text: str = gate_ctx["traceability_text"]
    for workflow in CANONICAL_WORKFLOW_NAMES:
        assert workflow in text, f"Missing canonical workflow name {workflow!r}"


@then("legacy UC-*, ST-*, and Update Notebook labels appear only in the retired alias note")
def then_legacy_labels_isolated(gate_ctx: dict[str, Any]) -> None:
    text: str = gate_ctx["traceability_text"]
    marker = "## Retired Legacy Aliases"
    assert marker in text, f"Missing {marker!r} section in docs/USE_CASE_TRACEABILITY.md"
    active_part, retired_part = text.split(marker, maxsplit=1)
    assert retired_part.strip(), "Retired Legacy Aliases section must not be empty"
    # Strip markdown heading anchor references if any, then forbid legacy tokens in active body.
    matches = [
        (idx, line, LEGACY_LABEL_RE.findall(line))
        for idx, line in enumerate(active_part.splitlines(), start=1)
        if LEGACY_LABEL_RE.search(line)
    ]
    assert not matches, f"Found legacy labels outside retired alias note: {matches}"

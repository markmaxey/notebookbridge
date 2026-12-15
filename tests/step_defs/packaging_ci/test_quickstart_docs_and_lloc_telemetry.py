"""BDD step definitions for Feature 31.3: User-First Docs and LLOC Telemetry."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from pytest_bdd import given, scenario, then, when
from scripts.measure_lloc import (
    check_docs,
    count_file_lloc,
    measure_repo_lloc,
    update_docs,
)

FEATURE_FILE = "../../features/packaging_ci/quickstart_docs_and_lloc_telemetry.feature"


@scenario(
    FEATURE_FILE,
    "Measuring Python LLOC separately for source, tests, and scripts "
    "ignoring whitespace and docstrings",
)
def test_measuring_python_lloc_separately() -> None:
    """Scenario 1: Measuring Python LLOC separately for source, tests, and scripts."""


@given(
    "sample Python modules containing blank lines, comments, multi-line "
    "continuations, and docstrings",
    target_fixture="lloc_context",
)
def given_sample_python_modules(tmp_path: Path) -> dict[str, Any]:
    """Create a temporary repository structure with known LLOC statements."""
    src_dir = tmp_path / "src"
    src_dir.mkdir(parents=True, exist_ok=True)
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir(parents=True, exist_ok=True)
    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir(parents=True, exist_ok=True)

    # src/sample.py has 6 logical statements:
    # 1: from typing import Any, 2: import sys, 3: class Worker:
    # 4: def compute(self, x: int, y: int) -> int:, 5: total = (x + y), 6: return total
    src_file = src_dir / "sample.py"
    src_file.write_text(
        '"""Module docstring for sample.\n'
        "Line 2 of module docstring.\n"
        '"""\n'
        "from typing import Any\n"
        "import sys\n"
        "\n"
        "# Descriptive comments\n"
        "# Another comment line\n"
        "\n"
        "class Worker:\n"
        '    """Worker docstring."""\n'
        "    def compute(self, x: int, y: int) -> int:\n"
        '        """Compute sum."""\n'
        "        total = (\n"
        "            x +\n"
        "            y\n"
        "        )\n"
        "        return total\n",
        encoding="utf-8",
    )

    # tests/test_sample.py has 4 logical statements:
    # 1: import os, 2: def verify_output():, 3: val = 1, 4: assert val == 1
    test_file = tests_dir / "test_sample.py"
    test_file.write_text(
        '"""Test module docstring."""\n'
        "import os\n"
        "\n"
        "# Testing comment\n"
        "def verify_output():\n"
        '    """Docstring for verify_output."""\n'
        "    val = 1\n"
        "    assert val == 1\n",
        encoding="utf-8",
    )

    # scripts/sample_tool.py has 3 logical statements:
    # 1: import sys, 2: if __name__ == "__main__":, 3: sys.exit(0)
    script_file = scripts_dir / "sample_tool.py"
    script_file.write_text(
        "#!/usr/bin/env python3\n"
        '"""Automation script docstring."""\n'
        "import sys\n"
        "\n"
        'if __name__ == "__main__":\n'
        "    sys.exit(0)\n",
        encoding="utf-8",
    )

    return {
        "tmp_path": tmp_path,
        "src_file": src_file,
        "test_file": test_file,
        "script_file": script_file,
        "expected_src_lloc": 6,
        "expected_test_lloc": 4,
        "expected_script_lloc": 3,
    }


@when("scripts/measure_lloc.py computes logical lines of code")
def when_measure_lloc_computes_code(lloc_context: dict[str, Any]) -> None:
    """Compute LLOC via functions and CLI subprocess."""
    tmp_path: Path = lloc_context["tmp_path"]

    # Direct function measurements
    src_lloc = count_file_lloc(lloc_context["src_file"])
    test_lloc = count_file_lloc(lloc_context["test_file"])
    script_lloc = count_file_lloc(lloc_context["script_file"])

    repo_metrics = measure_repo_lloc(tmp_path)

    # CLI --json invocation
    script_path = Path(__file__).resolve().parents[3] / "scripts" / "measure_lloc.py"
    proc_json = subprocess.run(  # noqa: S603
        [sys.executable, str(script_path), "--root-dir", str(tmp_path), "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    json_metrics = json.loads(proc_json.stdout)

    lloc_context["measured_src"] = src_lloc
    lloc_context["measured_test"] = test_lloc
    lloc_context["measured_script"] = script_lloc
    lloc_context["repo_metrics"] = repo_metrics
    lloc_context["json_metrics"] = json_metrics
    lloc_context["script_path"] = script_path


@then(
    "it reports separate LLOC totals for src, tests, and scripts excluding "
    "comments, whitespace, and docstrings"
)
def then_reports_separate_lloc_totals(lloc_context: dict[str, Any]) -> None:
    """Verify LLOC metrics accuracy and --update-docs / --check-docs integration."""
    expected_src = lloc_context["expected_src_lloc"]
    expected_test = lloc_context["expected_test_lloc"]
    expected_script = lloc_context["expected_script_lloc"]
    expected_total = expected_src + expected_test + expected_script

    # 1. Assert exact logical statement counts
    assert lloc_context["measured_src"] == expected_src
    assert lloc_context["measured_test"] == expected_test
    assert lloc_context["measured_script"] == expected_script

    # 2. Assert repo-level dictionary metrics
    repo_metrics = lloc_context["repo_metrics"]
    assert repo_metrics["src"] == expected_src
    assert repo_metrics["tests"] == expected_test
    assert repo_metrics["scripts"] == expected_script
    assert repo_metrics["total"] == expected_total

    # 3. Assert CLI JSON output
    json_metrics = lloc_context["json_metrics"]
    assert json_metrics == repo_metrics

    # 4. Verify --update-docs and --check-docs using a temporary copy of 6_Development_View.md
    real_repo_root = Path(__file__).resolve().parents[3]
    real_dev_view = real_repo_root / "docs" / "architecture" / "6_Development_View.md"
    tmp_path: Path = lloc_context["tmp_path"]
    tmp_dev_view = tmp_path / "6_Development_View.md"

    # Seed [Planned] explicitly across the target table rows so placeholder
    # rejection is reliably tested even after live docs are updated with counts.
    lines = real_dev_view.read_text(encoding="utf-8").splitlines(keepends=True)
    seeded_lines = []
    target_scopes = {"**Production Source**", "**Test Suites**", "**Automation Scripts**"}
    for line in lines:
        parts = [p.strip() for p in line.strip().split("|")]
        if len(parts) >= 6 and parts[1] in target_scopes:
            parts[3] = "`[Planned]`"
            eol = "\r\n" if line.endswith("\r\n") else ("\n" if line.endswith("\n") else "")
            seeded_lines.append("| " + " | ".join(parts[1:-1]) + " |" + eol)
        else:
            seeded_lines.append(line)
    tmp_dev_view.write_text("".join(seeded_lines), encoding="utf-8")

    # Initially, tmp_dev_view has [Planned] -> check_docs should report failure
    initial_valid, initial_msg = check_docs(tmp_dev_view, repo_metrics)
    assert not initial_valid
    assert "Production Source" in initial_msg

    # Subprocess check-docs should exit non-zero
    script_path: Path = lloc_context["script_path"]
    proc_check_fail = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(script_path),
            "--root-dir",
            str(tmp_path),
            "--docs-path",
            str(tmp_dev_view),
            "--check-docs",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_check_fail.returncode != 0

    # Subprocess check-docs --json should also exit non-zero when drift/placeholders exist
    proc_check_json_fail = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(script_path),
            "--root-dir",
            str(tmp_path),
            "--docs-path",
            str(tmp_dev_view),
            "--check-docs",
            "--json",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_check_json_fail.returncode != 0

    # Test update_docs requires all scopes to be present: partial doc fails
    partial_doc = tmp_path / "partial.md"
    partial_doc.write_text(
        "| Scope | Path | LLOC | Notes |\n"
        "| :--- | :--- | :--- | :--- |\n"
        "| **Production Source** | [src/] | `[Planned]` | Notes |\n",
        encoding="utf-8",
    )
    assert not update_docs(partial_doc, repo_metrics)

    # Test update_docs preserves extra columns beyond the 4th column
    extra_col_doc = tmp_path / "extra_col.md"
    extra_col_doc.write_text(
        "| Scope | Path | LLOC | Notes | Extra |\n"
        "| :--- | :--- | :--- | :--- | :--- |\n"
        "| **Production Source** | [src/] | `[Planned]` | Notes | ExtraCol1 |\n"
        "| **Test Suites** | [tests/] | `[Planned]` | Notes | ExtraCol2 |\n"
        "| **Automation Scripts** | [scripts/] | `[Planned]` | Notes | ExtraCol3 |\n",
        encoding="utf-8",
    )
    assert update_docs(extra_col_doc, repo_metrics)
    extra_content = extra_col_doc.read_text(encoding="utf-8")
    assert "ExtraCol1" in extra_content
    assert f"| {expected_src:,} |" in extra_content

    # Run update_docs
    updated = update_docs(tmp_dev_view, repo_metrics)
    assert updated

    # Now check_docs should pass
    post_valid, post_msg = check_docs(tmp_dev_view, repo_metrics)
    assert post_valid, f"Check docs failed after update: {post_msg}"

    # Subprocess check-docs should now exit 0
    proc_check_pass = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(script_path),
            "--root-dir",
            str(tmp_path),
            "--docs-path",
            str(tmp_dev_view),
            "--check-docs",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert proc_check_pass.returncode == 0

    # Subprocess check-docs --json should exit 0 and emit valid JSON
    proc_check_json_pass = subprocess.run(  # noqa: S603
        [
            sys.executable,
            str(script_path),
            "--root-dir",
            str(tmp_path),
            "--docs-path",
            str(tmp_dev_view),
            "--check-docs",
            "--json",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert proc_check_json_pass.returncode == 0
    assert json.loads(proc_check_json_pass.stdout) == repo_metrics

    # Drift test: mutate only the exact target table cell, check-docs should fail
    content_before_drift = tmp_dev_view.read_text(encoding="utf-8")
    exact_cell = f"| {expected_src:,} |"
    assert exact_cell in content_before_drift
    drifted_content = content_before_drift.replace(exact_cell, "| 999999 |", 1)
    tmp_dev_view.write_text(drifted_content, encoding="utf-8")
    drift_valid, drift_msg = check_docs(tmp_dev_view, repo_metrics)
    assert not drift_valid
    assert "Production Source" in drift_msg

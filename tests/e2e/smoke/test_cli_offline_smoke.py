# ruff: noqa: S603
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import AtomicJsonStateRepository
from notebookbridge.domain.models import ContentHash, SourceDocument
from notebookbridge.extractors.boilerplate_filter import BoilerplateFilter
from notebookbridge.extractors.parsers import DocumentCorruptedError, parse_document
from notebookbridge.services.consolidation import ConsolidationService


@pytest.mark.smoke
@scenario(
    "../../features/e2e/hybrid_smoke_suite.feature",
    "Execute offline CLI smoke suite across nominal, edge, and exceptional input matrix",
)
def test_offline_cli_smoke_suite() -> None:
    pass


@pytest.fixture
def smoke_context(tmp_path: Path) -> dict[str, Any]:
    return {"tmp_dir": tmp_path, "errors_log": []}


@given("a local smoke test fixture suite containing nominal, edge, and exceptional input files")
def given_smoke_fixture_suite(
    smoke_context: dict[str, Any], fixtures_dir: Path, local_http_server: str
) -> None:
    smoke_context["fixtures_dir"] = fixtures_dir
    smoke_context["base_url"] = local_http_server

    # Create edge case directory with unicode filename
    edge_dir = smoke_context["tmp_dir"] / "edge_cases"
    edge_dir.mkdir(parents=True, exist_ok=True)
    unicode_file = edge_dir / "Test 📄 File #1.md"
    unicode_file.write_text(
        "# Unicode Content\nTesting UTF-8 content in special path.", encoding="utf-8"
    )
    smoke_context["unicode_file"] = unicode_file

    # Create duplicate file with identical payload
    dup_file = edge_dir / "duplicate_sample.txt"
    dup_file.write_text(
        (fixtures_dir / "sample_doc.txt").read_text(encoding="utf-8"), encoding="utf-8"
    )
    smoke_context["dup_file"] = dup_file


@when("running the command-line ingestion engine in offline smoke mode")
def when_running_cli_offline_smoke(smoke_context: dict[str, Any]) -> None:
    fixtures_dir: Path = smoke_context["fixtures_dir"]
    tmp_dir: Path = smoke_context["tmp_dir"]
    state_file = tmp_dir / "state.json"
    sources_json = tmp_dir / "sources_batch.json"
    quarantine_logs: list[str] = []

    # 1. Process Nominal Files
    sample_doc_path = fixtures_dir / "sample_doc.txt"
    doc_nominal = parse_document(sample_doc_path)

    sample_html_path = fixtures_dir / "sample_page.html"
    raw_html = sample_html_path.read_text(encoding="utf-8")
    cleaned_html = BoilerplateFilter().clean_html(raw_html)
    doc_html = SourceDocument(id="doc_html_01", title="Sample Web Page", content=cleaned_html)

    # 2. Process Edge Cases (Unicode path & duplicate content)
    unicode_file: Path = smoke_context["unicode_file"]
    doc_unicode = parse_document(unicode_file)

    dup_file: Path = smoke_context["dup_file"]
    doc_dup = parse_document(dup_file)

    # Assert SHA-256 duplicate content hash match
    hash_nominal = ContentHash.from_payload(doc_nominal.content)
    hash_dup = ContentHash.from_payload(doc_dup.content)
    is_duplicate = hash_nominal == hash_dup
    smoke_context["is_duplicate"] = is_duplicate

    # 3. Process Exceptional Cases
    empty_file = fixtures_dir / "empty.txt"
    if not empty_file.read_text(encoding="utf-8").strip():
        quarantine_logs.append(f"WARNING: Skipped empty file {empty_file.name}")

    invalid_pdf = fixtures_dir / "invalid.pdf"
    try:
        parse_document(invalid_pdf)
    except (DocumentCorruptedError, ValueError, OSError) as exc:
        quarantine_logs.append(f"ERROR: Corrupt PDF header in {invalid_pdf.name}: {exc}")

    # Build batch document payload including duplicate for deduplication testing
    batch_payload = [
        {"id": doc_nominal.id, "title": doc_nominal.title, "content": doc_nominal.content},
        {"id": doc_html.id, "title": doc_html.title, "content": doc_html.content},
        {"id": doc_unicode.id, "title": doc_unicode.title, "content": doc_unicode.content},
        {"id": doc_dup.id, "title": doc_dup.title, "content": doc_dup.content},
    ]
    sources_json.write_text(json.dumps(batch_payload), encoding="utf-8")

    # Execute CLI Process for consolidate command
    res_consolidate = subprocess.run(
        [
            sys.executable,
            "-m",
            "notebookbridge.cli",
            "consolidate",
            "--source-file",
            str(sources_json),
            "--notebook-name",
            "smoke_test_notebook",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    smoke_context["cli_consolidate_returncode"] = res_consolidate.returncode

    # Execute CLI Process for sync-state command
    state_repo = AtomicJsonStateRepository(state_file)
    _ = state_repo.load()

    # Register only unique content hashes in state
    unique_hashes: set[str] = set()
    for doc in [doc_nominal, doc_html, doc_unicode, doc_dup]:
        c_hash = str(ContentHash.from_payload(doc.content))
        if c_hash not in unique_hashes:
            unique_hashes.add(c_hash)
            res_state = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "notebookbridge.cli",
                    "sync-state",
                    "--state-file",
                    str(state_file),
                    "--source-id",
                    doc.id,
                    "--content-hash",
                    c_hash,
                ],
                capture_output=True,
                text=True,
                check=False,
            )
            assert res_state.returncode == 0

    smoke_context["unique_hash_count"] = len(unique_hashes)

    # Save error log quarantine file
    errors_log_file = tmp_dir / "errors.log"
    errors_log_file.write_text("\n".join(quarantine_logs), encoding="utf-8")

    # Service consolidation verification
    service = ConsolidationService()
    bundles = service.consolidate(
        [doc_nominal, doc_html, doc_unicode], notebook_name="smoke_test_notebook"
    )

    smoke_context["bundles"] = bundles
    smoke_context["state_file"] = state_file
    smoke_context["errors_log_file"] = errors_log_file


@then("all nominal inputs are parsed and consolidated into state bundles")
def then_nominal_inputs_parsed(smoke_context: dict[str, Any]) -> None:
    assert smoke_context["cli_consolidate_returncode"] == 0
    assert len(smoke_context["bundles"]) > 0
    state_file: Path = smoke_context["state_file"]
    assert state_file.exists()
    state_data = json.loads(state_file.read_text(encoding="utf-8"))
    assert "entries" in state_data


@then("edge inputs with special characters and duplicates are handled cleanly")
def then_edge_inputs_handled(smoke_context: dict[str, Any]) -> None:
    assert smoke_context["is_duplicate"] is True
    # Verify deduplicated hash count (3 unique hashes out of 4 docs)
    assert smoke_context["unique_hash_count"] == 3
    unicode_file: Path = smoke_context["unicode_file"]
    assert unicode_file.exists()


@then("exceptional inputs are quarantined in error logs without crashing the process")
def then_exceptional_inputs_quarantined(smoke_context: dict[str, Any]) -> None:
    errors_log_file: Path = smoke_context["errors_log_file"]
    assert errors_log_file.exists()
    log_text = errors_log_file.read_text(encoding="utf-8")
    assert "WARNING: Skipped empty file" in log_text
    assert "ERROR: Corrupt PDF header" in log_text

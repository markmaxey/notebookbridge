"""Step definitions for logical idempotency, versioning, and state URL persistence."""

import json
import unicodedata
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from pytest_bdd import given, scenario, then, when

from notebookbridge.adapters.atomic_json_state import (
    AtomicJsonStateRepository,
    _replace_with_retry,
)
from notebookbridge.domain.models import (
    ContentHash,
    SourceDocument,
    is_periodic_report,
    parse_document_version,
)
from notebookbridge.domain.state import IngestionState, SourceState, normalize_source_id_key
from notebookbridge.domain.watchlist import SourceChangeStatus
from notebookbridge.services.deduplication_service import (
    DeduplicationResult,
    DeduplicationService,
)

FEATURE_FILE = "../../features/core_domain/logical_idempotency_and_versioning.feature"


@scenario(
    FEATURE_FILE,
    "Skipping re-upload when only whitespace or line endings change",
)
def test_skipping_reupload_whitespace_line_endings() -> None:
    """Skipping re-upload when only whitespace or line endings change."""


@scenario(
    FEATURE_FILE,
    "Preserving semantic differences inside fenced code blocks and case changes",
)
def test_preserving_semantic_differences() -> None:
    """Preserving semantic differences inside fenced code blocks and case changes."""


@scenario(
    FEATURE_FILE,
    "Replacing an older versioned document locally and remotely when a newer version arrives",
)
def test_replacing_older_versioned_document() -> None:
    """Replacing an older versioned document locally and remotely when a newer version arrives."""


@scenario(
    FEATURE_FILE,
    (
        "Preserving annual, quarterly, monthly, weekly, and daily reports "
        "without cross-period version replacement"
    ),
)
def test_preserving_periodic_reports() -> None:
    """Preserving periodic reports without cross-period version replacement."""


@scenario(
    FEATURE_FILE,
    "Persisting StateEntry url and backfilling logical_hash across state.json round-trips",
)
def test_state_entry_url_and_logical_hash_persistence() -> None:
    """Persisting StateEntry url and backfilling logical_hash across state.json round-trips."""


@pytest.fixture
def context() -> dict[str, Any]:
    return {}


@given("a legacy state.json entry missing logical_hash and a new StateEntry with a source URL")
def given_legacy_and_new_entries(context: dict[str, Any], tmp_path: Path) -> None:
    state_file = tmp_path / "state.json"
    legacy_content_hash = "a" * 64
    legacy_json_content = {
        "entries": {
            "legacy_doc": {
                "source_id": "legacy_doc",
                "content_hash": legacy_content_hash,
                "notebooklm_id": "nlm_legacy_1",
                "last_synced_at": "2026-01-01T00:00:00Z",
            }
        }
    }
    state_file.write_text(json.dumps(legacy_json_content), encoding="utf-8")
    context["state_file"] = state_file
    context["repo"] = AtomicJsonStateRepository(file_path=state_file)
    context["legacy_content_hash"] = legacy_content_hash


@when("AtomicJsonStateRepository loads and re-saves state.json")
def when_load_and_resave_state(context: dict[str, Any]) -> None:
    repo: AtomicJsonStateRepository = context["repo"]
    loaded_state = repo.load()

    # Verify legacy entry loaded and backfilled
    legacy_entry = loaded_state.get_entry("legacy_doc")
    assert legacy_entry is not None
    assert legacy_entry.url == ""
    assert legacy_entry.logical_hash == legacy_entry.content_hash

    # Cross-OS normalization checks
    assert normalize_source_id_key("C:\\docs\\spec.md") == "C:/docs/spec.md"
    assert normalize_source_id_key("https://a.com/x\\y") == "https://a.com/x\\y"

    # Register new entry with url and logical_hash
    new_logical_hash = ContentHash.from_string("b" * 64)
    new_content_hash = ContentHash.from_string("c" * 64)
    loaded_state.register_source(
        source_id="https://example.com/spec",
        content_hash=new_content_hash,
        notebooklm_id="nlm_spec_1",
        url="https://example.com/spec",
        logical_hash=new_logical_hash,
    )

    # Test Windows PermissionError retry behavior
    real_replace = Path.replace
    call_count = 0
    lock_err = "Simulated Windows file lock"

    def mock_replace(self: Path, target: Path) -> None:
        nonlocal call_count
        call_count += 1
        if call_count <= 2:
            raise PermissionError(lock_err)
        real_replace(self, target)

    recorded_delays: list[float] = []
    with (
        patch.object(Path, "replace", autospec=True, side_effect=mock_replace),
        patch(
            "notebookbridge.adapters.atomic_json_state.time.sleep",
            side_effect=recorded_delays.append,
        ),
    ):
        repo.save(loaded_state)

    assert call_count == 3
    assert len(recorded_delays) == 2
    assert sum(recorded_delays) <= 0.50

    context["saved_new_logical_hash"] = new_logical_hash
    context["saved_new_content_hash"] = new_content_hash


@then(
    "StateEntry.url survives round-trip persistence "
    "and legacy entries backfill logical_hash cleanly"
)
def then_survives_round_trip(context: dict[str, Any]) -> None:
    repo: AtomicJsonStateRepository = context["repo"]
    state_file: Path = context["state_file"]

    # Inspect raw JSON on disk
    raw_json = json.loads(state_file.read_text(encoding="utf-8"))
    assert "entries" in raw_json
    raw_entries = raw_json["entries"]

    assert "legacy_doc" in raw_entries
    assert raw_entries["legacy_doc"]["url"] == ""
    assert raw_entries["legacy_doc"]["logical_hash"] == context["legacy_content_hash"]

    assert "https://example.com/spec" in raw_entries
    assert raw_entries["https://example.com/spec"]["url"] == "https://example.com/spec"
    assert raw_entries["https://example.com/spec"]["logical_hash"] == str(
        context["saved_new_logical_hash"]
    )

    # Re-read through repository
    reloaded_state = repo.load()
    legacy_entry = reloaded_state.get_entry("legacy_doc")
    assert legacy_entry is not None
    assert legacy_entry.url == ""
    assert legacy_entry.logical_hash == legacy_entry.content_hash

    new_entry = reloaded_state.get_entry("https://example.com/spec")
    assert new_entry is not None
    assert new_entry.url == "https://example.com/spec"
    assert new_entry.logical_hash == context["saved_new_logical_hash"]
    assert new_entry.content_hash == context["saved_new_content_hash"]

    # Verify SourceChangeStatus extensions exist
    assert SourceChangeStatus.VERSION_UPGRADE == "VERSION_UPGRADE"
    assert SourceChangeStatus.SUPERSEDED_OLDER == "SUPERSEDED_OLDER"

    # Verify ContentHash.from_logical_payload normalization
    ch1 = ContentHash.from_logical_payload("hello\r\nworld  ")
    ch2 = ContentHash.from_logical_payload("hello\nworld")
    assert ch1 == ch2

    # Unicode NFC normalization
    nfd_text = unicodedata.normalize("NFD", "café")
    nfc_text = unicodedata.normalize("NFC", "café")
    assert ContentHash.from_logical_payload(nfd_text) == ContentHash.from_logical_payload(nfc_text)

    # Monotonic blank-line collapsing outside code fences (1 == 2 == 3+ blank lines)
    assert (
        ContentHash.from_logical_payload("a\n\nb")
        == ContentHash.from_logical_payload("a\n\n\nb")
        == ContentHash.from_logical_payload("a\n\n\n\nb")
    )
    assert ContentHash.from_logical_payload("a\nb") != ContentHash.from_logical_payload("a\n\nb")
    multi_blank = "line 1\n\n\n\n\nline 2"
    single_blank = "line 1\n\nline 2"
    assert ContentHash.from_logical_payload(multi_blank) == ContentHash.from_logical_payload(
        single_blank
    )

    # Inside fences indentation preserved
    fenced_4_spaces = "```python\n    def foo(): pass\n```"
    fenced_2_spaces = "```python\n  def foo(): pass\n```"
    assert ContentHash.from_logical_payload(fenced_4_spaces) != ContentHash.from_logical_payload(
        fenced_2_spaces
    )

    # Case sensitivity preserved
    assert ContentHash.from_logical_payload("Hello World") != ContentHash.from_logical_payload(
        "hello world"
    )

    # SourceState logical_hash coercion
    src_state = SourceState(
        source_id="src_1",
        payload_hash="d" * 64,
        logical_hash="e" * 64,
    )
    assert str(src_state.logical_hash) == "e" * 64
    assert str(src_state.content_hash) == "d" * 64

    # Exhaustion on replace retry raises PermissionError
    fail_temp = state_file.parent / "fail.tmp"
    fail_temp.write_text("temp", encoding="utf-8")
    with (
        patch.object(Path, "replace", side_effect=PermissionError("Locked")),
        pytest.raises(PermissionError, match="Locked"),
    ):
        _replace_with_retry(fail_temp, state_file, backoff_delays=(0.001,))
    if fail_temp.exists():
        fail_temp.unlink()


# --- Scenario 1: Whitespace & Line Endings Idempotency ---


@given("an already synced source document with raw content and CRLF line endings")
def given_synced_crlf_document(context: dict[str, Any]) -> None:
    raw_content = "Title\r\n\r\nSome text.\r\n"
    state = IngestionState()
    state.register_source(
        source_id="crlf_doc.md",
        content_hash=ContentHash.from_payload(raw_content),
        notebooklm_id="nlm_crlf_1",
        logical_hash=ContentHash.from_logical_payload(raw_content),
    )
    context["scenario1_state"] = state
    context["scenario1_id"] = "crlf_doc.md"
    context["scenario1_orig_content"] = raw_content


@when("the same document is re-ingested with LF line endings and extra spaces outside code fences")
def when_reingested_with_lf_and_spaces(context: dict[str, Any]) -> None:
    new_content = "Title  \n\n\n\n\nSome    text.\n"
    doc = SourceDocument(source_id=context["scenario1_id"], content=new_content)
    service = DeduplicationService()
    context["scenario1_status"] = service.classify_source_change(doc, context["scenario1_state"])
    context["scenario1_detailed"] = service.classify_change_detailed(
        doc, context["scenario1_state"]
    )


@then("DeduplicationService classifies the document as UNCHANGED via logical_hash")
def then_classified_as_unchanged(context: dict[str, Any]) -> None:
    assert context["scenario1_status"] == SourceChangeStatus.UNCHANGED
    assert context["scenario1_detailed"].status == SourceChangeStatus.UNCHANGED


# --- Scenario 2: Semantic Differences in Code Fences & Case Changes ---


@given("an already synced Markdown document containing a fenced Python code block")
def given_synced_markdown_with_code_block(context: dict[str, Any]) -> None:
    code_content = "# Header\n\n```python\ndef greet():\n    return 'hello'\n```\n"
    state = IngestionState()
    state.register_source(
        source_id="code_doc.md",
        content_hash=ContentHash.from_payload(code_content),
        notebooklm_id="nlm_code_1",
        logical_hash=ContentHash.from_logical_payload(code_content),
    )
    context["scenario2_state"] = state
    context["scenario2_orig_content"] = code_content


@when("the indentation inside the fenced code block or text casing changes")
def when_code_indent_or_casing_changes(context: dict[str, Any]) -> None:
    service = DeduplicationService()

    # Case A: Indentation inside fence changes (4 spaces -> 2 spaces)
    indent_content = "# Header\n\n```python\ndef greet():\n  return 'hello'\n```\n"
    doc_indent = SourceDocument(source_id="code_doc.md", content=indent_content)
    status_indent = service.classify_source_change(doc_indent, context["scenario2_state"])

    # Case B: Case changes in prose
    case_content = "# header\n\n```python\ndef greet():\n    return 'hello'\n```\n"
    doc_case = SourceDocument(source_id="code_doc.md", content=case_content)
    status_case = service.classify_source_change(doc_case, context["scenario2_state"])

    # Case C: Scoped identity match (FR-02) - identical content in different folder/path returns NEW
    doc_diff_folder = SourceDocument(
        source_id="different/folder/code_doc.md",
        content=context["scenario2_orig_content"],
    )
    status_diff_folder = service.classify_source_change(doc_diff_folder, context["scenario2_state"])

    context["scenario2_results"] = {
        "indent": status_indent,
        "case": status_case,
        "diff_folder": status_diff_folder,
    }


@then(
    "DeduplicationService produces a distinct logical_hash and classifies the document as MODIFIED"
)
def then_produces_distinct_hash_and_modified(context: dict[str, Any]) -> None:
    results = context["scenario2_results"]
    assert results["indent"] == SourceChangeStatus.MODIFIED
    assert results["case"] == SourceChangeStatus.MODIFIED
    # FR-02: Scoped matching ensures different folder/path is NEW, not UNCHANGED
    assert results["diff_folder"] == SourceChangeStatus.NEW

    # Review Focus #2: ~~~ fences containing nested ``` lines must not prematurely close
    nested_fence_text = "~~~\n```python\nx = 1\n```\n~~~"
    nested_modified = "~~~\n```python\n  x = 1\n```\n~~~"
    h1 = ContentHash.from_logical_payload(nested_fence_text)
    h2 = ContentHash.from_logical_payload(nested_modified)
    assert h1 != h2, "Nested code fence indentation change must produce distinct hash"


# --- Scenario 3: Versioned Document Replacement ---


@given('a synced non-periodic document "Architecture_Spec_v1.md" with a remote NotebookLM ID')
def given_synced_versioned_doc(context: dict[str, Any]) -> None:
    state = IngestionState()
    state.register_source(
        source_id="Architecture_Spec_v1.md",
        content_hash=ContentHash.from_payload("specification content v1"),
        notebooklm_id="remote-v1",
        logical_hash=ContentHash.from_logical_payload("specification content v1"),
    )
    context["scenario3_state"] = state


@when('"Architecture_Spec_v2.md" is ingested')
def when_v2_ingested(context: dict[str, Any]) -> None:
    service = DeduplicationService()
    doc_v2 = SourceDocument(
        source_id="Architecture_Spec_v2.md",
        content="specification content v2",
    )
    context["scenario3_result_v2"] = service.classify_change_detailed(
        doc_v2, context["scenario3_state"]
    )

    # Ingesting v1 when v2 is present in state returns SUPERSEDED_OLDER
    state_with_v2 = IngestionState()
    state_with_v2.register_source(
        source_id="Architecture_Spec_v2.md",
        content_hash=ContentHash.from_payload("specification content v2"),
        notebooklm_id="remote-v2",
        logical_hash=ContentHash.from_logical_payload("specification content v2"),
    )
    doc_v1 = SourceDocument(
        source_id="Architecture_Spec_v1.md",
        content="specification content v1",
    )
    context["scenario3_result_older"] = service.classify_change_detailed(doc_v1, state_with_v2)


@then(
    'DeduplicationService marks it as VERSION_UPGRADE replacing "Architecture_Spec_v1.md" '
    "locally and queuing remote deletion after upload"
)
def then_marks_version_upgrade(context: dict[str, Any]) -> None:
    res_v2: DeduplicationResult = context["scenario3_result_v2"]
    assert res_v2.status == SourceChangeStatus.VERSION_UPGRADE
    assert res_v2.superseded_entry is not None
    assert res_v2.superseded_entry.source_id == "Architecture_Spec_v1.md"
    assert res_v2.superseded_entry.notebooklm_id == "remote-v1"
    assert res_v2.doc_family == "architecture_spec"

    res_older: DeduplicationResult = context["scenario3_result_older"]
    assert res_older.status == SourceChangeStatus.SUPERSEDED_OLDER
    assert res_older.superseded_entry is not None
    assert res_older.superseded_entry.source_id == "Architecture_Spec_v2.md"

    # Extensionless dotted semver titles must preserve numeric minor/patch suffixes
    v1_1 = parse_document_version("Architecture Spec v1.1")
    v1_2 = parse_document_version("Architecture Spec v1.2")
    assert v1_1 is not None
    assert v1_2 is not None
    assert v1_1.doc_family == v1_2.doc_family == "architecture_spec"
    assert v1_2.version_key > v1_1.version_key

    v1_2_3 = parse_document_version("Spec v1.2.3")
    v1_2_4 = parse_document_version("Spec v1.2.4")
    assert v1_2_3 is not None
    assert v1_2_4 is not None
    assert v1_2_3.doc_family == v1_2_4.doc_family == "spec"
    assert v1_2_4.version_key > v1_2_3.version_key

    service = DeduplicationService()
    semver_state = IngestionState()
    semver_state.register_source(
        source_id="Architecture Spec v1.1",
        content_hash=ContentHash.from_payload("spec v1.1"),
        notebooklm_id="remote-v1-1",
    )
    upgrade_res = service.classify_change_detailed(
        SourceDocument(id="Architecture Spec v1.2", title="Architecture Spec v1.2", content="v1.2"),
        semver_state,
    )
    assert upgrade_res.status == SourceChangeStatus.VERSION_UPGRADE
    assert upgrade_res.superseded_entry is not None
    assert upgrade_res.superseded_entry.source_id == "Architecture Spec v1.1"

    semver_state_newer = IngestionState()
    semver_state_newer.register_source(
        source_id="Architecture Spec v1.2",
        content_hash=ContentHash.from_payload("spec v1.2"),
        notebooklm_id="remote-v1-2",
    )
    older_semver_res = service.classify_change_detailed(
        SourceDocument(id="Architecture Spec v1.1", title="Architecture Spec v1.1", content="v1.1"),
        semver_state_newer,
    )
    assert older_semver_res.status == SourceChangeStatus.SUPERSEDED_OLDER


# --- Scenario 4: Periodic Report Exemption ---


@given(
    'synced periodic reports "Q1_2026_Earnings.pdf", "Annual_Report_FY2025.pdf", '
    '"Monthly_Summary_2026-01.pdf", "Weekly_Status_W02_2026.md", and "Daily_Brief_2026-01-15.md"'
)
def given_synced_periodic_reports(context: dict[str, Any]) -> None:
    state = IngestionState()
    prior_reports = [
        "Q1_2026_Earnings.pdf",
        "Annual_Report_FY2025.pdf",
        "Monthly_Summary_2026-01.pdf",
        "Weekly_Status_W02_2026.md",
        "Daily_Brief_2026-01-15.md",
    ]
    for rep in prior_reports:
        state.register_source(
            source_id=rep,
            content_hash=ContentHash.from_payload(f"prior {rep}"),
            notebooklm_id=f"remote_{rep}",
        )
    context["scenario4_state"] = state
    context["prior_reports"] = prior_reports


@when(
    '"Q2_2026_Earnings.pdf", "Annual_Report_FY2026.pdf", "Monthly_Summary_2026-02.pdf", '
    '"Weekly_Status_W03_2026.md", and "Daily_Brief_2026-01-16.md" are ingested'
)
def when_new_periodic_reports_ingested(context: dict[str, Any]) -> None:
    new_reports = [
        "Q2_2026_Earnings.pdf",
        "Annual_Report_FY2026.pdf",
        "Monthly_Summary_2026-02.pdf",
        "Weekly_Status_W03_2026.md",
        "Daily_Brief_2026-01-16.md",
    ]
    service = DeduplicationService()
    results: dict[str, DeduplicationResult] = {}
    for rep in new_reports:
        doc = SourceDocument(source_id=rep, content=f"new content for {rep}")
        results[rep] = service.classify_change_detailed(doc, context["scenario4_state"])
    context["scenario4_results"] = results


@then("all periodic reports remain preserved independently without version replacement")
def then_all_periodic_reports_preserved(context: dict[str, Any]) -> None:
    results: dict[str, DeduplicationResult] = context["scenario4_results"]
    for rep, res in results.items():
        assert res.status == SourceChangeStatus.NEW, f"{rep} classified as {res.status}"
        assert res.superseded_entry is None, f"{rep} superseded an entry"

    # Review Focus #1: Concatenated and periodic report names must have is_periodic_report == True
    # and parse_document_version == None
    review_names = [
        "2026Q1_Earnings.pdf",
        "FY2025Q4_Summary.docx",
        "Daily_Brief_2026-01-16.md",
        "Weekly_Status_W03_2026.md",
        "Monthly_Summary_2026-02.pdf",
        "Q2_2026_Earnings.pdf",
        "Annual_Report_FY2026.pdf",
    ]
    for name in review_names:
        assert is_periodic_report(name) is True, f"{name} must be detected as periodic report"
        assert parse_document_version(name) is None, (
            f"{name} must not be treated as a version family"
        )
